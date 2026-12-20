"""Admin actions on an id that doesn't exist answer 404 instead of reporting success."""

from __future__ import annotations

import pytest

import routers.admin.router as admin_router
import services.admin.admin_approve as admin_approve_module

STUDENTS = [{"id": "s-1", "user_id": "u-pending", "role": "student", "account_verified": "pending", "email": "p@example.com", "first_name": "P"}]


@pytest.fixture
def admin(fake_db, monkeypatch, login):
    db = fake_db("services.families.core", tables={"students": [dict(s) for s in STUDENTS], "families": [], "family_shuffle_runs": [{"id": "run-1"}]})
    monkeypatch.setattr(admin_router.service, "supabase", db)
    told = []
    monkeypatch.setattr(admin_approve_module, "email_service",
                        type("E", (), {"send_approval_email": lambda *a: told.append("email"), "send_rejection_email": lambda *a: told.append("email")})())
    monkeypatch.setattr(admin_router.service, "notification_service",
                        type("N", (), {"create_notification_sync": lambda *a, **k: told.append("notification")})())

    async def no_push(**_kwargs):
        told.append("push")
        return {"message": "ok"}

    monkeypatch.setattr(admin_approve_module.expo_push_service, "send_push_notification", no_push)
    client = login("admin")
    client.told = told
    return client


@pytest.mark.parametrize("action", ["approve", "reject"])
def test_unknown_user_is_404_and_nobody_is_told(admin, action):
    resp = admin.post(f"/admin/users/u-nobody/{action}")
    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "user_not_found"
    assert admin.told == []


def test_known_user_is_still_approved(admin):
    assert admin.post("/admin/users/u-pending/approve").status_code == 200


def test_unknown_shuffle_run_is_404(admin):
    resp = admin.post("/families/shuffle_runs/run-nope/deactivate")
    assert resp.status_code == 404
    assert resp.json()["error"]["message"] == "shuffle_run_not_found"


def test_known_shuffle_run_is_deactivated(admin):
    assert admin.post("/families/shuffle_runs/run-1/deactivate").status_code == 200
