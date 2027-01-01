"""Bulk enrollment reads existing registrations once and inserts the rest in one query."""

from __future__ import annotations

import pytest

import services.course_runs as course_runs_module
import services.courses as courses_module

COURSE = "c0000000-0000-0000-0000-000000000001"
RUN = "run-2019"


@pytest.fixture
def db(fake_db):
    return fake_db(
        courses_module,
        course_runs_module,
        tables={
            "courses": [{"id": COURSE, "code": "BIB101", "title": "Bible basics"}],
            "course_runs": [
                {
                    "id": RUN,
                    "course_id": COURSE,
                    "ec_year": 2019,
                    "batch_year": None,
                    "status": "open",
                    "created_at": "2026-10-01",
                }
            ],
            "course_enrollments": [
                {"id": f"e-{i}", "course_id": COURSE, "run_id": RUN, "student_id": f"s-{i}"}
                for i in range(5)
            ],
        },
    )


@pytest.fixture
def admin(login):
    return login("admin", "u-admin")


def test_thirty_students_enroll_preserving_existing(db, admin):
    students = [f"s-{i}" for i in range(30)]

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": students, "run_id": RUN},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 25, "already": 5, "marked_completed": 0}
    assert len(db.tables["course_enrollments"]) == 30
    enrolled = {row["student_id"] for row in db.tables["course_enrollments"]}
    assert enrolled == set(students)


def test_more_than_one_hundred_students_enroll(db, admin):
    students = [f"b-{i}" for i in range(130)]

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": students, "run_id": RUN},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 130, "already": 0, "marked_completed": 0}
    assert len(db.tables["course_enrollments"]) == 135
    enrolled = {row["student_id"] for row in db.tables["course_enrollments"]}
    assert set(students) <= enrolled


def test_completed_marks_new_and_existing_rows(db, admin):
    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": ["s-0", "s-1", "s-new"], "run_id": RUN, "completed": True},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 1, "already": 2, "marked_completed": 3}
    rows = {row["student_id"]: row for row in db.tables["course_enrollments"]}
    assert all(rows[sid].get("completed_at") for sid in ("s-0", "s-1", "s-new"))


def test_marking_many_existing_rows_completed_stays_under_the_url_limit(
    db, admin, monkeypatch,
):
    # A long `in.(...)` list makes PostgREST URLs too long, so ids go in chunks of 100.
    from tests.fakes.supabase import FakeQuery

    sizes = []
    real_in = FakeQuery.in_

    def spy(self, column, values):
        values = list(values)
        sizes.append(len(values))
        return real_in(self, column, values)

    monkeypatch.setattr(FakeQuery, "in_", spy)
    db.tables["course_enrollments"].extend(
        {"id": f"m-{i}", "course_id": COURSE, "run_id": RUN, "student_id": f"m-{i}"}
        for i in range(250)
    )

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": [f"m-{i}" for i in range(250)], "run_id": RUN, "completed": True},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 0, "already": 250, "marked_completed": 250}
    assert max(sizes) <= 100
    marked = [r for r in db.tables["course_enrollments"] if r["id"].startswith("m-")]
    assert all(r.get("completed_at") for r in marked)


def _with_member_ids(db):
    db.tables["students"] = [
        {"id": "s-1", "member_id": "GG-2017-0001"},
        {"id": "s-9", "member_id": "GG-2017-0009"},
    ]


def test_students_can_be_added_by_the_member_id_staff_see(db, admin):
    _with_member_ids(db)

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        # s-1 is already in the course, and s-9 is named twice
        json={"student_ids": ["GG-2017-0001", "gg-2017-0009", "s-9"], "run_id": RUN},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 1, "already": 2, "marked_completed": 0}
    assert db.tables["course_enrollments"][-1]["student_id"] == "s-9"


def test_an_unknown_member_id_is_named_and_nobody_is_added(db, admin):
    _with_member_ids(db)

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": ["GG-2017-0009", "GG-2017-9999"], "run_id": RUN},
    )

    assert resp.status_code == 404
    assert "GG-2017-9999" in resp.text and "GG-2017-0009" not in resp.text
    assert len(db.tables["course_enrollments"]) == 5
