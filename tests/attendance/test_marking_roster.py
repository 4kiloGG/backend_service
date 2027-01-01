"""Who can be marked by hand (GET /attendance/roster): the students to choose from, for every staff role
that may mark, without opening the full student list to them.

Seam 1: HTTP routes, the in-memory database and a signed-in test user.
"""

from __future__ import annotations

import pytest

import services.attendance as attendance_module
import services.attendance_roster as roster_module

RUN = "run-1"


def student(sid, first, batch, status="active"):
    return {"id": sid, "first_name": first, "last_name": "Test", "member_id": f"GG-{batch}-{sid}", "batch_year": batch,
            "academic_year": None, "account_verified": status, "phone": "0911", "email": "x@aau.edu.et"}


@pytest.fixture
def db(fake_db, clock):
    return fake_db(attendance_module, roster_module, tables={
        "students": [student("s-1", "Sara", 2018), student("s-2", "Abel", 2019), student("s-3", "Hana", 2019),
                     student("s-4", "Pending", 2019, status="pending")],
        "course_runs": [{"id": RUN, "course_id": "c-1", "ec_year": 2019, "status": "open"}],
        "course_offerings": [{"id": "off-sun", "course_id": "c-1", "run_id": RUN},
                             {"id": "off-mon", "course_id": "c-1", "run_id": RUN},
                             {"id": "off-norun", "course_id": "c-1", "run_id": None}],
        "course_weeks": [{"id": "w-2", "offering_id": "off-sun", "week_number": 2, "title": "Two"},
                         {"id": "w-1", "offering_id": "off-sun", "week_number": 1, "title": "One"},
                         {"id": "w-mon", "offering_id": "off-mon", "week_number": 1, "title": "One"}],
        "course_enrollments": [{"id": "e-1", "run_id": RUN, "student_id": "s-1"},
                               {"id": "e-2", "run_id": RUN, "student_id": "s-2"}],
        "events": [{"id": "ev-1", "title": "Vigil"}],
        "attendance": [{"id": "a-1", "student_id": "s-1", "run_id": RUN, "week_number": 1, "event_id": None},
                       {"id": "a-2", "student_id": "s-3", "run_id": None, "week_number": None, "event_id": "ev-1"}],
    })


def roster(login, role="qr-moderator", **params):
    return login(role).get("/attendance/roster", params=params)


@pytest.mark.parametrize("role", ["admin", "course_manager", "qr-moderator"])
def test_an_offering_lists_the_students_registered_in_its_run_by_name(db, login, role):
    resp = roster(login, role, course_offering_id="off-sun")
    assert resp.status_code == 200, resp.text
    assert [s["full_name"] for s in resp.json()["students"]] == ["Abel Test", "Sara Test"]
    assert resp.json()["students"][1] == {
        "id": "s-1", "full_name": "Sara Test", "member_id": "GG-2018-s-1", "batch_year": 2018, "year_of_study": 2,
        "already_marked": False,
    }, "no phone, email or other private details"


def test_an_offering_also_lists_its_weeks_in_order(db, login):
    weeks = roster(login, course_offering_id="off-sun").json()["weeks"]
    assert [(w["id"], w["week_number"], w["title"]) for w in weeks] == [("w-1", 1, "One"), ("w-2", 2, "Two")]


def test_a_week_shows_who_already_counts_whichever_offering_they_attended(db, login):
    def marked(offering, week):
        body = roster(login, course_offering_id=offering, week_id=week).json()
        return [s["id"] for s in body["students"] if s["already_marked"]]

    assert marked("off-sun", "w-1") == ["s-1"]
    assert marked("off-mon", "w-mon") == ["s-1"]
    assert marked("off-sun", "w-2") == []


def test_an_event_lists_active_students(db, login):
    body = roster(login, event_id="ev-1").json()
    assert [(s["id"], s["already_marked"]) for s in body["students"]] == [("s-2", False), ("s-3", True), ("s-1", False)]
    assert body["weeks"] == []


def test_an_offering_outside_any_run_has_nobody(db, login):
    assert roster(login, course_offering_id="off-norun").json()["students"] == []


def test_who_may_read_it(db, login):
    assert roster(login, "student", course_offering_id="off-sun").status_code == 403
    assert roster(login, "course_manager", event_id="ev-1").status_code == 403, "managers don't mark events"


def test_bad_targets_are_refused(db, login):
    assert roster(login).status_code == 422
    assert roster(login, course_offering_id="off-sun", event_id="ev-1").status_code == 422
    assert roster(login, course_offering_id="nope").status_code == 404
    assert roster(login, event_id="nope").status_code == 404
    assert roster(login, course_offering_id="off-sun", week_id="w-mon").status_code == 400
