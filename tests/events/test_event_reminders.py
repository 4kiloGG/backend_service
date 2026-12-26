"""Tests for Q-d: configurable scheduled event reminders + idempotent dispatch."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
import services.events as events_service
from main import app
from services.notifications.tasks import send_due_event_reminders as celery_send_due_event_reminders

BASE_NOW = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
START = BASE_NOW + timedelta(hours=30)
END = START + timedelta(hours=2)


@pytest.fixture
def rem_db(fake_db, clock, monkeypatch):
    clock.set(BASE_NOW)
    db = fake_db(
        "security.authz",
        "services.events",
        tables={
            "students": [
                {"id": "s-admin", "user_id": "u-admin", "role": "admin", "account_verified": "active"},
                {"id": "s-active", "user_id": "u-active", "role": "student", "account_verified": "active"},
                {"id": "s-grad", "user_id": "u-grad", "role": "student", "account_verified": "graduated"},
                {"id": "s-pend", "user_id": "u-pend", "role": "student", "account_verified": "pending"},
            ],
            "events": [],
            "event_types": [],
            "event_reminder_logs": [],
            "attendance": [],
        },
    )
    sent_calls = []

    def fake_notify(**kwargs):
        sent_calls.append(kwargs)

    monkeypatch.setattr(events_service.notification_orchestrator, "notify_event_reminder", fake_notify)
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db, sent_calls, clock
    authz._CACHE.clear()


def _req(method: str, path: str, user_id: str = "u-admin", **kwargs):
    client = TestClient(app)
    return client.request(method, path, headers={"Authorization": f"Bearer tok-{user_id}"}, **kwargs)


def test_create_update_and_validate_reminder_offsets(rem_db):
    # Default [1440] when omitted
    default_resp = _req(
        "POST",
        "/events/",
        json={"title": "Default Reminder Event", "starts_at": START.isoformat(), "ends_at": END.isoformat()},
    )
    assert default_resp.status_code == 200, default_resp.text
    ev = default_resp.json()
    assert ev["reminder_offsets_minutes"] == [1440]

    # Custom offsets deduplicated & sorted descending
    custom_resp = _req(
        "POST",
        "/events/",
        json={
            "title": "Multi Reminder Event",
            "starts_at": START.isoformat(),
            "ends_at": END.isoformat(),
            "reminder_offsets_minutes": [60, 1440, 60],
        },
    )
    assert custom_resp.status_code == 200, custom_resp.text
    assert custom_resp.json()["reminder_offsets_minutes"] == [1440, 60]

    # Empty list disables reminders
    upd_resp = _req("PUT", f"/events/{ev['id']}", json={"reminder_offsets_minutes": []})
    assert upd_resp.status_code == 200, upd_resp.text
    assert upd_resp.json()["reminder_offsets_minutes"] == []

    # Invalid offsets -> 422
    for bad in ([0], [50000], [60, 120, 180, 240, 300, 360]):
        resp = _req(
            "POST",
            "/events/",
            json={
                "title": "Bad Offsets",
                "starts_at": START.isoformat(),
                "ends_at": END.isoformat(),
                "reminder_offsets_minutes": bad,
            },
        )
        assert resp.status_code == 422, f"{bad} -> {resp.status_code}"


def test_scheduled_event_reminders_lifecycle_and_rbac(rem_db):
    db, sent_calls, clock = rem_db

    # Non-admin denied
    assert _req("POST", "/events/reminders/run", user_id="u-active").status_code == 403

    ev_multi = _req(
        "POST",
        "/events/",
        json={
            "title": "Fellowship Night",
            "starts_at": START.isoformat(),
            "ends_at": END.isoformat(),
            "location": "Main Hall",
            "reminder_offsets_minutes": [1440, 60],
        },
    ).json()
    _req(
        "POST",
        "/events/",
        json={
            "title": "Silent Event",
            "starts_at": START.isoformat(),
            "ends_at": END.isoformat(),
            "reminder_offsets_minutes": [],
        },
    )
    sent_calls.clear()  # ignore creation-time notification

    # 30 hours before start -> nothing due
    r0 = _req("POST", "/events/reminders/run")
    assert r0.status_code == 200
    assert r0.json()["sent_count"] == 0

    # 20 hours before start -> ONLY 1440 reminder fires, active users only (admin + active)
    clock.set(START - timedelta(hours=20))
    r1 = _req("POST", "/events/reminders/run")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["sent_count"] == 1
    assert body1["items"][0]["offset_minutes"] == 1440
    assert body1["items"][0]["event_id"] == ev_multi["id"]
    assert set(sent_calls[-1]["user_ids"]) == {"u-admin", "u-active"}

    # Re-running immediately sends 0 (idempotent)
    r1_dup = celery_send_due_event_reminders()
    assert r1_dup["sent_count"] == 0

    # 30 minutes before start -> ONLY 60 reminder fires
    clock.set(START - timedelta(minutes=30))
    r2 = _req("POST", "/events/reminders/run")
    assert r2.status_code == 200
    assert r2.json()["sent_count"] == 1
    assert r2.json()["items"][0]["offset_minutes"] == 60

    # Rescheduling starts_at allows a fresh reminder for the new scheduled_for
    new_start = START + timedelta(days=3)
    new_end = new_start + timedelta(hours=2)
    _req(
        "PUT",
        f"/events/{ev_multi['id']}",
        json={"starts_at": new_start.isoformat(), "ends_at": new_end.isoformat()},
    )
    clock.set(new_start - timedelta(hours=23))
    r3 = _req("POST", "/events/reminders/run")
    assert r3.status_code == 200
    assert r3.json()["sent_count"] == 1
    assert r3.json()["items"][0]["offset_minutes"] == 1440

    # Past event never fires
    clock.set(new_start + timedelta(hours=1))
    r4 = _req("POST", "/events/reminders/run")
    assert r4.status_code == 200
    assert r4.json()["sent_count"] == 0


def _due_event(db):
    db.unique("event_reminder_logs", "event_id", "offset_minutes", "scheduled_for")
    db.tables["events"].append({
        "id": "e-1", "title": "Fellowship", "location": None, "reminder_offsets_minutes": [1440],
        "starts_at": (BASE_NOW + timedelta(hours=20)).isoformat(),
        "ends_at": (BASE_NOW + timedelta(hours=22)).isoformat(),
    })


def test_overlapping_runs_send_a_reminder_once(rem_db, after_next_read):
    db, sent, _clock = rem_db
    _due_event(db)
    after_next_read("event_reminder_logs", events_service.send_due_event_reminders)

    second = events_service.send_due_event_reminders()

    assert len(sent) == 1
    assert second.sent_count == 0
    assert len(db.tables["event_reminder_logs"]) == 1


def test_a_reminder_that_could_not_be_sent_is_tried_again(rem_db, monkeypatch):
    db, _sent, _clock = rem_db
    _due_event(db)

    def broken(**_kwargs):
        raise RuntimeError("push service down")

    with monkeypatch.context() as patch:
        patch.setattr(events_service.notification_orchestrator, "notify_event_reminder", broken)
        with pytest.raises(RuntimeError):
            events_service.send_due_event_reminders()

    assert events_service.send_due_event_reminders().sent_count == 1
