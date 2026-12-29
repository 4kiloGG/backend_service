"""The database keeps event times and event attendance consistent (migration 20261222000000)."""

from __future__ import annotations

import pytest
from postgrest.exceptions import APIError

TITLE = "SEAM3 event"


@pytest.fixture
def db(local_db):
    local_db.table("events").delete().eq("title", TITLE).execute()
    yield local_db
    local_db.table("events").delete().eq("title", TITLE).execute()


def insert_event(db, **times):
    return db.table("events").insert({"title": TITLE, **times}).execute().data[0]


def test_an_event_without_a_window_gets_the_default(db):
    row = insert_event(db, starts_at="2027-02-01T10:00:00+00:00", ends_at="2027-02-01T12:00:00+00:00")
    assert row["qr_opens_at"].startswith("2027-01-31T22:00:00")
    assert row["qr_closes_at"].startswith("2027-02-01T12:00:00")


@pytest.mark.parametrize("times, code", [
    ({"starts_at": "2027-02-01T10:00:00+00:00"}, "23502"),                                           # no end
    ({"starts_at": "2027-02-01T10:00:00+00:00", "ends_at": "2027-02-01T10:00:00+00:00"}, "23514"),   # end not after start
    ({"starts_at": "2027-02-01T10:00:00+00:00", "ends_at": "2027-02-01T12:00:00+00:00",
      "qr_closes_at": "2027-02-01T12:30:00+00:00"}, "23514"),                                        # window past the end
])
def test_bad_event_times_are_refused(db, times, code):
    with pytest.raises(APIError) as caught:
        insert_event(db, **times)
    assert caught.value.code == code


def test_a_student_counts_once_per_event(db):
    students = db.table("students").select("id").limit(1).execute().data
    if not students:
        pytest.skip("the local database has no students (run scripts/seed_demo_users.py)")
    event = insert_event(db, starts_at="2027-02-01T10:00:00+00:00", ends_at="2027-02-01T12:00:00+00:00")
    record = {"student_id": students[0]["id"], "event_id": event["id"], "method": "qr"}
    db.table("attendance").insert(record).execute()
    with pytest.raises(APIError) as caught:
        db.table("attendance").insert(record).execute()
    assert caught.value.code == "23505"
