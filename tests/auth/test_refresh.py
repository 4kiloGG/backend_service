"""Route tests for POST /auth/refresh driving the real AuthService.refresh."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from supabase import AuthApiError, AuthError, AuthRetryableError, AuthUnknownError

import routers.auth.router as auth_router_module
from main import app
from tests.fakes.supabase import FakeSupabase

client = TestClient(app)
USER_ID = "user-refresh-1"


def _stub_refresh_session(monkeypatch, *, response=None, error: Exception | None = None):
    def refresh_session(token: str):
        if error is not None:
            raise error
        return response

    auth_client = SimpleNamespace(auth=SimpleNamespace(refresh_session=refresh_session))
    monkeypatch.setattr(auth_router_module.service, "auth_client", auth_client)


def _session_response(metadata_role: str = "admin"):
    return {
        "session": {"access_token": "A2", "refresh_token": "R2"},
        "user": {"id": USER_ID, "user_metadata": {"role": metadata_role}},
        "error": None,
    }


def _student_row(**overrides):
    row = {
        "user_id": USER_ID,
        "phone": "+251911111111",
        "academic_year": "3",
        "department": "Software Engineering",
        "gender": "female",
        "language": "amharic",
        "profile_image_path": "u/1.jpg",
        "account_verified": "active",
        "role": "course_manager",
    }
    row.update(overrides)
    return row


def test_refresh_active_uses_db_role(monkeypatch):
    _stub_refresh_session(monkeypatch, response=_session_response(metadata_role="admin"))
    monkeypatch.setattr(auth_router_module.service, "supabase", FakeSupabase({"students": [_student_row()]}))

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"] == "A2"
    assert body["refresh_token"] == "R2"
    assert body["user_id"] == USER_ID
    assert body["role"] == "course_manager"
    assert body["profile_complete"] is True
    assert body["account_status"] == "active"


def test_refresh_auth_error_returns_401(monkeypatch):
    _stub_refresh_session(monkeypatch, error=AuthError("Refresh token is not valid", "refresh_token_not_found"))
    monkeypatch.setattr(auth_router_module.service, "supabase", FakeSupabase({"students": []}))

    r = client.post("/auth/refresh", json={"refresh_token": "BAD"})

    assert r.status_code == 401
    assert r.json()["error"]["code"] == "401"
    assert "Invalid or expired refresh token" in r.json()["error"]["message"]


@pytest.mark.parametrize(
    "error",
    [
        AuthRetryableError("connection refused", 0),
        AuthRetryableError("bad gateway", 502),
        AuthApiError("Request rate limit reached", 429, "over_request_rate_limit"),
        AuthApiError("Database error", 500, "unexpected_failure"),
        AuthUnknownError("not json", ValueError()),
    ],
)
def test_refresh_when_supabase_does_not_answer_is_503_not_401(monkeypatch, error):
    # The app signs the user out on 401, so an outage must not look like a refused token.
    _stub_refresh_session(monkeypatch, error=error)

    assert client.post("/auth/refresh", json={"refresh_token": "R1"}).status_code == 503


def test_refresh_token_refused_by_supabase_is_401(monkeypatch):
    _stub_refresh_session(monkeypatch, error=AuthApiError("Invalid Refresh Token", 400, "refresh_token_not_found"))

    assert client.post("/auth/refresh", json={"refresh_token": "BAD"}).status_code == 401


def test_refresh_response_error_returns_401(monkeypatch):
    _stub_refresh_session(monkeypatch, response={"error": {"message": "invalid refresh"}})
    monkeypatch.setattr(auth_router_module.service, "supabase", FakeSupabase({"students": []}))

    r = client.post("/auth/refresh", json={"refresh_token": "BAD"})

    assert r.status_code == 401
    assert "invalid refresh" in r.json()["error"]["message"]


def test_refresh_missing_token_returns_401(monkeypatch):
    r = client.post("/auth/refresh", json={"refresh_token": ""})

    assert r.status_code == 401
    assert "Missing refresh token" in r.json()["error"]["message"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("pending", "Account is pending approval. Please wait for admin approval."),
        ("rejected", "Account registration was rejected. Contact support."),
        ("disabled", "Account is disabled. Contact support."),
        (None, "Account is not active."),
        ("unknown", "Account is not active."),
    ],
)
def test_refresh_non_active_accounts_return_403(monkeypatch, status, expected):
    _stub_refresh_session(monkeypatch, response=_session_response())
    monkeypatch.setattr(
        auth_router_module.service,
        "supabase",
        FakeSupabase({"students": [_student_row(account_verified=status)]}),
    )

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 403
    assert r.json()["error"]["code"] == "403"
    assert r.json()["error"]["message"] == expected


def test_refresh_missing_profile_returns_403_profile_required(monkeypatch):
    _stub_refresh_session(monkeypatch, response=_session_response())
    monkeypatch.setattr(auth_router_module.service, "supabase", FakeSupabase({"students": []}))

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 403
    assert r.json()["error"]["message"] == "profile_required"


def test_refresh_maybe_single_returning_none_returns_403_profile_required(monkeypatch):
    """Real postgrest-py returns None (not an APIResponse) when maybe_single matches no row."""

    class NoneMaybeSingle:
        def table(self, _name):
            return self

        def select(self, _cols):
            return self

        def eq(self, _col, _val):
            return self

        def maybe_single(self):
            return self

        def execute(self):
            return None

    _stub_refresh_session(monkeypatch, response=_session_response())
    monkeypatch.setattr(auth_router_module.service, "supabase", NoneMaybeSingle())

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 403
    assert r.json()["error"]["message"] == "profile_required"


def test_refresh_db_failure_returns_503(monkeypatch):
    class FailingDB:
        def table(self, _name):
            raise RuntimeError("db down")

    _stub_refresh_session(monkeypatch, response=_session_response())
    monkeypatch.setattr(auth_router_module.service, "supabase", FailingDB())

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 503
    assert r.json()["error"]["code"] == "503"
    assert r.json()["error"]["message"] == "Unable to verify account status."


def test_refresh_graduated_account_allowed_read_only(monkeypatch):
    _stub_refresh_session(monkeypatch, response=_session_response(metadata_role="student"))
    monkeypatch.setattr(
        auth_router_module.service,
        "supabase",
        FakeSupabase({"students": [_student_row(account_verified="graduated", role="student", batch_year=2014)]}),
    )

    r = client.post("/auth/refresh", json={"refresh_token": "R1"})

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["account_status"] == "graduated"
    assert body["role"] == "student"
    assert body["profile_complete"] is True
