from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from security import authz


@pytest.fixture(autouse=True)
def authz_enabled(monkeypatch):
    """Keep these checks independent of ENABLE_AUTHZ and of test ordering."""
    monkeypatch.setattr(authz, "get_settings", lambda: SimpleNamespace(enable_authz=True))


def test_admin_is_highest_role():
    assert authz.ROLE_ORDER == ["student", "course_manager", "qr-moderator", "admin"]
    assert authz.VALID_ROLES == {"student", "course_manager", "admin", "qr-moderator"}
    assert "superadmin" not in authz.VALID_ROLES


def test_admin_route_allows_admin():
    dep = authz.require_role("admin")
    request = SimpleNamespace(url=SimpleNamespace(path="/admin/test"))
    user = authz.UserContext(user_id="u1", role="admin")

    assert dep(request, user) is user


def test_admin_route_denies_student():
    dep = authz.require_role("admin")
    request = SimpleNamespace(url=SimpleNamespace(path="/admin/test"))
    user = authz.UserContext(user_id="u1", role="student")

    with pytest.raises(HTTPException) as exc:
        dep(request, user)
    assert exc.value.status_code == 403
