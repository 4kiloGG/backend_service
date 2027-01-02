"""A student's attendance history (GET /attendance/me) and the staff list (GET /attendance).

Seam 1: HTTP routes, the in-memory database, a signed-in test user and the patched clock.
Which weeks are held comes from the real meeting schedule and week release times.

Times: both offerings of the run meet in Addis Ababa (UTC+3). The Sunday offering meets
at 12:00 local (09:00 UTC), the Monday one at 18:00 local (15:00 UTC); each window opens
30 minutes before and closes 60 minutes after the meeting. December 2026: the 13th, 20th
and 27th are Sundays.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import services.attendance as attendance_module
import services.attendance_history as history_module
import services.course_curriculum.reader as reader_module

RUN = "run-1"
OTHER_RUN = "run-2"
SUN = "off-sun"
MON = "off-mon"


def at(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)


def utc(day, hour, minute=0):
    return at(day, hour, minute).isoformat()


def offering(id_, day, local_time, run=RUN, course="course-1"):
    return {
        "id": id_, "course_id": course, "run_id": run, "label": id_, "cohort": id_,
        "meeting_day": day, "meeting_time": local_time, "timezone": "Africa/Addis_Ababa",
        "attendance_window_minutes": 60, "release_offset_minutes": 30,
        "created_at": utc(1, 0), "updated_at": utc(1, 0),
    }


def week(id_, offering_id, number, released_at, published=True, title=None):
    return {
        "id": id_, "offering_id": offering_id, "week_number": number, "title": title or f"Week {number}",
        "notes": None, "is_published": published, "released_at": released_at, "created_at": utc(1, 0),
    }


def record(id_, student, *, run=None, week_number=None, offering_id=None, event=None, when=None, method="qr", **extra):
    return {
        "id": id_, "student_id": student, "run_id": run, "week_number": week_number,
        "course_offering_id": offering_id, "course_id": "course-1" if run else None,
        "event_id": event, "week_id": None, "timestamp": when or utc(13, 9), "method": method,
        "recorded_by": None, **extra,
    }


@pytest.fixture
def db(fake_db, monkeypatch, clock):
    db = fake_db(
        attendance_module,
        history_module,
        reader_module,
        tables={
            "courses": [
                {"id": "course-1", "title": "Bible basics"},
                {"id": "course-2", "title": "Church history"},
            ],
            "course_runs": [
                {"id": RUN, "course_id": "course-1", "ec_year": 2019, "batch_year": 2016, "status": "open"},
                {"id": OTHER_RUN, "course_id": "course-2", "ec_year": 2019, "batch_year": None, "status": "open"},
                {"id": "run-unregistered", "course_id": "course-2", "ec_year": 2018, "batch_year": None, "status": "open"},
            ],
            "course_offerings": [
                offering(SUN, "sunday", "12:00"),
                offering(MON, "monday", "18:00"),
                offering("off-2", "sunday", "12:00", run=OTHER_RUN, course="course-2"),
            ],
            "course_weeks": [
                week("w-sun-1", SUN, 1, utc(13, 8, 30), title="Creation"),
                week("w-sun-2", SUN, 2, utc(20, 8, 30), title="The fall"),
                week("w-sun-3", SUN, 3, utc(27, 8, 30)),
                week("w-mon-2", MON, 2, utc(21, 14, 30)),
                week("w-mon-3", MON, 3, utc(28, 14, 30)),
                week("w-2-1", "off-2", 1, utc(20, 8, 30)),
            ],
            "course_enrollments": [
                {"id": "e-1", "course_id": "course-1", "run_id": RUN, "student_id": "s-1"},
                {"id": "e-2", "course_id": "course-2", "run_id": OTHER_RUN, "student_id": "s-1"},
            ],
            "events": [
                {"id": "ev-1", "title": "Timket vigil", "starts_at": utc(10, 15), "ends_at": utc(10, 18)},
                {"id": "ev-2", "title": "Fasting retreat", "starts_at": utc(18, 6), "ends_at": utc(18, 12)},
            ],
            "attendance": [],
        },
    )
    student = {"id": "s-1"}
    monkeypatch.setattr(history_module, "get_student_id_by_userid", lambda _uid: student["id"])
    db.student = student
    clock.set(at(21, 17))  # Monday evening, after both week-2 meetings ended
    return db


def my_history(login, **params):
    return login("student").get("/attendance/me", params=params)


def run_of(body, run_id):
    [run] = [r for r in body["runs"] if r["run_id"] == run_id]
    return run


def weeks_of(body, run_id):
    return {w["week_number"]: w for w in run_of(body, run_id)["weeks"]}


# Student history ---------------------------------------------------------------


def test_every_held_week_is_listed_present_or_absent(db, login):
    db.tables["attendance"].append(record("a-1", "s-1", run=RUN, week_number=2, offering_id=SUN, when=utc(20, 9, 5)))

    resp = my_history(login)

    assert resp.status_code == 200
    weeks = weeks_of(resp.json(), RUN)
    assert sorted(weeks) == [1, 2]  # week 3's meetings haven't happened yet
    assert weeks[1]["present"] is False
    assert weeks[1]["timestamp"] is None and weeks[1]["method"] is None
    assert weeks[1]["title"] == "Creation"
    assert weeks[2]["present"] is True
    assert weeks[2]["method"] == "qr"
    assert weeks[2]["course_offering_id"] == SUN
    assert weeks[2]["timestamp"].startswith("2026-12-20T09:05")


def test_a_run_shows_its_course_and_counts(db, login):
    db.tables["attendance"].append(record("a-1", "s-1", run=RUN, week_number=2, offering_id=SUN))

    run = run_of(my_history(login).json(), RUN)

    assert run["course_id"] == "course-1"
    assert run["course_title"] == "Bible basics"
    assert (run["ec_year"], run["batch_year"], run["status"]) == (2019, 2016, "open")
    assert (run["week_count"], run["present_count"]) == (2, 1)


def test_attending_another_offering_of_the_run_counts_for_the_week(db, login):
    db.tables["attendance"].append(record("a-1", "s-1", run=RUN, week_number=2, offering_id=MON, when=utc(21, 15)))

    week2 = weeks_of(my_history(login).json(), RUN)[2]

    assert week2["present"] is True
    assert week2["course_offering_id"] == MON


def test_a_week_is_not_held_until_its_attendance_window_closes(db, login, clock):
    clock.set(at(20, 9, 30))  # during the Sunday meeting of week 2

    assert sorted(weeks_of(my_history(login).json(), RUN)) == [1]


def test_a_week_checked_into_during_its_meeting_shows_present(db, login, clock):
    clock.set(at(20, 9, 30))
    db.tables["attendance"].append(record("a-1", "s-1", run=RUN, week_number=2, offering_id=SUN, when=utc(20, 9, 10)))

    weeks = weeks_of(my_history(login).json(), RUN)

    assert sorted(weeks) == [1, 2]
    assert weeks[2]["present"] is True


def test_a_week_held_only_at_one_offering_is_held_for_the_run(db, login, clock):
    clock.set(at(27, 11))  # Sunday's week-3 meeting is over; Monday's isn't yet

    assert sorted(weeks_of(my_history(login).json(), RUN)) == [1, 2, 3]


def test_unpublished_weeks_are_never_held(db, login):
    for row in db.tables["course_weeks"]:
        if row["id"] == "w-sun-1":
            row["is_published"] = False

    assert sorted(weeks_of(my_history(login).json(), RUN)) == [2]


def test_a_skipped_week_is_not_held(db, login, clock):
    # Week 2 released before week 1's meeting closed: that meeting counted for week 2.
    for row in db.tables["course_weeks"]:
        if row["id"] == "w-sun-2":
            row["released_at"] = utc(13, 8, 45)
    clock.set(at(13, 11))

    assert sorted(weeks_of(my_history(login).json(), RUN)) == [2]


@pytest.mark.parametrize(
    "registered, expected",
    [
        (utc(13, 9, 59), [1, 2]),  # week 1's check-in was still open
        (utc(13, 10, 1), [2]),
        (utc(20, 12), [2]),  # after Sunday's class, before Monday's for the same week
        (utc(21, 16, 30), []),
    ],
)
def test_weeks_count_from_the_day_the_student_registered(db, login, registered, expected):
    db.tables["course_enrollments"][0]["enrolled_at"] = registered

    run = run_of(my_history(login).json(), RUN)

    assert [w["week_number"] for w in run["weeks"]] == expected
    assert run["week_count"] == len(expected)


def test_a_week_attended_before_registering_still_counts(db, login):
    db.tables["course_enrollments"][0]["enrolled_at"] = utc(14, 0)
    db.tables["attendance"].append(record("a-1", "s-1", run=RUN, week_number=1, offering_id=SUN, method="manual"))

    run = run_of(my_history(login).json(), RUN)

    assert (run["present_count"], run["week_count"]) == (1, 2)


def test_other_students_records_do_not_count(db, login):
    db.tables["attendance"].append(record("a-x", "s-2", run=RUN, week_number=1, offering_id=SUN))

    assert weeks_of(my_history(login).json(), RUN)[1]["present"] is False


def test_records_counting_towards_no_week_are_left_out(db, login):
    # From before run-week counting: no run, no week number.
    db.tables["attendance"].append(record("a-old", "s-1", offering_id=SUN))

    weeks = weeks_of(my_history(login).json(), RUN)

    assert weeks[1]["present"] is False and weeks[2]["present"] is False


def test_every_registered_run_is_listed(db, login):
    body = my_history(login).json()

    assert {r["run_id"] for r in body["runs"]} == {RUN, OTHER_RUN}
    assert sorted(weeks_of(body, OTHER_RUN)) == [1]


def test_a_run_with_no_meetings_yet_has_no_weeks(db, login, clock):
    clock.set(at(13, 8))  # before the first meeting of either run

    run = run_of(my_history(login).json(), RUN)

    assert run["weeks"] == []
    assert (run["week_count"], run["present_count"]) == (0, 0)


def test_events_the_student_attended_are_listed_once(db, login):
    db.tables["attendance"] += [
        record("a-ev1", "s-1", event="ev-1", when=utc(10, 15, 5)),
        record("a-ev1-dup", "s-1", event="ev-1", when=utc(10, 15, 6), duplicate_of="a-ev1"),
        record("a-ev2", "s-1", event="ev-2", when=utc(18, 6, 30), method="manual"),
        record("a-other", "s-2", event="ev-1"),
    ]

    events = my_history(login).json()["events"]

    assert [e["event_id"] for e in events] == ["ev-2", "ev-1"]  # newest first
    assert events[0]["title"] == "Fasting retreat"
    assert events[0]["method"] == "manual"
    assert events[1]["starts_at"].startswith("2026-12-10T15:00")
    assert events[1]["timestamp"].startswith("2026-12-10T15:05")


def test_filtering_to_one_run(db, login):
    db.tables["attendance"].append(record("a-ev1", "s-1", event="ev-1"))

    body = my_history(login, run_id=RUN).json()

    assert [r["run_id"] for r in body["runs"]] == [RUN]
    assert body["events"] == []  # a run's card shows that run only


def test_filtering_to_a_run_the_student_is_not_registered_in(db, login):
    resp = my_history(login, run_id="run-unregistered")

    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "not_registered"


def test_a_user_without_a_student_profile_gets_404(db, login):
    db.student["id"] = None

    resp = my_history(login)

    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "student_profile_not_found"


def test_history_needs_sign_in(db):
    from fastapi.testclient import TestClient

    from main import app

    assert TestClient(app).get("/attendance/me").status_code == 401


# Staff list ------------------------------------------------------------------


@pytest.fixture
def listed(db):
    db.tables["attendance"] += [
        record("a-1", "s-1", run=RUN, week_number=1, offering_id=SUN, when=utc(13, 9), week_id="w-sun-1"),
        record("a-2", "s-2", run=RUN, week_number=2, offering_id=MON, when=utc(21, 15), week_id="w-mon-2"),
        record("a-3", "s-1", run=OTHER_RUN, week_number=1, offering_id="off-2", when=utc(20, 9)),
    ]
    return db


@pytest.mark.parametrize("role", ["admin", "qr-moderator", "course_manager"])
def test_staff_list_a_runs_attendance(listed, login, role):
    resp = login(role).get("/attendance", params={"run_id": RUN})

    assert resp.status_code == 200
    records = resp.json()["records"]
    assert [r["id"] for r in records] == ["a-2", "a-1"]
    assert (records[0]["run_id"], records[0]["week_number"], records[0]["week_id"]) == (RUN, 2, "w-mon-2")


def test_the_staff_list_names_each_student(listed, login):
    listed.tables["students"] = [
        {"id": "s-1", "first_name": "Sara", "last_name": "Bekele", "member_id": "GG-2016-0042"},
    ]

    records = login("course_manager").get("/attendance", params={"run_id": RUN}).json()["records"]

    assert [(r["student_id"], r["student_name"], r["member_id"]) for r in records] == [
        ("s-2", None, None),  # no such student any more: the record is still listed
        ("s-1", "Sara Bekele", "GG-2016-0042"),
    ]


def test_students_cannot_use_the_staff_list(listed, login):
    assert login("student").get("/attendance", params={"run_id": RUN}).status_code == 403


def test_the_staff_list_still_needs_exactly_one_target(listed, login):
    resp = login("admin").get("/attendance", params={"run_id": RUN, "event_id": "ev-1"})

    assert resp.status_code == 400


def test_paging_the_staff_list_returns_every_record_once(db, login):
    # Two pairs share a timestamp: one manual request used to stamp all its rows alike.
    stamps = [utc(13, 9), utc(13, 9), utc(14, 9), utc(15, 9), utc(15, 9)]
    db.tables["attendance"] += [
        record(f"a-{i}", f"s-{i}", run=RUN, week_number=1, offering_id=SUN, when=when)
        for i, when in enumerate(stamps)
    ]
    client, seen, cursor = login("admin"), [], None
    for _ in range(10):
        params = {"run_id": RUN, "limit": 2, **({"cursor": cursor} if cursor else {})}
        body = client.get("/attendance", params=params).json()
        seen += [r["id"] for r in body["records"]]
        if not body["has_more"]:
            break
        cursor = body["next_cursor"]

    assert sorted(seen) == [f"a-{i}" for i in range(5)]
    assert len(seen) == 5


def test_a_tampered_staff_list_cursor_is_refused(db, login):
    resp = login("admin").get("/attendance", params={"run_id": RUN, "cursor": "2026-12-13T09:00:00+00:00|x),id.gt.("})

    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "invalid_cursor"
