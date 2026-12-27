"""Telegram Bot API relay, rich-text conversion, and Bible lookup helpers."""

from __future__ import annotations

import hmac
import html
import logging
import re
import uuid
from datetime import date as date_cls
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.bible import Book, Translation, Verse
from app.models.chat import ChatMessage, ChatSession
from app.models.liturgy import VerseOfDay
from app.utils.amharic import to_ethiopic_numeral
from app.utils.book_resolver import resolve_book
from app.utils.ethiopian_calendar import ethiopian_month_name

logger = logging.getLogger("catenabible.telegram")

_TELEGRAM_API_BASE = "https://api.telegram.org"
_TELEGRAM_MAX_TEXT = 4096

_SESSION_TAG_RE = re.compile(
    r"session:\s*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
    re.IGNORECASE,
)
_REPLY_CMD_RE = re.compile(
    r"^(/reply(?:@[A-Za-z0-9_]+)?\s+([0-9a-fA-F-]{36})\s+)(.+)$",
    re.DOTALL,
)
_LOOKUP_RE = re.compile(
    r"^(.+?)\s+(\d+)(?::(\d+)(?:\s*[-–]\s*(\d+))?)?$"
)
_SAFE_URL_RE = re.compile(r"^(?:https?://|mailto:|tg://)", re.IGNORECASE)


def _is_safe_url(url: str | None) -> bool:
    return bool(url and _SAFE_URL_RE.match(url.strip()))


def _truncate(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    return value[: max(0, limit - 3)] + "..."


def verify_webhook_secret(header_value: str | None) -> bool:
    """Verify Telegram's X-Telegram-Bot-Api-Secret-Token header when configured."""
    expected = settings.TELEGRAM_WEBHOOK_SECRET.strip()
    if not expected:
        return True
    if not header_value:
        return False
    return hmac.compare_digest(header_value.strip(), expected)


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _slice_entities_after_prefix(
    entities: list[dict[str, Any]] | None,
    prefix_utf16_len: int,
    new_len_utf16: int,
) -> list[dict[str, Any]]:
    """Shift Telegram entity offsets after stripping a command prefix."""
    if not entities:
        return []
    shifted: list[dict[str, Any]] = []
    for ent in entities:
        start = ent.get("offset")
        length = ent.get("length")
        if not isinstance(start, int) or not isinstance(length, int):
            continue
        end = start + length
        if end <= prefix_utf16_len:
            continue
        new_start = max(0, start - prefix_utf16_len)
        new_end = min(new_len_utf16, end - prefix_utf16_len)
        if new_end <= new_start:
            continue
        copied = dict(ent)
        copied["offset"] = new_start
        copied["length"] = new_end - new_start
        shifted.append(copied)
    return shifted


def _entity_wrappers(ent: dict[str, Any], raw_slice: str) -> tuple[str, str] | None:
    etype = ent.get("type")
    if etype == "bold":
        return "**", "**"
    if etype == "italic":
        return "*", "*"
    if etype == "underline":
        return "__", "__"
    if etype == "strikethrough":
        return "~~", "~~"
    if etype == "code":
        return "`", "`"
    if etype == "pre":
        lang = (ent.get("language") or "").strip()
        return f"```{lang}\n", "\n```"
    if etype in ("blockquote", "expandable_blockquote"):
        return "\n> ", "\n"
    if etype == "text_link":
        url = (ent.get("url") or "").strip()
        if _is_safe_url(url):
            return "[", f"]({url})"
        return None
    if etype == "url":
        if _is_safe_url(raw_slice):
            return "[", f"]({raw_slice.strip()})"
        return None
    return None


def telegram_entities_to_markdown(
    text: str,
    entities: list[dict[str, Any]] | None = None,
) -> str:
    """Convert Telegram text + UTF-16 entities into safe, readable Markdown.

    Preserves bold, italic, underline, strikethrough, code, pre, blockquotes
    (ideal for Holy Bible quotes), and safe links without storing raw HTML.
    """
    if not text or not entities:
        return text

    raw_u16 = text.encode("utf-16-le")
    total_units = len(raw_u16) // 2

    def _sub(a: int, b: int) -> str:
        return raw_u16[a * 2 : b * 2].decode("utf-16-le", errors="replace")

    events: dict[int, list[tuple[int, int, str]]] = {}
    supported_order = 0
    for ent in entities:
        start = ent.get("offset")
        length = ent.get("length")
        if not isinstance(start, int) or not isinstance(length, int) or length <= 0:
            continue
        start = max(0, min(total_units, start))
        end = max(start, min(total_units, start + length))
        if end <= start:
            continue

        slice_text = _sub(start, end)
        etype = ent.get("type")

        # Handle multi-line blockquotes line-by-line so every quoted line gets `> `
        if etype in ("blockquote", "expandable_blockquote") and "\n" in slice_text:
            cursor = start
            for line_idx, line in enumerate(slice_text.split("\n")):
                line_u16 = _utf16_len(line)
                if line_idx > 0:
                    cursor += 1  # newline char
                events.setdefault(cursor, []).append((1, -length, "> "))
                cursor += line_u16
            continue

        wrappers = _entity_wrappers(ent, slice_text)
        if not wrappers:
            continue
        open_tok, close_tok = wrappers
        supported_order += 1
        # Closes (priority 0) run before opens (priority 1) at the same offset.
        # Outer spans open earlier (-length) and close later (+length).
        events.setdefault(start, []).append((1, -length, open_tok))
        events.setdefault(end, []).append((0, length, close_tok))

    if not events:
        return text

    parts: list[str] = []
    pos = 0
    for offset in sorted(events.keys()):
        if offset > pos:
            parts.append(_sub(pos, offset))
        for _kind, _span, tok in sorted(events[offset], key=lambda item: (item[0], item[1])):
            parts.append(tok)
        pos = offset
    if pos < total_units:
        parts.append(_sub(pos, total_units))

    result = "".join(parts)
    # Collapse redundant blank lines around single-line blockquotes
    result = re.sub(r"\n{3,}", "\n\n", result).strip()
    return result


def format_visitor_telegram_html(
    session_id: uuid.UUID,
    text: str,
    email: str | None = None,
    context_ref: str | None = None,
    context_quote: str | None = None,
    page_url: str | None = None,
) -> str:
    """Format a visitor message for Telegram using safe escaped HTML."""
    lines = [
        "<b>📖 New Visitor Message</b>",
        f"<b>Session:</b> <code>{session_id}</code>",
    ]
    if email:
        lines.append(f"<b>Email:</b> {html.escape(email.strip())}")

    safe_page = page_url.strip() if _is_safe_url(page_url) else None
    if context_ref:
        escaped_ref = html.escape(context_ref.strip())
        if safe_page:
            lines.append(
                f'<b>Verse:</b> <a href="{html.escape(safe_page, quote=True)}">{escaped_ref}</a>'
            )
        else:
            lines.append(f"<b>Verse:</b> {escaped_ref}")
    elif safe_page:
        lines.append(
            f'<b>Page:</b> <a href="{html.escape(safe_page, quote=True)}">{html.escape(safe_page)}</a>'
        )
    elif settings.FRONTEND_BASE_URL.strip():
        base = settings.FRONTEND_BASE_URL.rstrip("/")
        lines.append(f'<b>Site:</b> <a href="{html.escape(base, quote=True)}">{html.escape(base)}</a>')

    if context_quote:
        trimmed_quote = _truncate(context_quote.strip(), 700)
        lines.append(f"<blockquote><i>{html.escape(trimmed_quote)}</i></blockquote>")

    footer = "\n\n<i>Swipe/Reply to this message to engage this user.</i>"
    header = "\n".join(lines) + "\n\n"
    # Reserve room for blockquote wrapper and HTML entity expansion margin
    max_body = max(120, (_TELEGRAM_MAX_TEXT - len(header) - len(footer) - 64))
    safe_body = html.escape(_truncate(text.strip(), max_body))
    return f"{header}<blockquote>{safe_body}</blockquote>{footer}"


def _telegram_api_call(method: str, payload: dict[str, Any]) -> Optional[dict[str, Any]]:
    token = settings.TELEGRAM_BOT_TOKEN.strip()
    if not token:
        logger.warning(f"Telegram {method} skipped: TELEGRAM_BOT_TOKEN not configured")
        return None
    url = f"{_TELEGRAM_API_BASE}/bot{token}/{method}"
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload)
    except httpx.HTTPError as exc:
        logger.error(f"Telegram {method} transport error: {type(exc).__name__}")
        return None

    if resp.status_code != 200:
        logger.error(f"Telegram {method} failed: status={resp.status_code}")
        return None

    try:
        data = resp.json()
    except ValueError:
        logger.error(f"Telegram {method} returned invalid JSON")
        return None

    if not data.get("ok"):
        logger.error(f"Telegram {method} API error: {data.get('description', 'unknown')}")
        return None
    return data


def send_telegram_html(
    chat_id: str | int,
    html_text: str,
    reply_to_message_id: int | None = None,
    disable_web_page_preview: bool = True,
) -> Optional[int]:
    """Send an HTML-formatted message to a Telegram chat."""
    payload: dict[str, Any] = {
        "chat_id": str(chat_id),
        "text": html_text,
        "parse_mode": "HTML",
        "disable_web_page_preview": disable_web_page_preview,
    }
    if isinstance(reply_to_message_id, int):
        payload["reply_to_message_id"] = reply_to_message_id
    data = _telegram_api_call("sendMessage", payload)
    if not data:
        return None
    msg_id = (data.get("result") or {}).get("message_id")
    return int(msg_id) if isinstance(msg_id, int) else None


def react_to_telegram_message(
    chat_id: str | int,
    message_id: int,
    emoji: str = "👍",
) -> bool:
    """Attach a lightweight emoji reaction to confirm receipt without chat clutter."""
    data = _telegram_api_call(
        "setMessageReaction",
        {
            "chat_id": str(chat_id),
            "message_id": message_id,
            "reaction": [{"type": "emoji", "emoji": emoji}],
        },
    )
    return data is not None


def send_visitor_message(
    session_id: uuid.UUID,
    text: str,
    email: str | None = None,
    context_ref: str | None = None,
    context_quote: str | None = None,
    page_url: str | None = None,
) -> Optional[int]:
    """Forward a persisted visitor message to the operator Telegram chat."""
    if not settings.telegram_configured:
        logger.warning(
            "Telegram relay skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not configured"
        )
        return None
    html_text = format_visitor_telegram_html(
        session_id=session_id,
        text=text,
        email=email,
        context_ref=context_ref,
        context_quote=context_quote,
        page_url=page_url,
    )
    return send_telegram_html(settings.TELEGRAM_CHAT_ID.strip(), html_text)


def extract_reply_session_id(replied_text: str | None) -> Optional[uuid.UUID]:
    """Extract session UUID embedded in a forwarded Telegram message."""
    if not replied_text:
        return None
    match = _SESSION_TAG_RE.search(replied_text)
    if not match:
        return None
    try:
        return uuid.UUID(match.group(1))
    except ValueError:
        return None


def parse_reply_command(
    text: str,
    entities: list[dict[str, Any]] | None = None,
) -> tuple[Optional[uuid.UUID], str]:
    """Parse `/reply <uuid> <message>` and preserve formatting entities."""
    match = _REPLY_CMD_RE.match(text)
    if not match:
        return None, text
    try:
        sid = uuid.UUID(match.group(2))
    except ValueError:
        return None, text
    prefix = match.group(1)
    body = match.group(3)
    shifted = _slice_entities_after_prefix(
        entities, _utf16_len(prefix), _utf16_len(body)
    )
    return sid, telegram_entities_to_markdown(body, shifted).strip()


def _reader_link(book_slug: str, chapter: int, verse: int | None = None) -> str:
    base = settings.FRONTEND_BASE_URL.rstrip("/") or "https://catena-bible-amharic.vercel.app"
    url = f"{base}/reader/{book_slug}/{chapter}"
    if verse is not None:
        url += f"?verse={verse}"
    return url


def build_help_html(is_operator: bool) -> str:
    bot = (settings.TELEGRAM_BOT_USERNAME or "GonderrrBot").lstrip("@")
    lines = [
        f"<b>✝️ @{html.escape(bot)} — Birhan Bible</b>",
        "",
        "<b>Bible Commands</b>",
        "• /daily — Read today's Verse of the Day",
        "• /lookup <code>john 3:16</code> — Look up an Amharic Scripture passage",
        "• /lookup <code>ማቴ 5:3-5</code> — Verse ranges &amp; Amharic names work too",
        "• /help — Show this guide",
    ]
    if is_operator:
        lines.extend(
            [
                "",
                "<b>Operator Console</b>",
                "• <b>Swipe/Reply</b> to any visitor message to send a rich-text answer back to their chat drawer",
                "• /reply <code>&lt;session_id&gt;</code> <code>&lt;message&gt;</code> — Reply manually using a session ID",
                "• /sessions — List the 5 most recent visitor conversations",
                "",
                "<i>Tip: Format Bible verses with Telegram's Bold, Italic, or Quote styles — they render cleanly in the web app.</i>",
            ]
        )
    return "\n".join(lines)


def build_daily_verse_html(db: Session) -> str:
    today = date_cls.today()
    vod = db.query(VerseOfDay).filter(VerseOfDay.gregorian_date == today).first()
    if not vod:
        vod = db.query(VerseOfDay).order_by(VerseOfDay.gregorian_date.desc()).first()
    if not vod or not vod.verse_id:
        return "<i>No Verse of the Day is scheduled right now. Try</i> /lookup john 3:16"

    verse = db.get(Verse, vod.verse_id)
    if not verse or not verse.book:
        return "<i>Unable to load today's verse. Try</i> /lookup matthew 5:1-3"

    book = verse.book
    ref = f"{book.name_am} {to_ethiopic_numeral(verse.chapter)}:{to_ethiopic_numeral(verse.verse_number)}"
    eth_date = f"{ethiopian_month_name(vod.ethiopian_month)} {vod.ethiopian_day}፣ {vod.ethiopian_year}"
    link = _reader_link(book.slug, verse.chapter, verse.verse_number)
    lines = [
        "<b>🌅 የዕለቱ ጥቅስ · Verse of the Day</b>",
        f"<i>{html.escape(eth_date)}</i>",
        "",
        f"<b>{html.escape(ref)}</b> ({html.escape(book.name_en)} {verse.chapter}:{verse.verse_number})",
        f"<blockquote>{html.escape(verse.text_am)}</blockquote>",
    ]
    if vod.reflection_am:
        lines.append(f"\n<i>{html.escape(_truncate(vod.reflection_am.strip(), 500))}</i>")
    lines.append(f'\n<a href="{html.escape(link, quote=True)}">Open chapter in Birhan Bible →</a>')
    return "\n".join(lines)


def build_lookup_html(db: Session, query_arg: str) -> str:
    cleaned = query_arg.strip()
    match = _LOOKUP_RE.match(cleaned)
    if not match:
        return (
            "<b>Usage:</b> /lookup <code>john 3:16</code> or "
            "/lookup <code>ማቴ 5:3-5</code>"
        )

    book_ident = match.group(1).strip()
    chapter = int(match.group(2))
    start_v = int(match.group(3)) if match.group(3) else 1
    end_v = int(match.group(4)) if match.group(4) else (start_v if match.group(3) else start_v + 4)
    if end_v < start_v:
        start_v, end_v = end_v, start_v
    end_v = min(end_v, start_v + 14)

    book = resolve_book(db, book_ident)
    if not book:
        return f"<i>Book not found:</i> <code>{html.escape(book_ident)}</code>"

    trans = (
        db.query(Translation)
        .filter(Translation.code == settings.DEFAULT_TRANSLATION_CODE)
        .first()
    )
    q = db.query(Verse).filter(
        Verse.book_id == book.id,
        Verse.chapter == chapter,
        Verse.verse_number >= start_v,
        Verse.verse_number <= end_v,
    )
    if trans:
        q = q.filter(Verse.translation_id == trans.id)
    verses = q.order_by(Verse.verse_number.asc()).all()
    if not verses and trans:
        verses = (
            db.query(Verse)
            .filter(
                Verse.book_id == book.id,
                Verse.chapter == chapter,
                Verse.verse_number >= start_v,
                Verse.verse_number <= end_v,
            )
            .order_by(Verse.verse_number.asc())
            .all()
        )
    if not verses:
        return f"<i>No verses found for {html.escape(book.name_en)} {chapter}:{start_v}-{end_v}.</i>"

    last_v = verses[-1].verse_number
    range_en = f"{start_v}" if start_v == last_v else f"{start_v}-{last_v}"
    range_am = (
        to_ethiopic_numeral(start_v)
        if start_v == last_v
        else f"{to_ethiopic_numeral(start_v)}-{to_ethiopic_numeral(last_v)}"
    )
    quote_lines = [
        f"<b>{to_ethiopic_numeral(v.verse_number)}.</b> {html.escape(v.text_am)}"
        for v in verses
    ]
    quote_body = _truncate("\n".join(quote_lines), 3200)
    link = _reader_link(book.slug, chapter, start_v)
    return (
        f"<b>📖 {html.escape(book.name_am)} {to_ethiopic_numeral(chapter)}:{range_am}</b> "
        f"({html.escape(book.name_en)} {chapter}:{range_en})\n\n"
        f"<blockquote>{quote_body}</blockquote>\n\n"
        f'<a href="{html.escape(link, quote=True)}">Read full chapter →</a>'
    )


def build_recent_sessions_html(db: Session, limit: int = 5) -> str:
    sessions = (
        db.query(ChatSession)
        .order_by(
            ChatSession.last_visitor_message_at.desc().nullslast(),
            ChatSession.created_at.desc(),
        )
        .limit(limit)
        .all()
    )
    if not sessions:
        return "<i>No visitor chat sessions yet.</i>"

    lines = ["<b>🗂 Recent Visitor Sessions</b>", ""]
    for s in sessions:
        last_msg = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == s.session_id, ChatMessage.retracted.is_(False))
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .first()
        )
        count = (
            db.query(ChatMessage)
            .filter(ChatMessage.session_id == s.session_id, ChatMessage.retracted.is_(False))
            .count()
        )
        preview = _truncate(last_msg.text.replace("\n", " "), 60) if last_msg else "(empty)"
        lines.append(
            f"• <code>{s.session_id}</code> ({count} msgs)\n"
            f"  <i>{html.escape(preview)}</i>"
        )
    lines.append("\n<i>Reply using:</i> /reply <code>&lt;session_id&gt;</code> your message")
    return "\n".join(lines)
