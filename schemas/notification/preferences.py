"""Schemas for user notification preferences."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field

from .enums import NotificationChannel


class NotificationPreferenceType(str, Enum):
    """Notification categories that users can toggle."""

    ACCOUNT_UPDATES = "account_updates"
    ANNOUNCEMENTS = "announcements"
    COURSE_UPDATES = "course_updates"
    SECURITY_ALERTS = "security_alerts"
    BLOG_COMMENTS = "blog_comments"
    FORUM_COMMENTS = "forum_comments"
    BLOG_UPDATES = "blog_updates"
    EVENT_REMINDERS = "event_reminders"


class NotificationPreference(BaseModel):
    """Individual preference toggle for a specific category."""

    notification_type: NotificationPreferenceType
    email_enabled: bool = True
    push_enabled: bool = True
    in_app_enabled: bool = True


class NotificationPreferencesResponse(BaseModel):
    """Envelope returned when fetching all preferences for a user."""

    user_id: str
    preferences: List[NotificationPreference]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class NotificationPreferenceSettings(BaseModel):
    """Convenience container for per-channel settings."""

    email: bool = True
    push: bool = True
    in_app: bool = True


class UpdateNotificationPreferences(BaseModel):
    """Legacy bulk update payload keyed by preference type."""

    preferences: Dict[NotificationPreferenceType, Dict[NotificationChannel, bool]] = Field(
        default_factory=dict,
        example={
            NotificationPreferenceType.ACCOUNT_UPDATES: {
                NotificationChannel.EMAIL: True,
                NotificationChannel.PUSH: True,
                NotificationChannel.IN_APP: True,
            },
            NotificationPreferenceType.ANNOUNCEMENTS: {
                NotificationChannel.EMAIL: False,
                NotificationChannel.PUSH: True,
                NotificationChannel.IN_APP: True,
            },
        },
    )


class NotificationPreferencesUpdate(BaseModel):
    """Newer update payload with explicit fields per category."""

    account_updates: Optional[NotificationPreferenceSettings] = None
    announcements: Optional[NotificationPreferenceSettings] = None
    course_updates: Optional[NotificationPreferenceSettings] = None
    security_alerts: Optional[NotificationPreferenceSettings] = None
    blog_comments: Optional[NotificationPreferenceSettings] = None
    blog_updates: Optional[NotificationPreferenceSettings] = None
    forum_comments: Optional[NotificationPreferenceSettings] = None
    event_reminders: Optional[NotificationPreferenceSettings] = None


class UserNotificationSummary(BaseModel):
    """Aggregate summary returned by reporting endpoints."""

    total_types: int
    enabled_channels: Dict[str, int]
    last_updated: Optional[str] = None
