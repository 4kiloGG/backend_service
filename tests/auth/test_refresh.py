
import pytest
from fastapi.testclient import TestClient

from main import app
import routers.auth.router as auth_router_module


client = TestClient(app)


def test_refresh_success(monkeypatch):
    def fake_refresh(refresh_token):
        assert refresh_token == "R1"

        return {
            "access_token": "A2",
            "refresh_token": "R2",
            "user_id": "u1",
            "role": "student",
            "profile_complete": True,
        }

    monkeypatch.setattr(
        auth_router_module.service,
        "refresh",
        fake_refresh,
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "R1"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"] == "A2"
    assert data["refresh_token"] == "R2"
    assert data["profile_complete"] is True


def test_refresh_invalid_token_returns_401(monkeypatch):
    def fake_refresh(_refresh_token):
        raise ValueError("invalid refresh")

    monkeypatch.setattr(
        auth_router_module.service,
        "refresh",
        fake_refresh,
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "BAD"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "invalid refresh"
    assert response.json()["error"]["code"] == "401"


@pytest.mark.parametrize(
    "error_message",
    [
        "Account is pending approval.",
        "Account registration was rejected.",
        "Account is disabled.",
        "profile_required",
    ],
)
def test_refresh_inactive_accounts_return_403(
    monkeypatch,
    error_message,
):
    def fake_refresh(_refresh_token):
        raise PermissionError(error_message)

    monkeypatch.setattr(
        auth_router_module.service,
        "refresh",
        fake_refresh,
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "R1"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["message"] == error_message
    assert response.json()["error"]["code"] == "403"


def test_refresh_status_lookup_failure_returns_503(monkeypatch):
    def fake_refresh(_refresh_token):
        raise RuntimeError("Unable to verify account status.")

    monkeypatch.setattr(
        auth_router_module.service,
        "refresh",
        fake_refresh,
    )

    response = client.post(
        "/auth/refresh",
        json={"refresh_token": "R1"},
    )

    assert response.status_code == 503
    assert response.json()["error"]["message"] == (
        "Unable to verify account status."
    )
    assert response.json()["error"]["code"] == "503"
