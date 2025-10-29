"""Input payload schemas for notification operations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, validator

from .enums import DevicePlatform, NotificationPriority, NotificationType


class BulkNotificationCreate(BaseModel):
    title: str = Field(..., max_length=255)
    message: str = Field(..., max_length=1000)
    type: NotificationType
    priority: NotificationPriority = NotificationPriority.MEDIUM
    metadata: Dict[str, Any] = Field(default_factory=dict)
    action_url: Optional[str] = Field(None, max_length=500)
    target_users: Optional[List[str]] = Field(None, description="Specific user IDs")
    target_roles: Optional[List[str]] = Field(None, description="Role filter")
    expires_at: Optional[datetime] = None

    @validator("target_users", "target_roles")
    def _validate_targets(cls, value, values):
        if not value and not values.get("target_users") and not values.get("target_roles"):
            # allow broadcast to all if both omitted
            pass
        return value


class PushNotificationPayload(BaseModel):
    title: str = Field(..., max_length=255)
    body: str = Field(..., max_length=1000)
    data: Dict[str, str] = Field(default_factory=dict)
    badge_count: Optional[int] = None
    sound: str = Field(default="default")
    click_action: Optional[str] = None


class PushNotificationRequest(BaseModel):
    user_id: str
    notification: PushNotificationPayload
    platforms: Optional[List[DevicePlatform]] = None
