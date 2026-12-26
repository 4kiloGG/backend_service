"""Linking Telegram: the app gets a one-time t.me link, the student presses Start, the bot webhook stores the chat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import services.telegram_link as telegram_link
from core.config import get_settings
from main import app
from schemas.profile import StudentProfile

WEBHOOK_SECRET = "hook-secret"


@pytest.fixture
def db(fake_db, clock, monkeypatch):
    for name, value in {"TELEGRAM_BOT_TOKEN": "123:abc", "TELEGRAM_BOT_USERNAME": "GibiGubaeBot",
                        "TELEGRAM_WEBHOOK_SECRET": WEBHOOK_SECRET}.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    replies = []
    monkeypatch.setattr(telegram_link, "_reply", lambda chat_id, text: replies.append((chat_id, text)))
    db = fake_db(
        telegram_link,
        tables={
            "students": [
                {"id": "s-1", "user_id": "u-1", "first_name": "Abebe", "role": "student",
                 "account_verified": "active", "telegram_chat_id": None},
                {"id": "s-2", "user_id": "u-2", "first_name": "Old", "role": "student",
                 "account_verified": "active", "telegram_chat_id": "555"},
            ],
            "telegram_link_codes": [],
        },
    )
    db.replies = replies
    yield db
    get_settings.cache_clear()


def link_code(login, user="u-1"):
    resp = login("student", user).post("/profile/me/telegram/link")
    assert resp.status_code == 200, resp.text
    url = resp.json()["url"]
    assert url.startswith("https://t.me/GibiGubaeBot?start=")
    return url.split("start=", 1)[1]


def press_start(code, chat_id=555, username="abebe_k", secret=WEBHOOK_SECRET):
    update = {"update_id": 1, "message": {"text": f"/start {code}", "chat": {"id": chat_id},
                                          "from": {"id": chat_id, "username": username}}}
    return TestClient(app).post("/telegram/webhook", json=update,
                                headers={"X-Telegram-Bot-Api-Secret-Token": secret})


def student(db, sid):
    return next(s for s in db.tables["students"] if s["id"] == sid)


def test_pressing_start_links_the_students_chat(db, login):
    code = link_code(login)

    assert press_start(code).status_code == 200
    assert student(db, "s-1")["telegram_chat_id"] == "555"
    assert student(db, "s-1")["telegram_username"] == "abebe_k"
    # The same Telegram chat can't stay linked to someone else's account.
    assert student(db, "s-2")["telegram_chat_id"] is None
    assert StudentProfile(**student(db, "s-1")).telegram_linked is True
    assert StudentProfile(**student(db, "s-2")).telegram_linked is False
    assert db.replies[-1][0] == 555


def test_a_code_works_once(db, login):
    code = link_code(login)
    press_start(code)
    student(db, "s-1")["telegram_chat_id"] = None

    press_start(code, chat_id=777)

    assert student(db, "s-1")["telegram_chat_id"] is None
    assert "expired" in db.replies[-1][1].lower()


def test_an_expired_code_does_not_link(db, login, clock):
    code = link_code(login)
    clock.set(clock.now() + timedelta(minutes=16))

    press_start(code)

    assert student(db, "s-1")["telegram_chat_id"] is None


def test_the_webhook_needs_telegrams_secret(db, login):
    code = link_code(login)

    assert press_start(code, secret="wrong").status_code == 401
    assert student(db, "s-1")["telegram_chat_id"] is None


def test_unlinking_clears_the_chat(db, login):
    press_start(link_code(login))

    assert login("student", "u-1").delete("/profile/me/telegram").status_code == 204
    assert student(db, "s-1")["telegram_chat_id"] is None


def test_without_a_bot_the_link_is_unavailable(db, login, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN")
    get_settings.cache_clear()

    assert login("student", "u-1").post("/profile/me/telegram/link").status_code == 503


def test_two_deliveries_of_one_code_link_one_chat(db, login, after_next_read):
    code = link_code(login)
    after_next_read("telegram_link_codes", lambda: press_start(code, chat_id=111))

    press_start(code, chat_id=222)

    assert student(db, "s-1")["telegram_chat_id"] == "111"
    assert "expired" in dict(db.replies)[222]
