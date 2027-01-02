"""Every member is a student: being given a staff role must not take away their own pages."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from security.authz import VALID_ROLES

STUDENT_ROUTES = [
    ("GET", "/courses/my"),
    ("GET", "/course-runs/open"),
    ("POST", "/course-runs/registrations"),
    ("POST", "/attendance/qr"),
    ("GET", "/courses/weeks/w-1/quiz/learner"),
    ("POST", "/courses/quizzes/q-1/attempts"),
    ("GET", "/families/me"),
    ("GET", "/families/leave_requests"),
    ("POST", "/families/leave_requests"),
    ("POST", "/families/leave_requests/r-1/cancel"),
    ("POST", "/families/leave_requests/r-1/leader_decide"),
]


@pytest.mark.parametrize("role", sorted(VALID_ROLES))
@pytest.mark.parametrize("method, path", STUDENT_ROUTES)
def test_a_student_route_is_open_to_every_role(fake_db, login, method, path, role):
    fake_db("services.courses", "services.course_runs", "services.attendance", "services.utils", "services.families.core",
            "services.families.leave", "services.course_curriculum.quizzes", tables={})
    client = TestClient(login(role).app, raise_server_exceptions=False)

    resp = client.request(method, path, json={} if method == "POST" else None)

    # The empty database refuses most of these for other reasons; only the role must not be one of them.
    assert "insufficient_role" not in resp.text


def test_a_moderator_sees_their_own_courses_and_family(fake_db, login):
    fake_db("services.courses", "services.utils", "services.families.core", tables={
        "students": [{"id": "s-1", "user_id": "u-mod", "first_name": "Sara", "last_name": "Ali"}],
        "courses": [], "course_enrollments": [],
        "families": [{"id": "f-1", "code": "F1", "name": None, "active": True}],
        "family_members": [{"id": "m-1", "family_id": "f-1", "student_id": "s-1", "role": "mother", "left_at": None}],
    })
    moderator = login("qr-moderator", user_id="u-mod")
    assert moderator.get("/families/me").json()["my_role"] == "mother"
