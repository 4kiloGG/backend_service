from fastapi.testclient import TestClient
from main import app
import routers.admin.router as admin_router_module
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

original_service = admin_router_module.service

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

client = TestClient(app)

def test_get_pending_users():
    admin_router_module.service = DummyAdminService()
    try:
        # Mock admin auth
        resp = client.get("/admin/users/pending", headers={"Authorization": "Bearer admin-token"})
        # Note: In real test, you'd mock the authz dependency
        # For now, assume it passes
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert len(data) == 1
        assert data[0]["email"] == "john@example.com"
    finally:
        admin_router_module.service = original_service

def test_approve_user():
    admin_router_module.service = DummyAdminService()
    try:
        resp = client.post("/admin/users/user-123/approve", headers={"Authorization": "Bearer admin-token"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "approved successfully" in data["message"]
    finally:
        admin_router_module.service = original_service

def test_reject_user():
    admin_router_module.service = DummyAdminService()
    try:
        resp = client.post("/admin/users/user-123/reject", json={"reason": "Invalid info"}, headers={"Authorization": "Bearer admin-token"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert "rejected successfully" in data["message"]
    finally:
        admin_router_module.service = original_service