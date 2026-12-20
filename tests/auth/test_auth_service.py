

import pytest

from services.auth.auth_service import AuthService


class FakeAuth:
    def refresh_session(self, refresh_token):
        assert refresh_token == "OLD_REFRESH_TOKEN"

        return {
            "session": {
                "access_token": "NEW_ACCESS_TOKEN",
                "refresh_token": "NEW_REFRESH_TOKEN",
            },
            "user": {
                "id": "user-123",
                "user_metadata": {"role": "student"},
            },
            "error": None,
        }


class FakeAuthClient:
    def __init__(self):
        self.auth = FakeAuth()


class FakeQuery:
    def select(self, fields):
        return self

    def eq(self, column, value):
        return self

    def maybe_single(self):
        return self

    def execute(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
                "account_verified": "active",
                "role": "student",
            }
        }


class FakeSupabase:
    def table(self, table_name):
        assert table_name == "students"
        return FakeQuery()


def mock_supabase_clients(monkeypatch):
    fake_supabase = FakeSupabase()
    fake_auth_client = FakeAuthClient()

    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    monkeypatch.setattr(
        "services.auth.auth_service.get_auth_client",
        lambda: fake_auth_client,
    )


def test_refresh_active_account(monkeypatch):
    mock_supabase_clients(monkeypatch)

    service = AuthService()
    result = service.refresh("OLD_REFRESH_TOKEN")

    assert result["access_token"] == "NEW_ACCESS_TOKEN"
    assert result["refresh_token"] == "NEW_REFRESH_TOKEN"
    assert result["user_id"] == "user-123"
    assert result["role"] == "student"
    assert result["profile_complete"] is True
    assert result["account_status"] == "active"


def test_refresh_disabled_account(monkeypatch):
    def execute_disabled(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
                "account_verified": "disabled",
            }
        }

    monkeypatch.setattr(FakeQuery, "execute", execute_disabled)
    mock_supabase_clients(monkeypatch)

    service = AuthService()

    with pytest.raises(PermissionError, match="Account is disabled"):
        service.refresh("OLD_REFRESH_TOKEN")


@pytest.mark.parametrize(
    ("status", "expected_message"),
    [
        ("pending", "Account is pending approval"),
        ("rejected", "Account registration was rejected"),
    ],
)
def test_refresh_inactive_account(monkeypatch, status, expected_message):
    def execute_inactive(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
                "account_verified": status,
            }
        }

    monkeypatch.setattr(FakeQuery, "execute", execute_inactive)
    mock_supabase_clients(monkeypatch)

    service = AuthService()

    with pytest.raises(PermissionError, match=expected_message):
        service.refresh("OLD_REFRESH_TOKEN")


def test_refresh_profile_lookup_failure(monkeypatch):
    def execute_failure(self):
        raise Exception("Database unavailable")

    monkeypatch.setattr(FakeQuery, "execute", execute_failure)
    mock_supabase_clients(monkeypatch)

    service = AuthService()

    with pytest.raises(
        RuntimeError,
        match="Unable to verify account status",
    ):
        service.refresh("OLD_REFRESH_TOKEN")


def test_refresh_missing_profile(monkeypatch):
    def execute_missing(self):
        return {"data": None}

    monkeypatch.setattr(FakeQuery, "execute", execute_missing)
    mock_supabase_clients(monkeypatch)

    service = AuthService()

    with pytest.raises(PermissionError, match="profile_required"):
        service.refresh("OLD_REFRESH_TOKEN")


def test_refresh_missing_account_status(monkeypatch):
    def execute_missing_status(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
            }
        }

    monkeypatch.setattr(
        FakeQuery,
        "execute",
        execute_missing_status,
    )
    mock_supabase_clients(monkeypatch)

    service = AuthService()

    with pytest.raises(
        RuntimeError,
        match="Account status is missing",
    ):
        service.refresh("OLD_REFRESH_TOKEN")
