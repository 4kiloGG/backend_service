"""Response payload schemas for notification endpoints."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field

from .models import NotificationSummary


class NotificationListResponse(BaseModel):
    notifications: List[NotificationSummary]
    has_more: bool = False
    next_cursor: Optional[str] = None
    server_time: int = Field(..., description="Server timestamp (ms)")


class NotificationPollResponse(BaseModel):
    notifications: List[NotificationSummary]
    unread_count: int
    server_time: int = Field(..., description="Server timestamp (ms)")
    suggested_interval: int = Field(default=10000)
    has_more: bool = False


class UnreadCountResponse(BaseModel):
    unread_count: int
    server_time: int
