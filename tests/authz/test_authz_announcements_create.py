"""Only admins create announcements, unless ENABLE_AUTHZ is off.

Seam 1: HTTP routes, the in-memory database and a signed-in user.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def db(announcements_db):
    return announcements_db


@pytest.mark.parametrize("role,status", [("student", 403), ("admin", 200)])
def test_create_announcement_authz(login, role, status):
    res = login(role).post("/announcements/", json={"title": "AuthZ Test", "body": "Body"})

    assert res.status_code == status, res.text


def test_disable_flag_allows_any_role(login, monkeypatch):
    monkeypatch.setenv("ENABLE_AUTHZ", "false")

    res = login("student").post("/announcements/", json={"title": "AuthZ Flag Off", "body": "Body"})

    assert res.status_code == 200, res.text
