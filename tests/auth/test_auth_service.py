
from services.auth.auth_service import AuthService
import pytest

class FakeAuth:
    def refresh_session(self, refresh_token):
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


class FakeQuery:
    def select(self, fields):
        return self

    def eq(self, column, value):
        return self

    def single(self):
        return self

    def execute(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
                "account_verified": "active",
            }
        }


class FakeSupabase:
    def __init__(self):
        self.auth = FakeAuth()

    def table(self, table_name):
        return FakeQuery()


def test_refresh_active_account(monkeypatch):
    fake_supabase = FakeSupabase()

    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()
    result = service.refresh("OLD_REFRESH_TOKEN")

    assert result["access_token"] == "NEW_ACCESS_TOKEN"
    assert result["refresh_token"] == "NEW_REFRESH_TOKEN"
    assert result["user_id"] == "user-123"
    assert result["role"] == "student"
    assert result["profile_complete"] is True
    assert result["account_status"] == "active"


def test_refresh_disabled_account(monkeypatch):
    fake_supabase = FakeSupabase()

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
    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()

    with pytest.raises(PermissionError):
        service.refresh("OLD_REFRESH_TOKEN")

@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_refresh_inactive_account(monkeypatch, status):
    fake_supabase = FakeSupabase()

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
    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()

    with pytest.raises(PermissionError):
        service.refresh("OLD_REFRESH_TOKEN")
def test_refresh_profile_lookup_failure(monkeypatch):
    fake_supabase = FakeSupabase()

    def execute_failure(self):
        raise Exception("Database unavailable")

    monkeypatch.setattr(FakeQuery, "execute", execute_failure)
    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()

    with pytest.raises(RuntimeError):
        service.refresh("OLD_REFRESH_TOKEN")
def test_refresh_missing_profile(monkeypatch):
    fake_supabase = FakeSupabase()

    def execute_missing(self):
        return {"data": None}

    monkeypatch.setattr(FakeQuery, "execute", execute_missing)
    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()

    with pytest.raises(RuntimeError):
        service.refresh("OLD_REFRESH_TOKEN")


def test_refresh_missing_account_status(monkeypatch):
    fake_supabase = FakeSupabase()

    def execute_missing_status(self):
        return {
            "data": {
                "phone": "+251911111111",
                "academic_year": "3",
                "department": "Software Engineering",
            }
        }

    monkeypatch.setattr(FakeQuery, "execute", execute_missing_status)
    monkeypatch.setattr(
        "services.auth.auth_service.get_supabase_client",
        lambda: fake_supabase,
    )

    service = AuthService()

    with pytest.raises(RuntimeError):
        service.refresh("OLD_REFRESH_TOKEN")