"""Schemas for admin broadcast workflows."""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class BroadcastTargetType(str, Enum):
    """Supported audience selectors for broadcast campaigns."""

    ALL_USERS = "all_users"
    STUDENTS = "students"
    TEACHERS = "teachers"
    ADMINS = "admins"
    SPECIFIC_USERS = "specific_users"
    ACTIVE_USERS = "active_users"


class BroadcastPriority(str, Enum):
    """Priority levels consumers can choose for broadcasts."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class BroadcastChannels(BaseModel):
    """Channel toggles for a broadcast send."""

    email: bool = True
    push: bool = True
    in_app: bool = True


class BroadcastNotificationRequest(BaseModel):
    """Inbound payload when scheduling or sending a broadcast."""

    title: str = Field(..., max_length=255)
    message: str = Field(..., max_length=1000)
    target_type: BroadcastTargetType
    target_user_ids: Optional[List[str]] = Field(
        None, description="Specific user IDs (when target_type is specific_users)"
    )
    priority: BroadcastPriority = Field(
        BroadcastPriority.MEDIUM, description="Broadcast priority"
    )
    channels: BroadcastChannels = Field(
        default_factory=BroadcastChannels, description="Enabled delivery channels"
    )
    action_url: Optional[str] = Field(None, max_length=500, description="Deep link URL")
    schedule_for: Optional[str] = Field(None, description="Schedule for later (ISO datetime)")
    expires_hours: Optional[int] = Field(24, description="Notification expiry in hours")


class BroadcastResponse(BaseModel):
    """API response after queuing or executing a broadcast."""

    broadcast_id: str
    target_count: int
    message: str
    status: str
    scheduled_for: Optional[str] = None
    created_at: str


class BroadcastHistory(BaseModel):
    """Historical record used for audit or dashboards."""

    id: str
    title: str
    message: str
    target_type: str
    target_count: int
    sent_count: int
    failed_count: int
    priority: str
    channels: Dict[str, bool]
    created_by: str
    created_at: str
    completed_at: Optional[str] = None
    status: str


class BroadcastStats(BaseModel):
    """Aggregated statistics for broadcast activity."""

    total_broadcasts: int
    total_recipients: int
    success_rate: float
    recent_broadcasts: List[BroadcastHistory]
    channel_usage: Dict[str, int]
    priority_distribution: Dict[str, int]
