"""Telegram Bot API relay helpers (backend-only)."""

import hmac
import logging
import re
import uuid
from typing import Optional

import httpx

from app.core.config import settings

logger = logging.getLogger("catenabible.telegram")

_TELEGRAM_API_BASE = "https://api.telegram.org"
_TELEGRAM_MAX_TEXT = 4096

_SESSION_TAG_RE = re.compile(
    r"session:([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)
_REPLY_CMD_RE = re.compile(
    r"^/reply(?:@[A-Za-z0-9_]+)?\s+([0-9a-fA-F-]{36})\s+(.+)$",
    re.DOTALL,
)


def verify_webhook_secret(header_value: str | None) -> bool:
    """Verify Telegram's X-Telegram-Bot-Api-Secret-Token header when configured."""
    expected = settings.TELEGRAM_WEBHOOK_SECRET.strip()
    if not expected:
        return True
    if not header_value:
        return False
    return hmac.compare_digest(header_value.strip(), expected)


def format_visitor_telegram_text(
    session_id: uuid.UUID,
    text: str,
    email: str | None = None,
) -> str:
    """Format a visitor message with a stable session tag for reply routing."""
    header_lines = [f"New message [session:{session_id}]"]
    if email:
        header_lines.append(f"Email: {email}")
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    if base_url:
        header_lines.append(f"Site: {base_url}")
    header_lines.append("")
    prefix = "\n".join(header_lines)
    available = max(0, _TELEGRAM_MAX_TEXT - len(prefix))
    body = text if len(text) <= available else text[: max(0, available - 3)] + "..."
    return prefix + body


def send_visitor_message(
    session_id: uuid.UUID,
    text: str,
    email: str | None = None,
) -> Optional[int]:
    """Forward a persisted visitor message to Telegram.

    Returns the Telegram message_id on success, or None if Telegram is not
    configured or delivery failed. Never logs the bot token or request URL.
    """
    if not settings.telegram_configured:
        logger.warning(
            "Telegram relay skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not configured"
        )
        return None

    token = settings.TELEGRAM_BOT_TOKEN.strip()
    chat_id = settings.TELEGRAM_CHAT_ID.strip()
    payload = {
        "chat_id": chat_id,
        "text": format_visitor_telegram_text(session_id, text, email=email),
        "disable_web_page_preview": True,
    }
    url = f"{_TELEGRAM_API_BASE}/bot{token}/sendMessage"

    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(url, json=payload)
    except httpx.HTTPError as exc:
        logger.error(
            f"Telegram sendMessage transport error for session={session_id}: {type(exc).__name__}"
        )
        return None

    if resp.status_code != 200:
        logger.error(
            f"Telegram sendMessage failed for session={session_id}: status={resp.status_code}"
        )
        return None

    try:
        data = resp.json()
    except ValueError:
        logger.error(
            f"Telegram sendMessage returned invalid JSON for session={session_id}"
        )
        return None

    if not data.get("ok"):
        desc = data.get("description", "unknown error")
        logger.error(
            f"Telegram sendMessage API error for session={session_id}: {desc}"
        )
        return None

    result = data.get("result") or {}
    msg_id = result.get("message_id")
    return int(msg_id) if isinstance(msg_id, int) else None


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


def parse_reply_command(text: str) -> tuple[Optional[uuid.UUID], str]:
    """Parse `/reply <uuid> <message>` fallback command from operator text."""
    match = _REPLY_CMD_RE.match(text.strip())
    if not match:
        return None, text
    try:
        return uuid.UUID(match.group(1)), match.group(2).strip()
    except ValueError:
        return None, text
