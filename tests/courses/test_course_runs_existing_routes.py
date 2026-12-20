"""Older admin routes (enrollments, offerings) attach their rows to a course run."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import services.course_curriculum.writer as writer_module
import services.course_runs as course_runs_module
import services.courses as courses_module
from main import app
from security.authz import UserContext, get_current_user
from tests.fakes.supabase import FakeSupabase

COURSE = "c0000000-0000-0000-0000-000000000001"
OTHER_COURSE = "c0000000-0000-0000-0000-000000000002"


@pytest.fixture
def db(monkeypatch):
    fake = FakeSupabase(
        {
            "courses": [
                {"id": COURSE, "code": "BIB101", "title": "Bible basics"},
                {"id": OTHER_COURSE, "code": "HIS101", "title": "Church history"},
            ],
            "course_runs": [
                {"id": "run-2018", "course_id": COURSE, "ec_year": 2018, "batch_year": None, "status": "completed", "created_at": "2025-10-01"},
                {"id": "run-2019", "course_id": COURSE, "ec_year": 2019, "batch_year": None, "status": "open", "created_at": "2026-10-01"},
                {"id": "run-other", "course_id": OTHER_COURSE, "ec_year": 2019, "batch_year": None, "status": "open", "created_at": "2026-10-01"},
            ],
        }
    )
    for module in (course_runs_module, courses_module, writer_module):
        monkeypatch.setattr(module, "get_supabase_client", lambda: fake)
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="u-admin", role="admin")
    yield fake
    app.dependency_overrides.pop(get_current_user, None)


def test_admin_enrollment_without_run_goes_to_the_current_run(db):
    resp = TestClient(app).post(f"/courses/{COURSE}/enrollments", json={"student_ids": ["s-1"]})
    assert resp.status_code == 200, resp.text
    assert [(e["run_id"], e["student_id"]) for e in db.tables["course_enrollments"]] == [("run-2019", "s-1")]


def test_admin_enrollment_into_a_named_run(db):
    client = TestClient(app)
    client.post(f"/courses/{COURSE}/enrollments", json={"student_ids": ["s-1"], "run_id": "run-2018"})
    again = client.post(f"/courses/{COURSE}/enrollments", json={"student_ids": ["s-1"], "run_id": "run-2019"})
    assert again.json()["added"] == 1  # same student, new year = new registration
    assert sorted(e["run_id"] for e in db.tables["course_enrollments"]) == ["run-2018", "run-2019"]


def test_enrollment_run_must_belong_to_the_course(db):
    resp = TestClient(app).post(f"/courses/{COURSE}/enrollments", json={"student_ids": ["s-1"], "run_id": "run-other"})
    assert resp.status_code == 400


def test_new_offering_without_run_goes_to_the_current_run(db):
    resp = TestClient(app).post(
        f"/courses/{COURSE}/offerings",
        json={"cohort": "Saturday", "meeting_day": "saturday", "meeting_time": "09:00", "timezone": "Africa/Addis_Ababa"},
    )
    assert resp.status_code in (200, 201), resp.text
    assert db.tables["course_offerings"][0]["run_id"] == "run-2019"
