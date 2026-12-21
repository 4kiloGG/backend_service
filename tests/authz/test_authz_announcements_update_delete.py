"""Only admins update and delete announcements; unknown ids are 404.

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


def _create(login, **extra):
    res = login("admin").post("/announcements/", json={"title": "U1", "body": "Body", **extra})
    assert res.status_code == 200, res.text
    return res.json()["id"]


def test_update_forbidden_for_student(login, db):
    aid = _create(login)

    res = login("student").put(f"/announcements/{aid}", json={"title": "Nope"})

    assert res.status_code == 403
    assert db.tables["announcements"][0]["title"] == "U1"


def test_update_allowed_for_admin(login):
    aid = _create(login)

    res = login("admin").put(f"/announcements/{aid}", json={"title": "Updated"})

    assert res.status_code == 200, res.text
    assert res.json()["title"] == "Updated"


def test_delete_forbidden_for_student(login, db):
    aid = _create(login)

    res = login("student").delete(f"/announcements/{aid}")

    assert res.status_code == 403
    assert len(db.tables["announcements"]) == 1


def test_delete_allowed_for_admin(login, db):
    aid = _create(login)

    res = login("admin").delete(f"/announcements/{aid}")

    assert res.status_code == 204, res.text
    assert db.tables["announcements"] == []


def test_update_not_found(login):
    res = login("admin").put("/announcements/11111111-1111-1111-1111-111111111111", json={"title": "X"})

    assert res.status_code == 404


def test_delete_not_found(login):
    res = login("admin").delete("/announcements/22222222-2222-2222-2222-222222222222")

    assert res.status_code == 404


def test_update_tags_add_and_remove(login):
    aid = _create(login, tags=["One", "Two"])

    up = login("admin").put(f"/announcements/{aid}", json={"tags": ["two", "Three"]})

    assert up.status_code == 200, up.text
    assert sorted(up.json()["tags"]) == ["three", "two"]
