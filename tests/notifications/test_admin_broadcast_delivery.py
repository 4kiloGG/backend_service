"""Admin broadcasts deliver their push and in-app notifications instead of dropping them."""

from __future__ import annotations

import pytest

import services.notifications.channels.in_app as in_app
import services.notifications.orchestrator as orchestrator
from services.notifications.broadcast.service import broadcast_service
from services.notifications.preferences.service import notification_preferences_service

STUDENTS = [{"id": "s-1", "user_id": "u-1", "role": "student", "account_verified": "active", "email": "s@example.com", "first_name": "S"}]


@pytest.fixture
def delivered(fake_db, monkeypatch):
    db = fake_db(orchestrator, tables={"students": STUDENTS, "broadcast_history": [], "notification_preferences": []})
    monkeypatch.setattr(broadcast_service, "supabase", db)
    monkeypatch.setattr(notification_preferences_service, "supabase", db)
    sent = {"push": [], "in_app": []}

    def fake_push(user_ids, **_kwargs):
        sent["push"].extend(user_ids)
        return {uid: {"success": True, "message": "ok"} for uid in user_ids}

    def fake_in_app(**kwargs):
        sent["in_app"].append(kwargs["user_id"])
        return {"id": "n-1", **kwargs}

    monkeypatch.setattr(orchestrator.expo_push_service, "send_push_to_users", fake_push)
    monkeypatch.setattr(in_app._service, "create_notification", fake_in_app)
    return sent


@pytest.mark.parametrize(
    "path, kwargs",
    [
        ("/admin/broadcast/send", {"json": {"title": "t", "message": "m", "target_type": "specific_users", "target_user_ids": ["u-1"],
                                           "channels": {"email": False, "push": True, "in_app": True}}}),
        ("/admin/broadcast/quick-send", {"params": {"title": "t", "message": "m", "target_type": "students"}}),
    ],
)
def test_broadcast_reaches_each_recipient(delivered, login, path, kwargs):
    resp = login("admin").post(path, **kwargs)
    assert resp.status_code == 200, resp.text
    assert delivered["in_app"] == ["u-1"]
    assert delivered["push"] == ["u-1"]
