"""Event notifications follow the "event reminders" setting, not the "announcements" one."""

from __future__ import annotations

import pytest

import services.notifications.channels.in_app as in_app
import services.notifications.channels.push_expo as push_expo
import services.notifications.orchestrator as orchestrator
from services.notifications.preferences.service import notification_preferences_service


def off(user_id, notification_type):
    return {"user_id": user_id, "notification_type": notification_type,
            "email_enabled": False, "push_enabled": False, "in_app_enabled": False}


@pytest.fixture
def sent(fake_db, monkeypatch):
    """Ids of the users each channel reached."""
    db = fake_db(orchestrator, tables={"notification_preferences": [
        off("u-no-events", "event_reminders"), off("u-no-announcements", "announcements"),
    ]})
    monkeypatch.setattr(notification_preferences_service, "supabase", db)
    reached = {"in_app": [], "push": [], "types": set()}

    def create(**kwargs):
        reached["in_app"].append(kwargs["user_id"])
        reached["types"].add(kwargs["notification_type"].value)

    def push(user_ids, **_kwargs):
        reached["push"].extend(user_ids)
        return {uid: {"success": True} for uid in user_ids}

    monkeypatch.setattr(orchestrator.notification_orchestrator, "_fetch_user_emails", lambda user_ids: {})
    monkeypatch.setattr(in_app._service, "create_notification", create)
    monkeypatch.setattr(push_expo.expo_push_service, "send_push_to_users", push)
    return reached


def test_event_reminders_follow_the_event_setting(sent):
    result = orchestrator.notification_orchestrator.notify_event_reminder(
        user_ids=["u-default", "u-no-events", "u-no-announcements"],
        event_id="e-1", event_title="Fellowship", time_until="1 day", location="Hall",
    )

    assert sent["in_app"] == sent["push"] == ["u-default", "u-no-announcements"]
    # The app knows a fixed list of types, so events keep being shown as announcements.
    assert sent["types"] == {"announcement"}
    # Nobody starts getting event emails without choosing to.
    assert result.per_recipient["u-default"]["email"].get("reason") == "preference_disabled"


def test_announcements_still_follow_the_announcement_setting(sent):
    orchestrator.notification_orchestrator.notify_new_announcement(
        user_ids=["u-no-events", "u-no-announcements"], announcement_id="a-1", title="Hello", preview="Hi",
    )
    assert sent["in_app"] == ["u-no-events"]


@pytest.mark.parametrize("location, message", [
    ("Hall", "Reminder: 'Fellowship' is happening now. Location: Hall"),
    (None, "Reminder: 'Fellowship' is happening now."),
])
def test_a_reminder_names_the_place_only_if_there_is_one(sent, monkeypatch, location, message):
    messages = []
    monkeypatch.setattr(in_app._service, "create_notification", lambda **kw: messages.append(kw["message"]))
    orchestrator.notification_orchestrator.notify_event_reminder(
        user_ids=["u-default"], event_id="e-1", event_title="Fellowship", time_until="now", location=location,
    )
    assert messages == [message]
