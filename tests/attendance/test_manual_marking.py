"""Manual marking (POST /attendance/manual) and undo (DELETE /attendance/{id}).

Seam 1: HTTP routes, the in-memory database and a signed-in test user.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import services.attendance as attendance_module

RUN = "run-1"
SUN = "off-sun"
MON = "off-mon"


def utc(day, hour, minute=0):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc).isoformat()


def offering(id_, run=RUN):
    return {"id": id_, "course_id": "course-1", "run_id": run}


@pytest.fixture
def db(fake_db, clock):
    db = fake_db(
        attendance_module,
        tables={
            "students": [{"id": sid} for sid in ("s-1", "s-2", "s-3")],
            "course_runs": [
                {"id": RUN, "course_id": "course-1", "ec_year": 2019, "status": "open"},
                {"id": "run-done", "course_id": "course-1", "ec_year": 2018, "status": "completed"},
            ],
            "course_offerings": [
                offering(SUN),
                offering(MON),
                offering("off-done", run="run-done"),
                offering("off-norun", run=None),
            ],
            "course_weeks": [
                {"id": "w-sun-2", "offering_id": SUN, "week_number": 2},
                {"id": "w-mon-2", "offering_id": MON, "week_number": 2},
                {"id": "w-done-1", "offering_id": "off-done", "week_number": 1},
                {"id": "w-norun-1", "offering_id": "off-norun", "week_number": 1},
            ],
            "course_enrollments": [
                {"id": "e-1", "run_id": RUN, "student_id": "s-1"},
                {"id": "e-2", "run_id": RUN, "student_id": "s-2"},
                {"id": "e-3", "run_id": "run-done", "student_id": "s-1"},
            ],
            "events": [{"id": "ev-1", "title": "Vigil"}],
            "attendance": [],
        },
    )
    db.unique("attendance", "student_id", "run_id", "week_number", where=lambda row: row.get("run_id") is not None)
    db.unique(
        "attendance", "student_id", "event_id",
        where=lambda row: row.get("event_id") is not None and not row.get("duplicate_of"),
    )
    return db


def mark(login, role="qr-moderator", user_id=None, **body):
    return login(role, user_id).post("/attendance/manual", json=body)


def outcomes(resp):
    return {r["student_id"]: r["outcome"] for r in resp.json()}


# Offering targets --------------------------------------------------------------


def test_marking_registered_students_for_a_week(db, login):
    resp = mark(login, user_id="u-mod", course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1", "s-2"])

    assert resp.status_code == 200
    assert outcomes(resp) == {"s-1": "marked", "s-2": "marked"}
    rows = sorted(db.tables["attendance"], key=lambda r: r["student_id"])
    assert [(r["run_id"], r["week_number"], r["week_id"], r["course_offering_id"]) for r in rows] == [
        (RUN, 2, "w-sun-2", SUN), (RUN, 2, "w-sun-2", SUN)
    ]
    assert {r["method"] for r in rows} == {"manual"}
    assert {r["recorded_by"] for r in rows} == {"u-mod"}  # the caller, not an id they send
    assert resp.json()[0]["record"]["week_number"] == 2


def test_students_not_registered_in_the_run_are_reported_and_not_marked(db, login):
    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1", "s-3"])

    assert outcomes(resp) == {"s-1": "marked", "s-3": "not_registered"}
    assert [r["student_id"] for r in db.tables["attendance"]] == ["s-1"]
    [refused] = [r for r in resp.json() if r["student_id"] == "s-3"]
    assert refused["record"] is None


def test_unknown_students_are_reported(db, login):
    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-404"])

    assert outcomes(resp) == {"s-404": "student_not_found"}
    assert db.tables["attendance"] == []


def test_a_student_already_counted_that_week_is_reported_with_the_existing_record(db, login):
    db.tables["attendance"].append({
        "id": "a-qr", "student_id": "s-1", "run_id": RUN, "week_number": 2, "course_offering_id": MON,
        "course_id": "course-1", "event_id": None, "week_id": "w-mon-2", "timestamp": utc(21, 15), "method": "qr",
        "recorded_by": None,
    })

    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1"])

    [result] = resp.json()
    assert result["outcome"] == "already_marked"
    assert result["record"]["id"] == "a-qr"  # the QR scan at the other offering counts
    assert len(db.tables["attendance"]) == 1


def test_the_same_student_twice_in_one_request_is_marked_once(db, login):
    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1", "s-1"])

    assert [r["outcome"] for r in resp.json()] == ["marked", "already_marked"]
    assert len(db.tables["attendance"]) == 1


def test_the_week_is_required_for_an_offering(db, login):
    resp = mark(login, course_offering_id=SUN, student_ids=["s-1"])

    assert resp.status_code == 422
    assert db.tables["attendance"] == []


def test_the_week_must_belong_to_the_offering(db, login):
    resp = mark(login, course_offering_id=SUN, week_id="w-mon-2", student_ids=["s-1"])

    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "week_not_in_offering"


def test_an_unknown_offering_is_404(db, login):
    resp = mark(login, course_offering_id="off-404", week_id="w-sun-2", student_ids=["s-1"])

    assert resp.status_code == 404


def test_a_completed_run_is_read_only(db, login):
    resp = mark(login, course_offering_id="off-done", week_id="w-done-1", student_ids=["s-1"])

    assert resp.status_code == 409
    assert resp.json()["error"]["message"] == "run_completed"


def test_an_offering_outside_any_run_has_nobody_registered(db, login):
    resp = mark(login, course_offering_id="off-norun", week_id="w-norun-1", student_ids=["s-1"])

    assert outcomes(resp) == {"s-1": "not_registered"}


def test_the_retired_course_target_is_refused(db, login):
    resp = mark(login, course_id="course-1", student_ids=["s-1"])

    assert resp.status_code == 422


def test_moderator_id_from_older_app_builds_is_ignored(db, login):
    resp = mark(
        login, user_id="u-mod", moderator_id="made-up", course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1"]
    )

    assert resp.status_code == 200
    assert db.tables["attendance"][0]["recorded_by"] == "u-mod"


@pytest.mark.parametrize("role", ["admin", "qr-moderator", "course_manager"])
def test_staff_who_may_mark_an_offering(db, login, role):
    assert mark(login, role, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1"]).status_code == 200


def test_students_may_not_mark(db, login):
    assert mark(login, "student", course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1"]).status_code == 403


# Event targets ---------------------------------------------------------------


def test_marking_an_event(db, login):
    resp = mark(login, "admin", user_id="u-admin", event_id="ev-1", student_ids=["s-1", "s-3"])

    assert resp.status_code == 200
    # Events have no registration: anyone can be marked.
    assert outcomes(resp) == {"s-1": "marked", "s-3": "marked"}
    assert {(r["event_id"], r["run_id"], r["recorded_by"]) for r in db.tables["attendance"]} == {("ev-1", None, "u-admin")}


def test_an_event_already_attended_is_reported(db, login):
    mark(login, event_id="ev-1", student_ids=["s-1"])

    resp = mark(login, event_id="ev-1", student_ids=["s-1"])

    assert outcomes(resp) == {"s-1": "already_marked"}
    assert len(db.tables["attendance"]) == 1


def test_an_unknown_event_is_404(db, login):
    assert mark(login, event_id="ev-404", student_ids=["s-1"]).status_code == 404


def test_course_managers_may_not_mark_events(db, login):
    resp = mark(login, "course_manager", event_id="ev-1", student_ids=["s-1"])

    assert resp.status_code == 403
    assert db.tables["attendance"] == []


def test_exactly_one_target(db, login):
    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", event_id="ev-1", student_ids=["s-1"])

    assert resp.status_code == 422


# Undo ------------------------------------------------------------------------


@pytest.fixture
def records(db):
    db.tables["attendance"] += [
        {"id": "a-course", "student_id": "s-1", "run_id": RUN, "week_number": 2, "course_offering_id": SUN,
         "event_id": None, "method": "qr", "timestamp": utc(20, 9)},
        {"id": "a-event", "student_id": "s-1", "run_id": None, "week_number": None, "course_offering_id": None,
         "event_id": "ev-1", "method": "manual", "timestamp": utc(10, 15)},
        {"id": "a-event-dup", "student_id": "s-1", "run_id": None, "week_number": None, "course_offering_id": None,
         "event_id": "ev-1", "method": "qr", "timestamp": utc(10, 16), "duplicate_of": "a-event"},
        {"id": "a-done", "student_id": "s-1", "run_id": "run-done", "week_number": 1, "course_offering_id": "off-done",
         "event_id": None, "method": "manual", "timestamp": utc(1, 9)},
    ]
    return db


def ids(db):
    return sorted(r["id"] for r in db.tables["attendance"])


@pytest.mark.parametrize("role", ["admin", "qr-moderator", "course_manager"])
def test_staff_undo_a_course_record(records, login, role):
    resp = login(role).delete("/attendance/a-course")

    assert resp.status_code == 204
    assert "a-course" not in ids(records)


def test_after_undo_the_week_can_be_marked_again(records, login):
    login("admin").delete("/attendance/a-course")

    resp = mark(login, course_offering_id=SUN, week_id="w-sun-2", student_ids=["s-1"])

    assert outcomes(resp) == {"s-1": "marked"}


def test_undoing_an_event_record_removes_its_repeats_too(records, login):
    assert login("qr-moderator").delete("/attendance/a-event").status_code == 204

    assert ids(records) == ["a-course", "a-done"]


def test_course_managers_may_not_undo_event_records(records, login):
    resp = login("course_manager").delete("/attendance/a-event")

    assert resp.status_code == 403
    assert "a-event" in ids(records)


def test_students_may_not_undo(records, login):
    assert login("student").delete("/attendance/a-course").status_code == 403


def test_undo_in_a_completed_run_is_refused(records, login):
    resp = login("admin").delete("/attendance/a-done")

    assert resp.status_code == 409
    assert "a-done" in ids(records)


def test_undoing_an_unknown_record_is_404(records, login):
    resp = login("admin").delete("/attendance/a-404")

    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "attendance_not_found"
