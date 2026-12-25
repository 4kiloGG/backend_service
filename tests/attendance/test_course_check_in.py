"""Course check-in rules: registered students, open runs, open windows, one record per run-week.

Seam 1: HTTP routes, the in-memory database, a signed-in test user and the patched clock.
The attendance window and Course Week resolution are the real code.

Times: both offerings meet in Addis Ababa (UTC+3). The Sunday offering meets at 12:00
local (09:00 UTC), the Monday one at 18:00 local (15:00 UTC); each window opens 30
minutes before and closes 60 minutes after the meeting. The clock starts on Sunday
2026-12-20 at 09:00 UTC, the Sunday meeting of week 2.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import services.attendance as attendance_module
import services.course_curriculum.reader as reader_module

RUN = "run-1"
SUN = "off-sun"
MON = "off-mon"


def utc(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc).isoformat()


def offering(id_, day, local_time, run=RUN):
    return {
        "id": id_, "course_id": "course-1", "run_id": run, "label": id_, "cohort": id_,
        "meeting_day": day, "meeting_time": local_time, "timezone": "Africa/Addis_Ababa",
        "attendance_window_minutes": 60, "release_offset_minutes": 30,
        "created_at": utc(1, 0), "updated_at": utc(1, 0),
    }


def week(id_, offering_id, number, released_at, published=True):
    return {
        "id": id_, "offering_id": offering_id, "week_number": number, "title": None, "notes": None,
        "is_published": published, "released_at": released_at, "created_at": utc(1, 0),
    }


@pytest.fixture
def db(fake_db, monkeypatch, clock):
    db = fake_db(
        attendance_module,
        reader_module,
        tables={
            "course_runs": [
                {"id": RUN, "course_id": "course-1", "ec_year": 2019, "status": "open"},
                {"id": "run-done", "course_id": "course-1", "ec_year": 2018, "status": "completed"},
            ],
            "course_offerings": [
                offering(SUN, "sunday", "12:00"),
                offering(MON, "monday", "18:00"),
                offering("off-done", "sunday", "12:00", run="run-done"),
                offering("off-noweek", "sunday", "12:00"),
            ],
            "course_weeks": [
                week("w-sun-1", SUN, 1, utc(13, 8, 30)),
                week("w-sun-2", SUN, 2, utc(20, 8, 30)),
                week("w-sun-3", SUN, 3, utc(27, 8, 30)),
                week("w-mon-2", MON, 2, utc(21, 14, 30)),
                week("w-done-2", "off-done", 2, utc(20, 8, 30)),
                # Released only after this meeting: the old code fell back to it anyway.
                week("w-noweek-1", "off-noweek", 1, utc(27, 8, 30)),
            ],
            "course_enrollments": [
                {"id": "e-1", "course_id": "course-1", "run_id": RUN, "student_id": "s-1"},
                {"id": "e-2", "course_id": "course-1", "run_id": "run-done", "student_id": "s-1"},
            ],
            "attendance": [],
        },
    )
    db.unique("attendance", "student_id", "run_id", "week_number", where=lambda row: row.get("run_id") is not None)
    student = {"id": "s-1"}
    monkeypatch.setattr(attendance_module, "get_student_id_by_userid", lambda _uid: student["id"])
    db.student = student
    return db


def check_in(login, offering_id):
    code = login("qr-moderator").get(f"/attendance/qr/offering/{offering_id}").json()["payload"]
    return login("student").post("/attendance/qr", json={"qr_code": code})


def error(resp):
    return resp.json()["error"]["message"]


def test_a_registered_student_checks_in_for_this_weeks_meeting(db, login):
    resp = check_in(login, SUN)
    assert resp.status_code == 200
    assert resp.json()["course_offering_id"] == SUN
    assert resp.json()["week_id"] == "w-sun-2"
    [row] = db.tables["attendance"]
    assert (row["run_id"], row["week_number"], row["week_id"], row["course_offering_id"]) == (RUN, 2, "w-sun-2", SUN)
    assert row["course_id"] == "course-1"


def test_scanning_twice_returns_the_same_record(db, login):
    first = check_in(login, SUN).json()
    assert check_in(login, SUN).json()["id"] == first["id"]
    assert len(db.tables["attendance"]) == 1


def test_another_offering_in_the_same_week_returns_the_existing_record(db, login, clock):
    first = check_in(login, SUN).json()
    clock.set(datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc))  # Monday's meeting, week 2
    second = check_in(login, MON)
    assert second.status_code == 200
    assert second.json()["id"] == first["id"]
    assert len(db.tables["attendance"]) == 1


def test_a_new_week_is_a_new_record(db, login, clock):
    check_in(login, SUN)
    clock.set(datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))  # next Sunday, week 3
    resp = check_in(login, SUN)
    assert resp.status_code == 200
    assert [r["week_number"] for r in db.tables["attendance"]] == [2, 3]


def test_a_completed_run_is_refused(db, login):
    resp = check_in(login, "off-done")
    assert resp.status_code == 409
    assert error(resp) == "run_completed"
    assert db.tables["attendance"] == []


def test_a_student_not_registered_in_the_run_is_refused(db, login):
    db.student["id"] = "s-2"
    resp = check_in(login, SUN)
    assert resp.status_code == 403
    assert error(resp) == "not_registered"


def test_a_closed_window_is_refused(db, login, clock):
    clock.set(datetime(2026, 12, 20, 10, 1, tzinfo=timezone.utc))  # 61 minutes after the meeting
    resp = check_in(login, SUN)
    assert resp.status_code == 403
    assert error(resp) == "attendance_window_closed"


def test_a_meeting_without_a_released_week_is_refused(db, login):
    resp = check_in(login, "off-noweek")
    assert resp.status_code == 409
    assert error(resp) == "no_course_week"
    assert db.tables["attendance"] == []


def test_an_unpublished_week_does_not_count(db, login):
    db.tables["course_weeks"] = [w for w in db.tables["course_weeks"] if w["id"] != "w-sun-2"]
    db.tables["course_weeks"].append(week("w-sun-2", SUN, 2, utc(20, 8, 30), published=False))
    resp = check_in(login, SUN)
    # Week 1 is the latest published week released before the meeting.
    assert resp.json()["week_id"] == "w-sun-1"


@pytest.mark.parametrize(
    "setup, expected",
    [
        # completed run is checked before registration
        (lambda db, clock: db.student.update(id="s-2"), "run_completed"),
        # registration is checked before the window
        (lambda db, clock: (db.student.update(id="s-2"), clock.set(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))), "not_registered"),
    ],
)
def test_checks_run_in_order(db, login, clock, setup, expected):
    setup(db, clock)
    offering_id = "off-done" if expected == "run_completed" else SUN
    assert error(check_in(login, offering_id)) == expected


def test_window_is_checked_before_the_week(db, login, clock):
    clock.set(datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
    assert error(check_in(login, "off-noweek")) == "attendance_window_closed"


def test_a_race_on_the_unique_index_returns_the_existing_record(db, login, monkeypatch):
    first = check_in(login, SUN).json()
    real_lookup = attendance_module._existing_run_week_record
    calls = {"n": 0}

    def miss_once(*args):
        calls["n"] += 1
        return None if calls["n"] == 1 else real_lookup(*args)

    monkeypatch.setattr(attendance_module, "_existing_run_week_record", miss_once)
    resp = check_in(login, SUN)
    assert resp.status_code == 200
    assert resp.json()["id"] == first["id"]
    assert len(db.tables["attendance"]) == 1


def test_a_week_published_during_the_meeting_counts_for_it(db, login, clock):
    # Week 3 is published 30 minutes into the Sunday 27 meeting; its window closes at 10:00 UTC.
    db.tables["course_weeks"] = [w for w in db.tables["course_weeks"] if w["id"] != "w-sun-3"]
    db.tables["course_weeks"].append(week("w-sun-3", SUN, 3, utc(27, 9, 30)))
    clock.set(datetime(2026, 12, 27, 9, 40, tzinfo=timezone.utc))
    resp = check_in(login, SUN)
    assert resp.status_code in (200, 201)
    assert resp.json()["week_id"] == "w-sun-3"


def test_a_scan_before_this_weeks_lesson_is_published_is_refused(db, login, clock):
    db.tables["course_weeks"] = [w for w in db.tables["course_weeks"] if w["id"] != "w-sun-3"]
    assert check_in(login, SUN).status_code == 200  # week 2, on Sunday 20
    clock.set(datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))  # Sunday 27, week 3 not published yet

    resp = check_in(login, SUN)

    assert resp.status_code == 409
    assert error(resp) == "week_not_published"
    assert [r["week_number"] for r in db.tables["attendance"]] == [2]

    # Once staff publish it, the same student checks in for the new week.
    db.tables["course_weeks"].append(week("w-sun-3", SUN, 3, utc(27, 9, 5)))
    clock.set(datetime(2026, 12, 27, 9, 10, tzinfo=timezone.utc))
    assert check_in(login, SUN).json()["week_id"] == "w-sun-3"


def test_a_student_absent_last_week_is_not_marked_present_for_it(db, login, clock):
    db.tables["course_weeks"] = [w for w in db.tables["course_weeks"] if w["id"] != "w-sun-3"]
    check_in(login, SUN)
    db.tables["course_enrollments"].append({"id": "e-9", "course_id": "course-1", "run_id": RUN, "student_id": "s-9"})
    db.student["id"] = "s-9"
    clock.set(datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))

    assert error(check_in(login, SUN)) == "week_not_published"
    assert [r["student_id"] for r in db.tables["attendance"]] == ["s-1"]


def test_a_week_nobody_attended_yet_still_counts_after_a_skipped_meeting(db, login, clock):
    # Sunday 20 was a holiday: nobody checked in, and staff keep week 2 for Sunday 27.
    db.tables["course_weeks"] = [w for w in db.tables["course_weeks"] if w["id"] != "w-sun-3"]
    clock.set(datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc))

    resp = check_in(login, SUN)

    assert resp.status_code == 200
    assert resp.json()["week_id"] == "w-sun-2"
