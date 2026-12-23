"""Push goes to Expo in batches of up to 100 messages, not one request per person."""

from __future__ import annotations

import pytest

import services.notifications.channels.in_app as in_app
import services.notifications.channels.push_expo as push_expo
import services.notifications.orchestrator as orchestrator
from services.notifications.broadcast.service import broadcast_service
from services.notifications.preferences.service import notification_preferences_service

USERS = [f"u-{i}" for i in range(250)]
BAD_TOKEN = "ExponentPushToken[u-7]"


class FakeExpo:
    """Stands in for Expo's push endpoint: one ticket per message, in order."""

    def __init__(self):
        self.requests = []

    def post(self, url, json=None, **_kwargs):
        self.requests.append(json)
        tickets = [
            {"status": "error", "details": {"error": "DeviceNotRegistered"}}
            if m["to"] == BAD_TOKEN else {"status": "ok", "id": "t"}
            for m in json
        ]
        return _Response({"data": tickets})


class _Response:
    def __init__(self, body):
        self._body = body

    def raise_for_status(self):
        pass

    def json(self):
        return self._body


@pytest.fixture
def db(fake_db, monkeypatch):
    tables = {
        "students": [
            {"id": f"s-{i}", "user_id": uid, "role": "student", "account_verified": "active",
             "email": f"{uid}@example.com", "first_name": "S"}
            for i, uid in enumerate(USERS)
        ],
        "device_tokens": [
            {"id": f"d-{i}", "user_id": uid, "token": f"ExponentPushToken[{uid}]", "platform": "android",
             "is_active": True}
            for i, uid in enumerate(USERS)
        ],
        "broadcast_history": [],
        "notification_preferences": [
            {"user_id": "u-3", "notification_type": "announcements", "push_enabled": False,
             "email_enabled": True, "in_app_enabled": True},
        ],
    }
    db = fake_db(orchestrator, "core.supabase.client", tables=tables)
    for service in (broadcast_service, notification_preferences_service, push_expo.expo_push_service):
        monkeypatch.setattr(service, "supabase", db)
    monkeypatch.setattr(in_app._service, "create_notification", lambda **kw: {"id": "n", **kw})
    return db


@pytest.fixture
def expo(monkeypatch):
    fake = FakeExpo()
    monkeypatch.setattr(push_expo.requests, "post", fake.post)
    return fake


def test_250_recipients_make_3_expo_requests(db, expo, login):
    resp = login("admin").post("/push/admin/broadcast", json={"notification": {"title": "t", "body": "b"}})

    assert resp.status_code == 200, resp.text
    assert [len(batch) for batch in expo.requests] == [100, 100, 50]
    assert resp.json()["total_users"] == 250
    assert resp.json()["success_count"] == 249
    assert resp.json()["failure_count"] == 1


def test_a_token_expo_rejects_is_switched_off(db, expo, login):
    login("admin").post("/push/admin/broadcast", json={"notification": {"title": "t", "body": "b"}})

    active = {row["token"]: row["is_active"] for row in db.tables["device_tokens"]}
    assert active[BAD_TOKEN] is False
    assert sum(active.values()) == 249


def test_orchestrator_batches_and_keeps_push_preferences(db, expo):
    # Large broadcasts are queued and the worker calls dispatch_batch, so test it directly.
    results = orchestrator.notification_orchestrator.dispatch_batch(
        {"title": "t", "message": "m", "type": "announcement", "template_key": "k"},
        USERS,
        ["push"],
    )

    assert [len(batch) for batch in expo.requests] == [100, 100, 49]
    sent_to = {m["to"] for batch in expo.requests for m in batch}
    assert "ExponentPushToken[u-3]" not in sent_to
    assert results["u-3"]["push"]["reason"] == "preference_disabled"
    assert results["u-0"]["push"]["success"] is True
    assert results["u-7"]["push"]["failed_tokens"] == [BAD_TOKEN]
