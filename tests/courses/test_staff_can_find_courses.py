"""Course managers and QR moderators can find courses, and moderators can find offerings to show their QR."""

from __future__ import annotations

import pytest

COURSES = [{"id": "c-1", "code": "BIB101", "title": "Bible basics", "description": None, "status": "active",
            "cover_image_url": None, "created_at": "2026-09-11T00:00:00+00:00"}]
OFFERINGS = [{"id": "o-1", "course_id": "c-1", "run_id": "r-1", "label": "Sunday", "cohort": "A", "meeting_day": "sunday",
              "meeting_time": "09:00:00", "timezone": "Africa/Addis_Ababa", "attendance_window_minutes": 60,
              "release_offset_minutes": 0, "created_at": "2026-09-11T00:00:00+00:00", "updated_at": "2026-09-11T00:00:00+00:00"}]


@pytest.fixture(autouse=True)
def db(fake_db):
    return fake_db("services.courses", "services.course_curriculum.reader",
                   tables={"courses": [dict(c) for c in COURSES], "course_offerings": [dict(o) for o in OFFERINGS]})


@pytest.mark.parametrize("role", ["admin", "course_manager", "qr-moderator"])
def test_staff_list_and_open_courses(login, role):
    client = login(role)
    listed = client.get("/courses")
    assert listed.status_code == 200
    assert [c["id"] for c in listed.json()["items"]] == ["c-1"]
    opened = client.get("/courses/c-1")
    assert opened.status_code == 200
    assert opened.json()["course"]["title"] == "Bible basics"


def test_students_cannot_list_or_open_courses(login):
    client = login("student")
    assert client.get("/courses").status_code == 403
    assert client.get("/courses/c-1").status_code == 403


@pytest.mark.parametrize("role", ["qr-moderator", "course_manager", "admin"])
def test_staff_list_and_open_offerings(login, role):
    client = login(role)
    listed = client.get("/courses/c-1/offerings")
    assert listed.status_code == 200
    assert [o["id"] for o in listed.json()] == ["o-1"]
    assert client.get("/courses/offerings/o-1").json()["id"] == "o-1"
