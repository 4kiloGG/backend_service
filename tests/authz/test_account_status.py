"""Only active accounts use the API (GLOSSARY.md: Account Status).

Seam 2: the real current-user dependency runs; only token decoding is stubbed,
so a request's bearer token "tok-<user id>" signs in as that user.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import routers.admin.router as admin_router
import routers.profile.router as profile_router
import security.authz as authz
import services.admin.admin_approve as admin_approve_module
from main import app

STUDENTS = [
    {"id": "s-active", "user_id": "u-active", "role": "student", "account_verified": "active", "batch_year": 2017},
    {"id": "s-pending", "user_id": "u-pending", "role": "student", "account_verified": "pending", "batch_year": 2019},
    {"id": "s-rejected", "user_id": "u-rejected", "role": "student", "account_verified": "rejected"},
    {"id": "s-disabled", "user_id": "u-disabled", "role": "student", "account_verified": "disabled"},
    {"id": "s-admin", "user_id": "u-admin", "role": "admin", "account_verified": "active"},
]


@pytest.fixture
def db(fake_db, monkeypatch):
    db = fake_db("security.authz", "services.course_runs", tables={"students": STUDENTS, "course_runs": []})
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def call(user_id: str, path: str = "/course-runs/open", method: str = "get"):
    return getattr(TestClient(app), method)(path, headers={"Authorization": f"Bearer tok-{user_id}"})


def test_active_account_uses_the_api(db):
    assert call("u-active").status_code == 200


@pytest.mark.parametrize("user_id", ["u-pending", "u-rejected", "u-disabled"])
def test_inactive_accounts_are_refused(db, user_id):
    resp = call(user_id)
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "account_not_active"


def test_account_without_a_status_is_refused(db):
    db.tables["students"].append({"id": "s-x", "user_id": "u-nostatus", "role": "student"})
    assert call("u-nostatus").json()["error"]["message"] == "account_not_active"


def test_missing_profile_is_profile_required(db):
    resp = call("u-nobody")
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "profile_required"


def test_inactive_account_can_still_read_its_own_profile(db, monkeypatch):
    # The profile routes decode the token themselves, outside the shared check.
    monkeypatch.setattr(profile_router, "extract_user_id", lambda token: token.removeprefix("tok-"))
    monkeypatch.setattr(profile_router.service, "get_profile", lambda uid: (None, False))
    # 404 from the profile service itself, not 403 from the status check
    assert call("u-pending", "/profile/me").status_code == 404


@pytest.mark.parametrize(
    "path, allowed",
    [
        ("/profile/me", True),
        ("/profile/me/photo", True),
        ("/auth/refresh", True),
        ("/profile/meanwhile", False),
        ("/authors", False),
        ("/course-runs/open", False),
    ],
)
def test_inactive_allow_list_is_exact(path, allowed):
    assert authz._allowed_while_inactive(path) is allowed


@pytest.fixture
def admin_service(db, monkeypatch):
    """The admin approve/reject service on the fake database, with notifications stubbed."""
    service = admin_router.service
    monkeypatch.setattr(service, "supabase", db)
    monkeypatch.setattr(service, "notification_service", type("N", (), {"create_notification_sync": lambda *a, **k: None})())
    monkeypatch.setattr(admin_approve_module, "email_service", type("E", (), {"send_approval_email": lambda *a: None, "send_rejection_email": lambda *a: None})())

    async def no_push(**_kwargs):
        return {"message": "skipped"}

    monkeypatch.setattr(admin_approve_module.expo_push_service, "send_push_notification", no_push)
    return service


def test_approval_takes_effect_on_the_next_request(admin_service):
    assert call("u-pending").status_code == 403  # status now cached as pending
    assert call("u-admin", "/admin/users/u-pending/approve", "post").status_code == 200
    assert call("u-pending").status_code == 200


def test_rejection_takes_effect_on_the_next_request(admin_service):
    assert call("u-active").status_code == 200  # status now cached as active
    assert call("u-admin", "/admin/users/u-active/reject", "post").status_code == 200
    assert call("u-active").json()["error"]["message"] == "account_not_active"
