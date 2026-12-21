"""Only admins create and update events; students get 403.

Seam 1: HTTP routes, the in-memory database and a signed-in user.
"""

from __future__ import annotations

import pytest

import services.events as events_module

EVENT = {"title": "E1", "starts_at": "2030-01-01T10:00:00Z", "ends_at": "2030-01-01T12:00:00Z"}


@pytest.fixture(autouse=True)
def db(fake_db, monkeypatch):
    db = fake_db(events_module, tables={"events": []})
    monkeypatch.setattr(events_module.notification_orchestrator, "notify_event_reminder", lambda **_k: None)
    return db


def test_event_create_student_forbidden(login):
    res = login("student").post("/events/", json=EVENT)

    assert res.status_code == 403


def test_event_create_admin_allowed(login):
    admin = login("admin")

    res = admin.post("/events/", json=EVENT)
    assert res.status_code == 200, res.text
    up = admin.put(f"/events/{res.json()['id']}", json={"location": "Auditorium"})

    assert up.status_code == 200, up.text
    assert up.json()["location"] == "Auditorium"


def test_event_update_student_forbidden(login, db):
    eid = login("admin").post("/events/", json=EVENT).json()["id"]

    up = login("student").put(f"/events/{eid}", json={"title": "Nope"})

    assert up.status_code == 403
    assert db.tables["events"][0]["title"] == "E1"
