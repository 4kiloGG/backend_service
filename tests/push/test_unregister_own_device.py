"""A user can only switch off their own push devices."""

from __future__ import annotations

import pytest

from services.notifications.channels.push_expo import expo_push_service

TOKEN_1 = "ExponentPushToken[device-of-u-1]"


@pytest.fixture
def db(fake_db, monkeypatch):
    db = fake_db(tables={"device_tokens": [
        {"id": "d-1", "user_id": "u-1", "token": TOKEN_1, "platform": "android", "is_active": True},
    ]})
    monkeypatch.setattr(expo_push_service, "supabase", db)
    return db


def unregister(login, user_id):
    return login("student", user_id=user_id).delete("/push/unregister-device", params={"token": TOKEN_1})


def test_someone_else_cannot_switch_off_my_device(db, login):
    resp = unregister(login, "u-2")
    assert resp.json()["success"] is False
    assert db.tables["device_tokens"][0]["is_active"] is True


def test_i_can_switch_off_my_own_device(db, login):
    resp = unregister(login, "u-1")
    assert resp.json()["success"] is True
    assert db.tables["device_tokens"][0]["is_active"] is False
