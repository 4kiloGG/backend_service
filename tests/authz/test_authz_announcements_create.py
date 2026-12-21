"""Only admins create announcements, unless ENABLE_AUTHZ is off.

Seam 1: HTTP routes, the in-memory database and a signed-in user.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import services.announcements as announcements_module


@pytest.fixture(autouse=True)
def db(fake_db, monkeypatch):
    db = fake_db(announcements_module, tables={"announcements": [], "students": []})
    db.defaults("announcements", updated_at=lambda: datetime.now(timezone.utc).isoformat())  # column default now()
    monkeypatch.setattr(announcements_module.notification_orchestrator, "notify_new_announcement", lambda **_k: None)
    return db


@pytest.mark.parametrize("role,status", [("student", 403), ("admin", 200)])
def test_create_announcement_authz(login, role, status):
    res = login(role).post("/announcements/", json={"title": "AuthZ Test", "body": "Body"})

    assert res.status_code == status, res.text


def test_disable_flag_allows_any_role(login, monkeypatch):
    monkeypatch.setenv("ENABLE_AUTHZ", "false")

    res = login("student").post("/announcements/", json={"title": "AuthZ Flag Off", "body": "Body"})

    assert res.status_code == 200, res.text
