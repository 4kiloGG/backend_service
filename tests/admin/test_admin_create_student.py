"""Self-registration needs an AAU student email; admins can add a student with any email."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from supabase_auth.errors import AuthApiError

import services.registration.registration_service as registration_module

BODY = {"first_name": "Abebe", "last_name": "Kebede", "email": "abebe@gmail.com",
        "password": "Secret#123", "batch_year": 2018}


@pytest.fixture
def db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))
    db = fake_db(registration_module, tables={"students": []})
    created = []

    def create_user(attrs):
        created.append(attrs)
        return SimpleNamespace(user=SimpleNamespace(id=f"u-{len(created)}"))

    db.auth = SimpleNamespace(admin=SimpleNamespace(create_user=create_user, delete_user=lambda uid: None))
    monkeypatch.setattr(registration_module, "ensure_member_id", lambda sb, sid, batch=None: None)
    db.created_users = created
    return db


def test_admin_adds_a_student_without_an_aau_email(db, login):
    resp = login("admin").post("/admin/students", json=BODY)

    assert resp.status_code == 201, resp.text
    row = db.tables["students"][0]
    assert row["email"] == "abebe@gmail.com"
    assert row["role"] == "student"
    assert row["account_verified"] == "active"
    assert row["batch_year"] == 2018
    assert db.created_users[0]["email_confirm"] is True
    assert "password" not in row


@pytest.mark.parametrize("role", ["student", "course_manager", "qr-moderator"])
def test_only_admins_add_students(db, login, role):
    assert login(role).post("/admin/students", json=BODY).status_code == 403
    assert db.tables["students"] == []


def test_self_registration_still_requires_an_aau_email(db, login):
    resp = login("student").post("/registration/student", json=BODY)

    assert resp.status_code == 422
    assert "aau.edu.et" in resp.text


def test_an_email_that_has_an_account_is_refused_clearly(db, login, monkeypatch):
    def taken(attrs):
        raise AuthApiError("A user with this email address has already been registered", 422, "email_exists")

    db.auth.admin.create_user = taken
    resp = login("admin").post("/admin/students", json=BODY)

    assert resp.status_code == 400
    assert "already exists" in resp.text


def test_a_future_batch_is_refused_before_any_account_is_made(db, login):
    resp = login("admin").post("/admin/students", json={**BODY, "batch_year": 2030})

    assert resp.status_code == 400
    assert db.created_users == []
