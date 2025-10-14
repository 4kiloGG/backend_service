"""Notification preferences schemas."""

from pydantic import BaseModel, Field
from typing import Dict, List, Optional
from enum import Enum


class NotificationChannel(str, Enum):
    """Available notification channels."""
    EMAIL = "email"
    PUSH = "push" 
    IN_APP = "in_app"


class NotificationType(str, Enum):
    """Available notification types."""
    ACCOUNT_UPDATES = "account_updates"
    ANNOUNCEMENTS = "announcements"
    COURSE_UPDATES = "course_updates"
    SECURITY_ALERTS = "security_alerts"
    BLOG_COMMENTS = "blog_comments"
    EVENT_REMINDERS = "event_reminders"


class NotificationPreference(BaseModel):
    """Individual notification preference for a specific type."""
    notification_type: NotificationType
    email_enabled: bool = True
    push_enabled: bool = True
    in_app_enabled: bool = True


class NotificationPreferencesResponse(BaseModel):
    """Response model for user's notification preferences."""
    user_id: str
    preferences: List[NotificationPreference]
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class UpdateNotificationPreferences(BaseModel):
    """Request model for updating notification preferences."""
    preferences: Dict[NotificationType, Dict[NotificationChannel, bool]] = Field(
        example={
            "account_updates": {"email": True, "push": True, "in_app": True},
            "announcements": {"email": False, "push": True, "in_app": True},
            "course_updates": {"email": True, "push": False, "in_app": True}
        }
    )


class NotificationPreferenceSettings(BaseModel):
    """Individual notification setting for a type."""
    email: bool = True
    push: bool = True
    in_app: bool = True


class NotificationPreferencesUpdate(BaseModel):
    """Alternative update model with cleaner structure."""
    account_updates: Optional[NotificationPreferenceSettings] = None
    announcements: Optional[NotificationPreferenceSettings] = None
    course_updates: Optional[NotificationPreferenceSettings] = None
    security_alerts: Optional[NotificationPreferenceSettings] = None
    blog_comments: Optional[NotificationPreferenceSettings] = None
    event_reminders: Optional[NotificationPreferenceSettings] = None


class UserNotificationSummary(BaseModel):
    """Summary of user's notification settings."""
    total_types: int
    enabled_channels: Dict[str, int]  # Count of enabled channels per type
    last_updated: Optional[str] = None