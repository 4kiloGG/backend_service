"""A course-wide QR registers students in a course run; it never records attendance."""

from __future__ import annotations

import pytest

import services.attendance as attendance_module


@pytest.fixture
def client(fake_db, monkeypatch):
    fake = fake_db(attendance_module, tables={"courses": [{"id": "course-1"}]})
    monkeypatch.setattr(attendance_module, "get_student_id_by_userid", lambda _uid: "s-1")
    return fake


def test_scanning_a_course_qr_does_not_record_attendance(client, login):
    resp = login("student").post("/attendance/qr", json={"student_id": "", "qr_code": "course:course-1"})
    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "course_qr_is_for_registration"
    assert client.tables.get("attendance", []) == []


def test_course_attendance_qr_endpoint_points_to_registration_qr(client, login):
    resp = login("admin").get("/attendance/qr/course/course-1")
    assert resp.status_code == 410
    assert resp.json()["error"]["message"] == "use_course_run_registration_qr"
