from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import chat as chat_module
from app.core.config import settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models.chat import ChatMessage, ChatSession


@pytest.fixture()
def chat_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(
        bind=engine,
        tables=[ChatSession.__table__, ChatMessage.__table__],
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
        future=True,
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.pop(get_db, None)
    engine.dispose()


def test_post_session_creates_uuid_and_recovers_existing(chat_client):
    client, SessionLocal = chat_client

    # Empty body generates a new UUID4
    resp = client.post("/api/session")
    assert resp.status_code == 200
    body = resp.json()
    assert "data" in body
    sid = body["data"]["session_id"]
    parsed = uuid.UUID(sid)
    assert parsed.version == 4

    # Sending the same UUID back recovers the same session without duplication
    resp2 = client.post(
        "/api/session",
        json={"session_id": sid, "email": "reader@example.com"},
    )
    assert resp2.status_code == 200
    assert resp2.json()["data"]["session_id"] == sid

    with SessionLocal() as db:
        rows = db.query(ChatSession).all()
        assert len(rows) == 1
        assert rows[0].email == "reader@example.com"


@pytest.mark.parametrize("bad_id", ["not-a-uuid", "12345", ""])
def test_post_session_rejects_malformed_uuid(chat_client, bad_id):
    client, _ = chat_client
    resp = client.post("/api/session", json={"session_id": bad_id})
    assert resp.status_code == 400
    err = resp.json()["error"]
    assert err["code"] == "invalid_session_id"
    assert err["message_en"]
    assert err["message_am"]
    assert "request_id" in err


@pytest.mark.parametrize("query", ["?session_id=bad", "?session_id=", ""])
def test_get_messages_rejects_malformed_or_missing_uuid(chat_client, query):
    client, _ = chat_client
    resp = client.get(f"/api/messages{query}")
    assert resp.status_code == 400
    err = resp.json()["error"]
    assert err["code"] == "invalid_session_id"
    assert err["message_en"]
    assert err["message_am"]


def test_get_messages_ordered_and_excludes_retracted(chat_client):
    client, SessionLocal = chat_client
    sid = uuid.uuid4()
    t0 = datetime(2026, 12, 27, 10, 0, tzinfo=timezone.utc)

    with SessionLocal() as db:
        db.add(ChatSession(session_id=sid, created_at=t0))
        db.add_all(
            [
                ChatMessage(
                    session_id=sid,
                    direction="operator",
                    source="operator",
                    text="Second",
                    created_at=t0 + timedelta(seconds=10),
                    retracted=False,
                ),
                ChatMessage(
                    session_id=sid,
                    direction="visitor",
                    source="visitor",
                    text="Hidden",
                    created_at=t0 + timedelta(seconds=5),
                    retracted=True,
                ),
                ChatMessage(
                    session_id=sid,
                    direction="visitor",
                    source="visitor",
                    text="First",
                    created_at=t0,
                    retracted=False,
                ),
            ]
        )
        db.commit()

    resp = client.get(f"/api/messages?session_id={sid}")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["session_id"] == str(sid)
    assert [m["text"] for m in data["messages"]] == ["First", "Second"]
    assert all(m["retracted"] is False for m in data["messages"])


def test_visitor_message_persists_before_forwarding(chat_client, monkeypatch):
    client, SessionLocal = chat_client
    sid = client.post("/api/session").json()["data"]["session_id"]
    persisted_before_forward = {}

    def fake_send(session_id, text, email=None):
        with SessionLocal() as check_db:
            msgs = (
                check_db.query(ChatMessage)
                .filter(ChatMessage.session_id == session_id)
                .all()
            )
            persisted_before_forward["count"] = len(msgs)
            persisted_before_forward["text"] = msgs[0].text
            persisted_before_forward["direction"] = msgs[0].direction
        return 9001

    monkeypatch.setattr(chat_module, "send_visitor_message", fake_send)

    resp = client.post(
        "/api/chat/message",
        json={"session_id": sid, "text": "  Selam!  "},
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["forwarded"] is True
    assert data["message"]["text"] == "Selam!"
    assert data["message"]["direction"] == "visitor"
    assert data["message"]["source"] == "visitor"
    assert persisted_before_forward == {
        "count": 1,
        "text": "Selam!",
        "direction": "visitor",
    }

    with SessionLocal() as db:
        session = db.get(ChatSession, uuid.UUID(sid))
        assert session.last_visitor_message_at is not None
        assert session.notified_at is not None
        msg = db.query(ChatMessage).filter(ChatMessage.telegram_message_id == 9001).one()
        assert msg.text == "Selam!"


def test_visitor_message_kept_when_telegram_fails(chat_client, monkeypatch):
    client, SessionLocal = chat_client
    sid = client.post("/api/session").json()["data"]["session_id"]
    monkeypatch.setattr(chat_module, "send_visitor_message", lambda *a, **k: None)

    resp = client.post(
        "/api/chat/message",
        json={"session_id": sid, "text": "Still saved?"},
    )
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["forwarded"] is False
    assert data["message"]["text"] == "Still saved?"

    with SessionLocal() as db:
        assert db.query(ChatMessage).count() == 1


def test_telegram_webhook_reply_routing_and_idempotency(chat_client, monkeypatch):
    client, SessionLocal = chat_client
    monkeypatch.setattr(settings, "TELEGRAM_CHAT_ID", "8872462585")
    monkeypatch.setattr(settings, "TELEGRAM_WEBHOOK_SECRET", "top-secret")
    monkeypatch.setattr(chat_module, "send_visitor_message", lambda *a, **k: 501)

    sid = client.post("/api/session").json()["data"]["session_id"]
    client.post("/api/chat/message", json={"session_id": sid, "text": "Question"})

    # Reject wrong webhook secret
    bad_resp = client.post(
        "/api/telegram/webhook",
        json={"message": {"message_id": 601, "chat": {"id": 8872462585}, "text": "Hi"}},
        headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
    )
    assert bad_resp.status_code == 403

    # Valid reply linked via reply_to_message.message_id
    update = {
        "message": {
            "message_id": 601,
            "chat": {"id": 8872462585},
            "from": {"is_bot": False},
            "reply_to_message": {"message_id": 501, "text": f"New message [session:{sid}]"},
            "text": "Welcome! How can I help?",
        }
    }
    headers = {"X-Telegram-Bot-Api-Secret-Token": "top-secret"}
    resp = client.post("/api/telegram/webhook", json=update, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["ok"] is True
    assert data["message"]["direction"] == "operator"
    assert data["message"]["source"] == "operator"
    assert data["message"]["text"] == "Welcome! How can I help?"

    # Duplicate webhook delivery is idempotent
    resp_dup = client.post("/api/telegram/webhook", json=update, headers=headers)
    assert resp_dup.status_code == 200
    assert resp_dup.json()["data"]["message"]["id"] == data["message"]["id"]

    # Edited operator message updates existing record
    edited_update = {
        "edited_message": {
            "message_id": 601,
            "chat": {"id": 8872462585},
            "from": {"is_bot": False},
            "reply_to_message": {"message_id": 501},
            "text": "Welcome! Edited reply.",
        }
    }
    resp_edit = client.post("/api/telegram/webhook", json=edited_update, headers=headers)
    assert resp_edit.status_code == 200
    assert resp_edit.json()["data"]["message"]["text"] == "Welcome! Edited reply."

    # Fallback `/reply <uuid> <text>` routing works
    cmd_update = {
        "message": {
            "message_id": 602,
            "chat": {"id": 8872462585},
            "from": {"is_bot": False},
            "text": f"/reply {sid} Follow-up reply",
        }
    }
    resp_cmd = client.post("/api/telegram/webhook", json=cmd_update, headers=headers)
    assert resp_cmd.status_code == 200
    assert resp_cmd.json()["data"]["message"]["text"] == "Follow-up reply"

    with SessionLocal() as db:
        session = db.get(ChatSession, uuid.UUID(sid))
        assert session.last_operator_reply_at is not None

    history = client.get(f"/api/messages?session_id={sid}").json()["data"]["messages"]
    assert [(m["direction"], m["text"]) for m in history] == [
        ("visitor", "Question"),
        ("operator", "Welcome! Edited reply."),
        ("operator", "Follow-up reply"),
    ]
