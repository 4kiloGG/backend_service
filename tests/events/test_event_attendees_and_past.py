"""Event attendees, the student's ``attended`` flag, and paged past/upcoming events."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import services.events as events_module
import security.authz as authz
from main import app
from fastapi.testclient import TestClient

EVENT = "ev-1"


def iso(dt: datetime) -> str:
    return dt.isoformat()


def event_row(id_, starts_at: datetime, **overrides):
    row = {
        "id": id_,
        "title": id_,
        "description": None,
        "location": None,
        "starts_at": iso(starts_at),
        "ends_at": iso(starts_at + timedelta(hours=2)),
        "qr_opens_at": iso(starts_at - timedelta(hours=12)),
        "qr_closes_at": iso(starts_at + timedelta(hours=2)),
        "image_path": None,
        "image_alt": None,
        "created_at": iso(starts_at - timedelta(days=3)),
        "updated_at": None,
    }
    row.update(overrides)
    return row


def attendance_row(id_, student_id, event_id, timestamp, method="qr", duplicate_of=None):
    return {
        "id": id_,
        "student_id": student_id,
        "event_id": event_id,
        "timestamp": iso(timestamp),
        "method": method,
        "duplicate_of": duplicate_of,
    }


# Attendees ---------------------------------------------------------------------


@pytest.fixture
def db(fake_db, clock):
    return fake_db(
        events_module,
        tables={
            "events": [event_row(EVENT, datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc))],
            "students": [
                {
                    "id": "s-1",
                    "user_id": "u-1",
                    "first_name": "Ada",
                    "last_name": "Lovelace",
                    "batch_year": 2016,
                    "academic_year": "4",
                },
                {
                    "id": "s-2",
                    "user_id": "u-2",
                    "first_name": "Bekele",
                    "last_name": "",
                    "batch_year": None,
                    "academic_year": "graduate",
                },
            ],
            "attendance": [
                attendance_row("a-1", "s-2", EVENT, datetime(2026, 12, 10, 10, 5, tzinfo=timezone.utc), "manual"),
                attendance_row("a-2", "s-1", EVENT, datetime(2026, 12, 10, 10, 10, tzinfo=timezone.utc), "qr"),
                attendance_row(
                    "a-3", "s-1", EVENT, datetime(2026, 12, 10, 10, 15, tzinfo=timezone.utc), "qr", duplicate_of="a-2"
                ),
            ],
        },
    )


def test_attendees_lists_each_counted_student_with_name_batch_time_and_method(db, login):
    resp = login("admin").get(f"/events/{EVENT}/attendees")

    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 2  # the repeat check-in with duplicate_of is skipped
    by_name = {item["name"]: item for item in items}
    assert by_name["Ada Lovelace"]["batch_year"] == 2016
    assert by_name["Ada Lovelace"]["method"] == "qr"
    assert by_name["Ada Lovelace"]["timestamp"].startswith("2026-12-10T10:10")
    assert by_name["Bekele"]["batch_year"] is None
    assert by_name["Bekele"]["method"] == "manual"
    assert set(items[0]) == {"name", "batch_year", "timestamp", "method"}


@pytest.mark.parametrize("role, code", [("admin", 200), ("qr-moderator", 200), ("student", 403), ("course_manager", 403)])
def test_attendees_is_for_event_staff_only(db, login, role, code):
    assert login(role).get(f"/events/{EVENT}/attendees").status_code == code


def test_unknown_event_attendees_is_404(db, login):
    resp = login("admin").get("/events/ev-missing/attendees")

    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "event_not_found"


# Past and upcoming paging -------------------------------------------------------


@pytest.fixture
def paged_db(fake_db, clock):
    now = clock.now()
    events = [
        event_row("ev-old", now - timedelta(days=5)),
        event_row("ev-tie-a", now - timedelta(days=2)),
        event_row("ev-tie-b", now - timedelta(days=2)),
        event_row("ev-tie-c", now - timedelta(days=2)),
        event_row("ev-up-a", now + timedelta(days=2)),
        event_row("ev-up-b", now + timedelta(days=2)),
        event_row("ev-up-later", now + timedelta(days=5)),
    ]
    return fake_db(events_module, tables={"events": events, "attendance": []})


def _walk(client, base_params):
    cursor = None
    seen = []
    while True:
        params = {**base_params, "limit": 2, **({"cursor": cursor} if cursor else {})}
        resp = client.get("/events", params=params)
        assert resp.status_code == 200, resp.text
        body = resp.json()
        seen.extend(item["id"] for item in body["items"])
        cursor = body["next_cursor"]
        if not cursor:
            return seen


def test_past_events_are_newest_first_and_page_across_ties(paged_db):
    client = TestClient(app)
    ids = _walk(client, {"when": "past"})

    assert ids == ["ev-tie-c", "ev-tie-b", "ev-tie-a", "ev-old"]


def test_upcoming_is_the_default_and_pages_oldest_first_across_ties(paged_db):
    client = TestClient(app)
    ids = _walk(client, {})

    assert ids == ["ev-up-a", "ev-up-b", "ev-up-later"]
    assert _walk(client, {"when": "upcoming"}) == ids


def test_events_upcoming_route_keeps_working(paged_db):
    client = TestClient(app)
    resp = client.get("/events/upcoming?days=30&limit=2")

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [item["id"] for item in body["items"]] == ["ev-up-a", "ev-up-b"]
    assert body["next_cursor"]


def test_past_cursor_is_timestamp_pipe_id_and_bad_cursor_is_400(paged_db):
    client = TestClient(app)
    first = client.get("/events", params={"when": "past", "limit": 2}).json()
    cursor = first["next_cursor"]

    assert "|" in cursor
    resp = client.get("/events", params={"when": "past", "limit": 2, "cursor": cursor})
    assert resp.status_code == 200
    assert [item["id"] for item in resp.json()["items"]] == ["ev-tie-a", "ev-old"]

    bad = client.get("/events", params={"when": "past", "cursor": "not-a-cursor"})
    assert bad.status_code == 400
    assert bad.json()["error"]["message"] == "invalid_cursor"


def test_events_and_events_upcoming_share_the_timestamp_id_cursor(paged_db):
    client = TestClient(app)
    first = client.get("/events", params={"when": "upcoming", "limit": 2}).json()

    second = client.get(
        "/events/upcoming",
        params={"days": 30, "limit": 2, "cursor": first["next_cursor"]},
    )

    assert second.status_code == 200, second.text
    assert [item["id"] for item in second.json()["items"]] == ["ev-up-later"]


# attended flag (real optional-user dependency) ----------------------------------


@pytest.fixture
def attended_db(fake_db, monkeypatch, clock):
    now = clock.now()
    events = [
        event_row("ev-attended", now - timedelta(days=1)),
        event_row("ev-missed", now - timedelta(days=2)),
        event_row("ev-upcoming", now + timedelta(days=1)),
    ]
    attendance = [
        attendance_row("a-1", "s-1", "ev-attended", now - timedelta(hours=20), "qr"),
        attendance_row("a-2", "s-1", "ev-attended", now - timedelta(hours=19), "qr", duplicate_of="a-1"),
        attendance_row("a-3", "s-1", "ev-upcoming", now - timedelta(hours=1), "qr"),
    ]
    students = [
        {
            "id": "s-1",
            "user_id": "u-student",
            "role": "student",
            "account_verified": "active",
            "first_name": "Ada",
            "last_name": "Lovelace",
        }
    ]
    db = fake_db("security.authz", events_module, tables={
        "events": events,
        "attendance": attendance,
        "students": students,
    })
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _get(path, user_id=None):
    headers = {"Authorization": f"Bearer tok-{user_id}"} if user_id else {}
    return TestClient(app).get(path, headers=headers)


def test_event_list_and_detail_carry_attended_true_and_false(attended_db):
    listing = _get("/events?when=past", "u-student").json()["items"]
    by_id = {item["id"]: item["attended"] for item in listing}
    assert by_id == {"ev-attended": True, "ev-missed": False}

    upcoming = _get("/events/upcoming", "u-student").json()["items"]
    assert {item["id"]: item["attended"] for item in upcoming} == {"ev-upcoming": True}

    assert _get("/events/ev-attended", "u-student").json()["attended"] is True
    assert _get("/events/ev-missed", "u-student").json()["attended"] is False


def test_anonymous_event_reads_are_unattended(attended_db):
    listing = _get("/events?when=past").json()["items"]
    assert {item["attended"] for item in listing} == {False}
    assert _get("/events/ev-attended").json()["attended"] is False


def test_an_event_in_progress_is_upcoming_until_it_ends(fake_db, clock):
    start = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
    fake_db(events_module, tables={"events": [event_row("running", start)], "attendance": [], "students": []})
    client = TestClient(app)

    def ids(when):
        return [e["id"] for e in client.get("/events", params={"when": when}).json()["items"]]

    clock.set(start + timedelta(hours=1))
    assert (ids("upcoming"), ids("past")) == (["running"], [])
    clock.set(start + timedelta(hours=2, minutes=1))
    assert (ids("upcoming"), ids("past")) == ([], ["running"])
