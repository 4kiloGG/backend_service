import pytest
from fastapi import HTTPException

import security.authz as az
from services.auth.auth_service import AuthService


class _FakeSB:
    def __init__(self, mode):
        self.mode = mode

    def table(self, name):
        return self

    def select(self, cols):
        return self

    def eq(self, k, v):
        return self

    def single(self):
        return self

    def execute(self):
        if self.mode == "raise":
            raise RuntimeError("no row PGRST116")
        return type("R", (), {"data": None})()


@pytest.mark.parametrize("mode", ["raise", "none"])
def test_role_lookup_without_profile_is_403(monkeypatch, mode):
    monkeypatch.setattr(az, "get_supabase_client", lambda: _FakeSB(mode))
    az._CACHE.clear()
    with pytest.raises(HTTPException) as exc:
        az._get_role_for_user("user-1")
    assert exc.value.status_code == 403
    assert exc.value.detail == "profile_required"


def test_login_prefers_students_role_over_metadata(monkeypatch):
    class Session:
        access_token = "tok"
        refresh_token = "ref"

    class User:
        id = "user-1"
        user_metadata = {}

    class Resp:
        session = Session()
        user = User()

    class FakeAuth:
        def sign_in_with_password(self, creds):
            return Resp()

    class ProfileTable:
        def select(self, cols):
            return self

        def eq(self, k, v):
            return self

        def single(self):
            return self

        def execute(self):
            return type("R", (), {"data": {
                "phone": "1", "academic_year": "Y1", "department": "cs",
                "account_verified": "active", "role": "admin",
            }})()

    class FakeSB2:
        auth = FakeAuth()
        def table(self, name):
            return ProfileTable()

    svc = AuthService.__new__(AuthService)
    svc.supabase = FakeSB2()
    svc.auth_client = svc.supabase
    result = svc.login(type("C", (), {"email": "a@example.com", "password": "pw"})())
    assert result["role"] == "admin"
