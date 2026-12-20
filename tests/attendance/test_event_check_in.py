"""Event check-in works only while the event's QR window is live, once per student.

Seam 1 with the patched clock (2026-12-20 09:00 UTC). The event runs 10:00-12:00
UTC; its QR window is the default, 22:00 UTC the day before until 12:00.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from postgrest.exceptions import APIError

import services.attendance as attendance_module

EVENT = "33333333-3333-4333-8333-333333333333"
START = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=2)


@pytest.fixture
def db(fake_db, monkeypatch, clock):
    db = fake_db(attendance_module, tables={
        "events": [{"id": EVENT, "starts_at": START.isoformat(), "ends_at": END.isoformat(),
                    "qr_opens_at": (START - timedelta(hours=12)).isoformat(), "qr_closes_at": END.isoformat()}],
        "attendance": [],
    })
    db.unique("attendance", "student_id", "event_id",
              where=lambda r: r.get("event_id") is not None and r.get("duplicate_of") is None)
    monkeypatch.setattr(attendance_module, "get_student_id_by_userid", lambda _uid: "s-1")
    return db


def check_in(login):
    code = login("qr-moderator").get(f"/attendance/qr/event/{EVENT}").json()["payload"]
    return login("student").post("/attendance/qr", json={"qr_code": code})


def error(resp):
    return resp.json()["error"]["message"]


@pytest.mark.parametrize("now", [
    START - timedelta(hours=12),          # the moment the window opens
    START,                                # the start
    END - timedelta(seconds=1),           # just before the end
])
def test_check_in_while_the_window_is_live(db, login, clock, now):
    clock.set(now)
    resp = check_in(login)
    assert resp.status_code in (200, 201)
    assert resp.json()["event_id"] == EVENT


@pytest.mark.parametrize("now", [
    START - timedelta(hours=12, seconds=1),  # before the window opens
    END + timedelta(seconds=1),              # after the event ends
    END + timedelta(days=3),                 # long after
])
def test_check_in_outside_the_window_is_refused(db, login, clock, now):
    clock.set(now)
    resp = check_in(login)
    assert resp.status_code == 403
    assert error(resp) == "event_qr_not_live"
    assert db.tables["attendance"] == []


def test_a_custom_window_is_respected(db, login, clock):
    db.tables["events"][0]["qr_opens_at"] = (START - timedelta(minutes=30)).isoformat()
    clock.set(START - timedelta(hours=1))
    assert error(check_in(login)) == "event_qr_not_live"


def test_a_second_scan_returns_the_same_record(db, login):
    first = check_in(login).json()
    second = check_in(login).json()
    assert second["id"] == first["id"]
    assert len(db.tables["attendance"]) == 1


def test_a_race_on_the_unique_rule_returns_the_existing_record(db, login, monkeypatch):
    real_insert = attendance_module._insert_attendance

    def insert_after_parallel_scan(row):
        real_insert(dict(row))  # the parallel request wins
        return real_insert(row)

    monkeypatch.setattr(attendance_module, "_insert_attendance", insert_after_parallel_scan)
    resp = check_in(login)
    assert resp.status_code in (200, 201)
    assert len(db.tables["attendance"]) == 1


def test_an_old_event_with_no_window_uses_the_default_rule(db, login, clock):
    db.tables["events"][0].update({"ends_at": None, "qr_opens_at": None, "qr_closes_at": None})
    clock.set(START + timedelta(hours=2, minutes=30))  # inside the 3-hour default length
    assert check_in(login).status_code in (200, 201)
