"""Pydantic models for core notification entities."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from .enums import DevicePlatform, NotificationPriority, NotificationType


class NotificationBase(BaseModel):
    title: str = Field(..., max_length=255)
    message: str = Field(..., max_length=1000)
    type: NotificationType
    priority: NotificationPriority = NotificationPriority.MEDIUM
    metadata: Dict[str, Any] = Field(default_factory=dict)
    action_url: Optional[str] = Field(None, max_length=500)
    expires_at: Optional[datetime] = None


class NotificationCreate(NotificationBase):
    user_id: str


class Notification(NotificationBase):
    id: str
    user_id: str
    is_read: bool = False
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class NotificationSummary(BaseModel):
    id: str
    title: str
    message: str
    type: NotificationType
    priority: NotificationPriority
    is_read: bool
    action_url: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DeviceTokenCreate(BaseModel):
    token: str
    platform: DevicePlatform
    device_name: Optional[str] = Field(None, max_length=100)


class DeviceToken(BaseModel):
    id: str
    user_id: str
    token: str
    platform: DevicePlatform
    device_name: Optional[str] = None
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    last_used_at: datetime

    class Config:
        from_attributes = True


class NotificationPreferences(BaseModel):
    """Database representation for notification preference records."""

    id: str
    user_id: str
    notification_type: str
    email_enabled: bool
    push_enabled: bool
    in_app_enabled: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
