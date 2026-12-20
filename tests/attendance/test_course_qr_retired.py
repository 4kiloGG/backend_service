"""A course-wide QR registers students in a course run; it never records attendance."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import services.attendance as attendance_module
from main import app
from security.authz import UserContext, get_current_user
from tests.fakes.supabase import FakeSupabase


@pytest.fixture
def client(monkeypatch):
    fake = FakeSupabase({"courses": [{"id": "course-1"}]})
    monkeypatch.setattr(attendance_module, "get_supabase_client", lambda: fake)
    monkeypatch.setattr(attendance_module, "get_student_id_by_userid", lambda _uid: "s-1")
    yield fake
    app.dependency_overrides.pop(get_current_user, None)


def _as(role: str) -> TestClient:
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="u-1", role=role)
    return TestClient(app)


def test_scanning_a_course_qr_does_not_record_attendance(client):
    resp = _as("student").post("/attendance/qr", json={"student_id": "", "qr_code": "course:course-1"})
    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "course_qr_is_for_registration"
    assert client.tables.get("attendance", []) == []


def test_course_attendance_qr_endpoint_points_to_registration_qr(client):
    resp = _as("admin").get("/attendance/qr/course/course-1")
    assert resp.status_code == 410
    assert resp.json()["error"]["message"] == "use_course_run_registration_qr"
