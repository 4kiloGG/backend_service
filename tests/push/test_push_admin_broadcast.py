"""POST /push/admin/broadcast sends to every active account, and only those."""

from __future__ import annotations

import pytest

import routers.push.push_router as push_router

STUDENTS = [
    {"id": "s-1", "user_id": "u-active", "account_verified": "active"},
    {"id": "s-2", "user_id": "u-pending", "account_verified": "pending"},
    {"id": "s-3", "user_id": "u-rejected", "account_verified": "rejected"},
    {"id": "s-4", "user_id": "u-active-2", "account_verified": "active"},
]


@pytest.fixture
def sent(fake_db, monkeypatch):
    fake_db("core.supabase.client", tables={"students": [dict(s) for s in STUDENTS]})
    calls = []

    def fake_send(user_ids, **_kwargs):
        calls.extend(user_ids)
        return {uid: {"success": True, "message": "sent", "sent": 1, "failed": 0} for uid in user_ids}

    monkeypatch.setattr(push_router.expo_push_service, "send_push_to_users", fake_send)
    return calls


def broadcast(login):
    return login("admin").post("/push/admin/broadcast", json={"notification": {"title": "t", "body": "b"}})


def test_only_active_accounts_receive_the_broadcast(sent, login):
    resp = broadcast(login)
    assert resp.status_code == 200
    assert sorted(sent) == ["u-active", "u-active-2"]
    assert resp.json()["total_users"] == 2


def test_no_active_accounts_is_a_successful_empty_broadcast(sent, login, fake_db):
    fake_db("core.supabase.client", tables={"students": [STUDENTS[1]]})
    resp = broadcast(login)
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["total_users"] == 0
    assert sent == []
