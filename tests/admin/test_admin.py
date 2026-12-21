"""Admin user approval routes, with the admin service stood in by a dummy.

Seam 1: HTTP routes and a signed-in admin.
"""
import pytest

import routers.admin.router as admin_router_module

class DummyAdminService:
    def get_pending_users(self):
        return [
            {
                "id": 1,
                "user_id": "user-123",
                "first_name": "John",
                "last_name": "Doe",
                "email": "john@example.com",
                "phone": "+1234567890",
                "department": "CS",
                "academic_year": "2",
                "created_at": "2025-09-29T00:00:00Z"
            }
        ]

    def approve_user(self, user_id, admin_id):
        return {"message": "User approved successfully"}

    def reject_user(self, user_id, admin_id, reason=None):
        return {"message": "User rejected successfully"}


@pytest.fixture
def client(login, monkeypatch):
    monkeypatch.setattr(admin_router_module, "service", DummyAdminService())
    return login("admin")

def test_get_pending_users(client):
    resp = client.get("/admin/users/pending")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert len(data) == 1
    assert data[0]["email"] == "john@example.com"


def test_approve_user(client):
    resp = client.post("/admin/users/user-123/approve")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "approved successfully" in data["message"]


def test_reject_user(client):
    resp = client.post("/admin/users/user-123/reject", json={"reason": "Invalid info"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert "rejected successfully" in data["message"]
