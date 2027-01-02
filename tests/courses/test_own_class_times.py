"""Students choose between the class times of their own runs, not every batch's."""

import pytest


def _offering(offering_id, run_id, created_at):
    return {
        "id": offering_id, "course_id": "c-1", "run_id": run_id, "label": offering_id, "cohort": None,
        "meeting_day": "monday", "meeting_time": "14:00:00", "timezone": "Africa/Addis_Ababa",
        "attendance_window_minutes": 30, "release_offset_minutes": 0, "created_at": created_at, "updated_at": created_at,
    }


@pytest.fixture
def db(fake_db):
    return fake_db("services.course_curriculum.reader", "services.utils", tables={
        "students": [{"id": "s-1", "user_id": "u-1"}, {"id": "s-2", "user_id": "u-2"}],
        "course_enrollments": [{"course_id": "c-1", "run_id": "run-2018", "student_id": "s-1"}],
        "course_offerings": [
            _offering("o-2017", "run-2017", "2026-01-01T00:00:00+00:00"),
            _offering("o-2018", "run-2018", "2026-02-01T00:00:00+00:00"),
        ],
    })


def _ids(client, query=""):
    resp = client.get(f"/courses/c-1/offerings{query}")
    assert resp.status_code == 200, resp.text
    return [row["id"] for row in resp.json()]


def test_a_student_gets_the_class_times_of_their_own_run(db, login):
    assert _ids(login("student", user_id="u-1")) == ["o-2018"]


def test_a_student_who_is_not_registered_gets_none(db, login):
    assert _ids(login("student", user_id="u-2")) == []


@pytest.mark.parametrize("role", ["course_manager", "qr-moderator", "admin"])
def test_staff_get_every_class_time_or_only_their_own(db, login, role):
    client = login(role, user_id="u-1")
    assert _ids(client) == ["o-2017", "o-2018"]
    assert _ids(client, "?mine=true") == ["o-2018"]
