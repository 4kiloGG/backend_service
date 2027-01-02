"""Admin actions on an id that doesn't exist answer 404 instead of reporting success."""

from __future__ import annotations

import pytest

import routers.admin.router as admin_router
import services.admin.admin_approve as admin_approve_module

STUDENTS = [{"id": "s-1", "user_id": "u-pending", "role": "student", "account_verified": "pending", "email": "p@example.com", "first_name": "P"},
            {"id": "s-2", "user_id": "u-admin-2", "role": "admin", "account_verified": "active", "email": "a@example.com", "first_name": "A"},
            {"id": "s-3", "user_id": "u-off", "role": "student", "account_verified": "disabled", "email": "d@example.com", "first_name": "D"},
            {"id": "s-4", "user_id": "u-grad", "role": "student", "account_verified": "graduated", "email": "g@example.com", "first_name": "G"},
            {"id": "s-5", "user_id": "u-refused", "role": "student", "account_verified": "rejected", "email": "r@example.com", "first_name": "R"}]


@pytest.fixture
def admin(fake_db, monkeypatch, login):
    db = fake_db("services.families.core", tables={"students": [dict(s) for s in STUDENTS], "families": [], "family_shuffle_runs": [{"id": "run-1"}]})
    monkeypatch.setattr(admin_router.service, "supabase", db)
    told = []
    monkeypatch.setattr(admin_approve_module, "email_service",
                        type("E", (), {"send_approval_email": lambda *a: told.append("email"), "send_rejection_email": lambda *a: told.append("email")})())
    monkeypatch.setattr(admin_router.service, "notification_service",
                        type("N", (), {"create_notification_sync": lambda *a, **k: told.append("notification")})())

    def no_push(**_kwargs):
        told.append("push")
        return {"message": "ok"}

    monkeypatch.setattr(admin_approve_module.expo_push_service, "send_push_notification", no_push)
    client = login("admin")
    client.told, client.db = told, db
    return client


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_unknown_user_is_404_and_nobody_is_told(admin, action):
    resp = admin.post(f"/admin/users/u-nobody/{action}")
    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "user_not_found"
    assert admin.told == []


def test_known_user_is_still_approved(admin):
    assert admin.post("/admin/users/u-pending/approve").status_code == 200


@pytest.mark.parametrize("user, action", [
    ("u-admin-2", "reject"), ("u-off", "reject"), ("u-grad", "reject"), ("u-off", "approve"), ("u-grad", "approve"),
])
def test_approval_is_only_for_accounts_waiting_for_it(admin, user, action):
    """Disabling and enabling are logged and protect the last admin, so approval must not be a way around them."""
    before = [dict(s) for s in admin.db.tables["students"]]
    resp = admin.post(f"/admin/users/{user}/{action}")
    assert (resp.status_code, resp.json()["error"]["message"]) == (409, "account_already_decided")
    assert admin.db.tables["students"] == before and admin.told == []


def test_a_refused_person_can_still_be_approved(admin):
    assert admin.post("/admin/users/u-refused/approve").status_code == 200


def test_unknown_shuffle_run_is_404(admin):
    resp = admin.post("/families/shuffle_runs/run-nope/deactivate")
    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "shuffle_run_not_found"


def test_known_shuffle_run_is_deactivated(admin):
    assert admin.post("/families/shuffle_runs/run-1/deactivate").status_code == 200
