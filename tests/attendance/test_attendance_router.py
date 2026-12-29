import pytest
from fastapi.testclient import TestClient

from main import app
from security.authz import UserContext, get_current_user
import routers.attendance.attendance_router as attendance_router
from schemas.attendance import AttendanceQueryResponse, QRCodeResponse


client = TestClient(app)


@pytest.fixture(autouse=True)
def override_auth_dependencies():
    def fake_get_current_user() -> UserContext:
        return UserContext(user_id="admin-1", role="admin")

    app.dependency_overrides[get_current_user] = fake_get_current_user
    yield
    app.dependency_overrides.pop(get_current_user, None)


def test_list_attendance_forwards_offering_id(monkeypatch):
    captured_params = {}

    def fake_list_attendance(*, run_id=None, course_id=None, course_offering_id=None, event_id=None, student_id=None, week_id=None, cursor=None, limit=50):
        captured_params.update(
            {
                "course_id": course_id,
                "course_offering_id": course_offering_id,
                "event_id": event_id,
                "student_id": student_id,
                "week_id": week_id,
                "cursor": cursor,
                "limit": limit,
            }
        )
        return AttendanceQueryResponse(records=[], next_cursor=None, has_more=False)

    monkeypatch.setattr(attendance_router, "list_attendance", fake_list_attendance)

    resp = client.get(
        "/attendance",
        params={"course_offering_id": "off-123", "limit": 10},
        headers={"Authorization": "Bearer ignored"},
    )

    assert resp.status_code == 200
    assert captured_params["course_offering_id"] == "off-123"
    assert captured_params["course_id"] is None
    assert captured_params["limit"] == 10


def test_generate_offering_qr_route(monkeypatch):
    expected = QRCodeResponse(
        qr_code="data",
        payload="att1.offering.off-123.0.sig",
        target_type="offering",
        target_id="off-123",
        expires_at="2026-12-20T09:00:20+00:00",
    )

    monkeypatch.setattr(attendance_router, "generate_qr_code_for_offering", lambda offering_id: expected)

    resp = client.get(
        "/attendance/qr/offering/off-123",
        headers={"Authorization": "Bearer ignored"},
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["target_type"] == "offering"
    assert data["payload"] == "att1.offering.off-123.0.sig"
    assert data["target_id"] == "off-123"
