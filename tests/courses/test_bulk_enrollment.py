"""Bulk enrollment reads existing registrations once and inserts the rest in one query."""

from __future__ import annotations

import pytest

import services.course_runs as course_runs_module
import services.courses as courses_module
from tests.fakes.supabase import FakeQuery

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


def test_thirty_students_enroll_in_one_read_and_one_insert(db, admin, monkeypatch):
    calls = []
    original_execute = FakeQuery.execute

    def counting_execute(self):
        calls.append((self._table, self._op))
        return original_execute(self)

    monkeypatch.setattr(FakeQuery, "execute", counting_execute)
    students = [f"s-{i}" for i in range(30)]

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": students, "run_id": RUN},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 25, "already": 5, "marked_completed": 0}
    enrollment_calls = [op for table, op in calls if table == "course_enrollments"]
    assert enrollment_calls == ["select", "insert"]
    assert len(db.tables["course_enrollments"]) == 30


def test_completed_marks_new_and_existing_rows_without_per_student_queries(db, admin, monkeypatch):
    calls = []
    original_execute = FakeQuery.execute

    def counting_execute(self):
        calls.append((self._table, self._op))
        return original_execute(self)

    monkeypatch.setattr(FakeQuery, "execute", counting_execute)

    resp = admin.post(
        f"/courses/{COURSE}/enrollments",
        json={"student_ids": ["s-0", "s-1", "s-new"], "run_id": RUN, "completed": True},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"added": 1, "already": 2, "marked_completed": 3}
    enrollment_calls = [op for table, op in calls if table == "course_enrollments"]
    assert enrollment_calls == ["select", "insert", "update"]
    rows = {row["student_id"]: row for row in db.tables["course_enrollments"]}
    assert all(rows[sid].get("completed_at") for sid in ("s-0", "s-1", "s-new"))
