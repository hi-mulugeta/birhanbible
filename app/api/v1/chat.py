from datetime import datetime, timezone
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.chat import ChatMessage, ChatSession
from app.schemas.chat import (
    ChatMessageOut,
    MessageListOut,
    SessionCreateRequest,
    SessionOut,
    TelegramWebhookOut,
    VisitorMessageCreate,
    VisitorMessageOut,
)
from app.services.telegram import (
    extract_reply_session_id,
    parse_reply_command,
    send_visitor_message,
    verify_webhook_secret,
)

logger = logging.getLogger("catenabible.chat")

router = APIRouter(tags=["Chat"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _err(status: int, code: str, am: str, en: str) -> HTTPException:
    return HTTPException(
        status_code=status,
        detail={"code": code, "error_am": am, "error_en": en},
    )


def parse_session_uuid(raw: str | None) -> uuid.UUID:
    """Validate and parse a session_id string as a UUID."""
    if not raw or not isinstance(raw, str):
        raise _err(
            400,
            "invalid_session_id",
            "የክፍለ ጊዜ መለያ ትክክል አይደለም",
            "Invalid session_id: must be a valid UUID",
        )
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:
        raise _err(
            400,
            "invalid_session_id",
            "የክፍለ ጊዜ መለያ ትክክል አይደለም",
            "Invalid session_id: must be a valid UUID",
        ) from exc


def _to_out(msg: ChatMessage) -> ChatMessageOut:
    return ChatMessageOut(
        id=msg.id,
        session_id=str(msg.session_id),
        direction=msg.direction,
        text=msg.text,
        source=msg.source,
        created_at=msg.created_at,
        retracted=msg.retracted,
    )


def _get_or_create_session(
    db: Session,
    session_id: uuid.UUID,
    email: str | None = None,
) -> tuple[ChatSession, bool]:
    clean_email = email.strip() if isinstance(email, str) and email.strip() else None
    session = db.get(ChatSession, session_id)
    if session is None:
        session = ChatSession(
            session_id=session_id,
            created_at=_utcnow(),
            email=clean_email,
        )
        db.add(session)
        return session, True
    if clean_email and not session.email:
        session.email = clean_email
        return session, True
    return session, False


@router.post("/session", response_model=SessionOut)
def create_or_recover_session(
    payload: SessionCreateRequest | None = Body(default=None),
    db: Session = Depends(get_db),
):
    """Create a new chat session or confirm an existing valid UUID session."""
    if payload is not None and payload.session_id is not None:
        sid = parse_session_uuid(payload.session_id)
    else:
        sid = uuid.uuid4()

    email = payload.email if payload is not None else None
    _, dirty = _get_or_create_session(db, sid, email=email)
    if dirty:
        db.commit()

    return SessionOut(session_id=str(sid))


@router.get("/messages", response_model=MessageListOut)
def list_session_messages(
    session_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Return non-retracted messages for a session ordered chronologically."""
    sid = parse_session_uuid(session_id)

    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.session_id == sid,
            ChatMessage.retracted.is_(False),
        )
        .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        .all()
    )
    return MessageListOut(
        session_id=str(sid),
        messages=[_to_out(row) for row in rows],
    )


@router.post("/chat/message", response_model=VisitorMessageOut, status_code=201)
def receive_visitor_message(
    payload: VisitorMessageCreate,
    db: Session = Depends(get_db),
):
    """Persist a visitor message before forwarding it to Telegram."""
    sid = parse_session_uuid(payload.session_id)
    clean_text = payload.text.strip()
    if not clean_text:
        raise _err(
            400,
            "empty_message",
            "መልእክቱ ባዶ መሆን አይችልም",
            "Message text cannot be empty",
        )

    now = _utcnow()
    session, _ = _get_or_create_session(db, sid, email=payload.email)
    session.last_visitor_message_at = now

    msg = ChatMessage(
        session_id=sid,
        direction="visitor",
        text=clean_text,
        source="visitor",
        created_at=now,
        retracted=False,
    )
    db.add(msg)
    # Persist BEFORE forwarding to Telegram so messages are never lost on relay failure.
    db.commit()
    db.refresh(msg)

    tg_msg_id = send_visitor_message(sid, clean_text, email=session.email)
    forwarded = tg_msg_id is not None
    if forwarded:
        msg.telegram_message_id = tg_msg_id
        session.notified_at = _utcnow()
        try:
            db.commit()
            db.refresh(msg)
        except IntegrityError:
            db.rollback()
            logger.warning(
                f"Duplicate telegram_message_id={tg_msg_id} when updating visitor message id={msg.id}"
            )
            db.refresh(msg)

    return VisitorMessageOut(message=_to_out(msg), forwarded=forwarded)


def _resolve_operator_target(
    db: Session,
    tg_msg: dict[str, Any],
    raw_text: str,
) -> tuple[uuid.UUID | None, str]:
    """Resolve target session_id and cleaned operator reply text."""
    reply_to = tg_msg.get("reply_to_message") or {}
    reply_msg_id = reply_to.get("message_id")
    if isinstance(reply_msg_id, int):
        original = (
            db.query(ChatMessage)
            .filter(ChatMessage.telegram_message_id == reply_msg_id)
            .first()
        )
        if original is not None:
            return original.session_id, raw_text

    replied_text = reply_to.get("text") or reply_to.get("caption")
    tagged_sid = extract_reply_session_id(replied_text)
    if tagged_sid is not None:
        return tagged_sid, raw_text

    cmd_sid, cmd_text = parse_reply_command(raw_text)
    if cmd_sid is not None:
        return cmd_sid, cmd_text

    return None, raw_text


@router.post("/telegram/webhook", response_model=TelegramWebhookOut)
def receive_telegram_reply(
    update: dict[str, Any] = Body(...),
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Handle incoming Telegram webhook updates and persist operator replies."""
    if not verify_webhook_secret(x_telegram_bot_api_secret_token):
        raise _err(
            403,
            "invalid_webhook_secret",
            "የዌብሁክ ሚስጥር ትክክል አይደለም",
            "Invalid Telegram webhook secret",
        )

    is_edit = "edited_message" in update and "message" not in update
    tg_msg = update.get("message") or update.get("edited_message")
    if not isinstance(tg_msg, dict):
        return TelegramWebhookOut(ok=True, ignored=True, reason="no_message")

    sender = tg_msg.get("from") or {}
    if sender.get("is_bot"):
        return TelegramWebhookOut(ok=True, ignored=True, reason="bot_message")

    expected_chat_id = settings.TELEGRAM_CHAT_ID.strip()
    incoming_chat_id = str((tg_msg.get("chat") or {}).get("id", ""))
    if expected_chat_id and incoming_chat_id != expected_chat_id:
        return TelegramWebhookOut(ok=True, ignored=True, reason="chat_mismatch")

    raw_text = (tg_msg.get("text") or "").strip()
    if not raw_text:
        return TelegramWebhookOut(ok=True, ignored=True, reason="empty_text")

    incoming_msg_id = tg_msg.get("message_id")
    if isinstance(incoming_msg_id, int):
        existing = (
            db.query(ChatMessage)
            .filter(ChatMessage.telegram_message_id == incoming_msg_id)
            .first()
        )
        if existing is not None:
            if is_edit and existing.direction == "operator":
                _, cleaned = _resolve_operator_target(db, tg_msg, raw_text)
                existing.text = cleaned
                db.commit()
                db.refresh(existing)
            return TelegramWebhookOut(ok=True, message=_to_out(existing))

    sid, reply_text = _resolve_operator_target(db, tg_msg, raw_text)
    if sid is None:
        logger.warning("Telegram reply ignored: could not resolve session_id")
        return TelegramWebhookOut(ok=True, ignored=True, reason="session_unresolved")

    if not reply_text.strip():
        return TelegramWebhookOut(ok=True, ignored=True, reason="empty_text")

    session = db.get(ChatSession, sid)
    if session is None:
        logger.warning(f"Telegram reply ignored: session={sid} not found")
        return TelegramWebhookOut(ok=True, ignored=True, reason="session_not_found")

    now = _utcnow()
    msg = ChatMessage(
        session_id=sid,
        direction="operator",
        text=reply_text.strip(),
        source="operator",
        created_at=now,
        retracted=False,
        telegram_message_id=incoming_msg_id if isinstance(incoming_msg_id, int) else None,
    )
    session.last_operator_reply_at = now
    db.add(msg)

    try:
        # Persist operator reply BEFORE returning response.
        db.commit()
        db.refresh(msg)
    except IntegrityError:
        db.rollback()
        if isinstance(incoming_msg_id, int):
            existing = (
                db.query(ChatMessage)
                .filter(ChatMessage.telegram_message_id == incoming_msg_id)
                .first()
            )
            if existing is not None:
                return TelegramWebhookOut(ok=True, message=_to_out(existing))
        raise

    return TelegramWebhookOut(ok=True, message=_to_out(msg))
