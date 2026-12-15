from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from security import authz


def test_is_admin_role_covers_admin_and_superadmin():
    assert authz.is_admin_role("admin")
    assert authz.is_admin_role("superadmin")
    assert not authz.is_admin_role("student")
    assert not authz.is_admin_role("course_manager")


def test_admin_route_allows_superadmin():
    dep = authz.require_role("admin")
    request = SimpleNamespace(url=SimpleNamespace(path="/admin/test"))
    user = authz.UserContext(user_id="u1", role="superadmin")

    assert dep(request, user) is user


def test_admin_route_denies_student():
    dep = authz.require_role("admin")
    request = SimpleNamespace(url=SimpleNamespace(path="/admin/test"))
    user = authz.UserContext(user_id="u1", role="student")

    with pytest.raises(HTTPException) as exc:
        dep(request, user)
    assert exc.value.status_code == 403
