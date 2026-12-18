from fastapi.testclient import TestClient
from main import app
import routers.registration.router as reg_router_module
import uuid

original_service = reg_router_module.service

class DummyRegistrationService:
    def register_student(self, student_data):
        return {
            "id": str(uuid.uuid4()),
            "status": "pending",
            "message": "Registration successful, pending admin approval."
        }

client = TestClient(app)

def test_registration_success():
    reg_router_module.service = DummyRegistrationService()
    try:
        resp = client.post("/registration/student", json={
            "first_name": "John",
            "last_name": "Doe",
            "email": "john@example.com",
            "password": "securepass",
            "phone": "+1234567890",
            "department": "CS",
            "academic_year": "2"
        })
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "pending"
        assert "pending admin approval" in data["message"]
    finally:
        reg_router_module.service = original_service
