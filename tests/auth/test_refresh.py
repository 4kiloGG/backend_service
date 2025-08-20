from fastapi.testclient import TestClient
from main import app
import routers.auth.router as auth_router_module  # type: ignore
original_service = auth_router_module.service

class DummyAuthService:
    def login(self, credentials):  # pragma: no cover
        return {
            "access_token": "A1",
            "refresh_token": "R1",
            "user_id": "u1",
            "role": "student",
            "profile_complete": True,
        }
    def refresh(self, refresh_token: str):  # pragma: no cover
        if refresh_token != "R1":
            raise ValueError("invalid refresh")
        return {
            "access_token": "A2",
            "refresh_token": "R2",
            "user_id": "u1",
            "role": "student",
            "profile_complete": True,
        }

client = TestClient(app)

def test_refresh_success():
    auth_router_module.service = DummyAuthService()
    try:
        r = client.post('/auth/refresh', json={"refresh_token": "R1"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j['access_token'] == 'A2'
        assert j['refresh_token'] == 'R2'
        assert j['profile_complete'] is True
    finally:
        auth_router_module.service = original_service

def test_refresh_failure():
    auth_router_module.service = DummyAuthService()
    try:
        r = client.post('/auth/refresh', json={"refresh_token": "BAD"})
        assert r.status_code == 401
        assert 'invalid refresh' in r.text
    finally:
        auth_router_module.service = original_service
