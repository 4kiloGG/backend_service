from fastapi.testclient import TestClient
from main import app
import routers.auth.router as auth_router_module  # type: ignore

original_service = auth_router_module.service

class DummyAuthService:
    def login(self, credentials):  # credentials: AuthLoginRequest
        return {
            "access_token": "ACCESS123",
            "refresh_token": "REFRESH123",
            "user_id": "user-1",
            "role": "student",
            "profile_complete": False,
            "account_status": "active",
        }
    # Provide refresh to prevent AttributeError if reused across tests
    def refresh(self, refresh_token: str):  # pragma: no cover - not used here
        return {
            "access_token": "NEWTOKEN",
            "refresh_token": refresh_token,
            "user_id": "user-1",
            "role": "student",
            "profile_complete": False,
            "account_status": "active",
        }

client = TestClient(app)

def test_login_success():
    auth_router_module.service = DummyAuthService()
    try:
        resp = client.post("/auth/login", json={"email": "a@example.com", "password": "pw"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["access_token"] == "ACCESS123"
        assert data["refresh_token"] == "REFRESH123"
        assert data["user_id"] == "user-1"
        assert data["role"] == "student"
        assert data["profile_complete"] is False
    finally:
        auth_router_module.service = original_service

def test_login_failure():
    class FailingAuthService(DummyAuthService):
        def login(self, credentials):  # type: ignore
            raise ValueError("bad creds")
    auth_router_module.service = FailingAuthService()
    try:
        resp = client.post("/auth/login", json={"email": "no@example.com", "password": "bad"})
        assert resp.status_code == 401
        assert "bad creds" in resp.text
    finally:
        auth_router_module.service = original_service

def test_login_pending_account():
    class PendingAuthService(DummyAuthService):
        def login(self, credentials):  # type: ignore
            raise ValueError("Account is pending approval.")
    auth_router_module.service = PendingAuthService()
    try:
        resp = client.post("/auth/login", json={"email": "pending@example.com", "password": "pw"})
        assert resp.status_code == 401
        assert "pending approval" in resp.text
    finally:
        auth_router_module.service = original_service

def test_login_maps_supabase_auth_errors():
    from supabase import AuthApiError, AuthRetryableError
    from services.auth.auth_service import AuthService

    class FakeAuth:
        def __init__(self, exc):
            self.exc = exc
        def sign_in_with_password(self, creds):
            raise self.exc

    class FakeSB:
        def __init__(self, exc):
            self.auth = FakeAuth(exc)
            self.auth_client = self

    cases = [
        (AuthApiError("Invalid login credentials", 400, "invalid_credentials"), 401),
        (AuthApiError("Email not confirmed", 400, "email_not_confirmed"), 403),
        # An outage must not tell the user that the password is wrong.
        (AuthRetryableError("connection refused", 0), 503),
        (AuthApiError("Request rate limit reached", 429, "over_request_rate_limit"), 503),
    ]
    try:
        for exc, expected in cases:
            svc = AuthService.__new__(AuthService)
            svc.supabase = FakeSB(exc)
            svc.auth_client = svc.supabase
            auth_router_module.service = svc
            resp = client.post("/auth/login", json={"email": "a@example.com", "password": "pw"})
            assert resp.status_code == expected, resp.text
            if expected == 503:
                assert "not available right now" in resp.json()["error"]["message"]
    finally:
        auth_router_module.service = original_service
