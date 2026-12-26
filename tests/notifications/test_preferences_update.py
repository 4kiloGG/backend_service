"""PUT /notifications/preferences/ changes a preference the user already has."""

from __future__ import annotations

import pytest

from services.notifications.preferences import service as preferences_module


@pytest.fixture
def student(fake_db, monkeypatch, login):
    db = fake_db(tables={"notification_preferences": []})
    db.unique("notification_preferences", "user_id", "notification_type")
    monkeypatch.setattr(preferences_module.notification_preferences_service, "supabase", db)
    student = login("student", user_id="u-1")
    student.db = db
    return student


def blog_updates(resp):
    return resp.json()["preferences"]["blog_updates"] if "preferences" in resp.json() else resp.json()["blog_updates"]


def test_a_preference_can_be_changed_twice(student):
    first = student.put("/notifications/preferences/", json={"blog_updates": {"email": False, "push": True, "in_app": True}})
    assert first.status_code == 200
    second = student.put("/notifications/preferences/", json={"blog_updates": {"email": True, "push": False, "in_app": True}})
    assert second.status_code == 200
    rows = [r for r in student.db.tables["notification_preferences"] if r["notification_type"] == "blog_updates"]
    assert len(rows) == 1
    assert (rows[0]["email_enabled"], rows[0]["push_enabled"]) == (True, False)


def test_other_users_preferences_are_untouched(student):
    student.db.tables["notification_preferences"].append(
        {"id": "p-other", "user_id": "u-2", "notification_type": "blog_updates", "email_enabled": True, "push_enabled": True, "in_app_enabled": True}
    )
    student.put("/notifications/preferences/", json={"blog_updates": {"email": False, "push": False, "in_app": False}})
    other = next(r for r in student.db.tables["notification_preferences"] if r["user_id"] == "u-2")
    assert other["email_enabled"] is True
