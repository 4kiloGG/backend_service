"""Every event has a start, an end and a QR live window that ends with the event.

Seam 1: HTTP routes, the in-memory database and a signed-in admin. Updates are
checked against the stored event merged with the change.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import services.events as events_module

START = datetime(2027, 1, 10, 10, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=2)


def iso(dt: datetime) -> str:
    return dt.isoformat()


def stored_event(**overrides):
    row = {
        "id": "ev-1", "title": "Timket", "description": None, "location": "Church",
        "starts_at": iso(START), "ends_at": iso(END),
        "qr_opens_at": iso(START - timedelta(hours=12)), "qr_closes_at": iso(END),
        "image_path": None, "image_alt": None, "created_at": iso(START - timedelta(days=30)), "updated_at": None,
    }
    row.update(overrides)
    return row


@pytest.fixture
def db(fake_db, monkeypatch):
    db = fake_db(events_module, tables={"events": [stored_event()], "students": []})
    monkeypatch.setattr(events_module.notification_orchestrator, "notify_event_reminder", lambda **_k: None)
    return db


@pytest.fixture
def admin(login):
    return login("admin")


def error(resp):
    body = resp.json()["error"]
    return " ".join([body["message"], *(f["message"] for f in body.get("fields", []))])


# Create ----------------------------------------------------------------------

def test_a_new_event_gets_the_default_qr_window(db, admin):
    resp = admin.post("/events/", json={"title": "Fasika", "starts_at": iso(START), "ends_at": iso(END)})
    assert resp.status_code == 200
    body = resp.json()
    assert datetime.fromisoformat(body["qr_opens_at"]) == START - timedelta(hours=12)
    assert datetime.fromisoformat(body["qr_closes_at"]) == END


def test_a_chosen_qr_window_is_kept(db, admin):
    opens, closes = START - timedelta(hours=1), END - timedelta(minutes=30)
    resp = admin.post("/events/", json={"title": "Fasika", "starts_at": iso(START), "ends_at": iso(END),
                                        "qr_opens_at": iso(opens), "qr_closes_at": iso(closes)})
    assert resp.status_code == 200
    assert datetime.fromisoformat(resp.json()["qr_closes_at"]) == closes


@pytest.mark.parametrize("body, code", [
    ({"starts_at": iso(START)}, "ends_at"),                                         # an end is required
    ({"starts_at": iso(START), "ends_at": iso(START)}, "ends_at_before_starts_at"),  # must be after the start
    ({"starts_at": iso(START), "ends_at": iso(END), "qr_closes_at": iso(END + timedelta(minutes=1))}, "qr_window_after_event_end"),
    ({"starts_at": iso(START), "ends_at": iso(END), "qr_opens_at": iso(END), "qr_closes_at": iso(END - timedelta(hours=1))}, "qr_opens_after_closes"),
])
def test_bad_times_are_refused_on_create(db, admin, body, code):
    resp = admin.post("/events/", json={"title": "Fasika", **body})
    assert resp.status_code == 422
    assert code in error(resp)


# Update (checked against the stored event) -------------------------------------

def test_an_end_alone_cannot_move_before_the_start(db, admin):
    resp = admin.put("/events/ev-1", json={"ends_at": iso(START - timedelta(hours=2))})
    assert resp.status_code == 422
    assert "ends_at_before_starts_at" in error(resp)
    assert db.tables["events"][0]["ends_at"] == iso(END)


def test_a_start_alone_cannot_move_after_the_end(db, admin):
    resp = admin.put("/events/ev-1", json={"starts_at": iso(END + timedelta(hours=1))})
    assert resp.status_code == 422
    assert "ends_at_before_starts_at" in error(resp)


def test_dates_in_other_time_zones_are_compared_as_times(db, admin):
    # 12:30 in Addis Ababa (UTC+3) is 09:30 UTC, before the 10:00 UTC start.
    resp = admin.put("/events/ev-1", json={"ends_at": "2027-01-10T12:30:00+03:00"})
    assert resp.status_code == 422


def test_a_qr_close_after_the_end_is_refused_on_update(db, admin):
    resp = admin.put("/events/ev-1", json={"qr_closes_at": iso(END + timedelta(minutes=5))})
    assert resp.status_code == 422
    assert "qr_window_after_event_end" in error(resp)


def test_moving_a_default_window_event_moves_its_window(db, admin):
    new_start, new_end = START + timedelta(days=1), END + timedelta(days=1)
    resp = admin.put("/events/ev-1", json={"starts_at": iso(new_start), "ends_at": iso(new_end)})
    assert resp.status_code == 200
    body = resp.json()
    assert datetime.fromisoformat(body["qr_opens_at"]) == new_start - timedelta(hours=12)
    assert datetime.fromisoformat(body["qr_closes_at"]) == new_end


def test_shortening_an_event_keeps_a_custom_window_only_if_it_still_fits(db, admin):
    db.tables["events"][0]["qr_closes_at"] = iso(END - timedelta(minutes=30))  # custom close
    resp = admin.put("/events/ev-1", json={"ends_at": iso(END - timedelta(hours=1))})
    assert resp.status_code == 422
    assert "qr_window_after_event_end" in error(resp)


def test_a_title_change_leaves_the_times_alone(db, admin):
    resp = admin.put("/events/ev-1", json={"title": "Timket 2019"})
    assert resp.status_code == 200
    assert datetime.fromisoformat(resp.json()["ends_at"]) == END


# Time zones ------------------------------------------------------------------

def test_times_with_and_without_an_offset_can_be_mixed(db, admin):
    """A time without an offset is UTC, so a form that mixes both is still checked and saved."""
    resp = admin.post("/events/", json={
        "title": "Fasika",
        "starts_at": "2027-01-10T10:00",
        "ends_at": "2027-01-10T15:00:00+03:00",
    })
    assert resp.status_code == 200
    saved = db.tables["events"][-1]
    assert saved["starts_at"] == "2027-01-10T10:00:00+00:00"
    assert saved["ends_at"] == "2027-01-10T12:00:00+00:00"


def test_an_update_without_an_offset_is_checked_against_the_stored_times(db, admin):
    resp = admin.put("/events/ev-1", json={"ends_at": "2027-01-10T13:00"})
    assert resp.status_code == 200
    assert db.tables["events"][0]["ends_at"] == "2027-01-10T13:00:00+00:00"


def test_addis_ababa_times_are_saved_as_the_same_moment_in_utc(db, admin):
    resp = admin.put("/events/ev-1", json={"ends_at": "2027-01-10T16:30:00+03:00"})
    assert resp.status_code == 200
    assert db.tables["events"][0]["ends_at"] == "2027-01-10T13:30:00+00:00"


# The notice sent when an event is created ------------------------------------

@pytest.mark.parametrize("starts, ends, expected", [
    (timedelta(hours=3), timedelta(hours=5), "in 3 hours"),
    (timedelta(minutes=-5), timedelta(hours=2), "now"),
    (timedelta(hours=-3), timedelta(hours=-1), None),   # already over: nobody is told
])
def test_the_notice_says_when_the_event_is(db, admin, clock, monkeypatch, starts, ends, expected):
    db.tables["students"] = [{"id": "s-1", "user_id": "u-1", "role": "student", "account_status": "active",
                              "account_verified": True}]
    told = []
    monkeypatch.setattr(events_module, "active_user_ids", lambda _sb: ["u-1"])
    monkeypatch.setattr(events_module.notification_orchestrator, "notify_event_reminder", lambda **kw: told.append(kw))
    now = clock.now()
    resp = admin.post("/events/", json={"title": "Fasika", "starts_at": iso(now + starts), "ends_at": iso(now + ends)})
    assert resp.status_code == 200, resp.text
    assert [kw["time_until"] for kw in told] == ([expected] if expected else [])
    assert all(kw["location"] is None for kw in told)
