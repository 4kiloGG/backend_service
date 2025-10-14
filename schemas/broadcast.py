"""Admin broadcasting system for sending notifications to multiple users."""

from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum


class BroadcastTargetType(str, Enum):
    """Types of broadcast targets."""
    ALL_USERS = "all_users"
    STUDENTS = "students"
    TEACHERS = "teachers"
    ADMINS = "admins"
    SPECIFIC_USERS = "specific_users"
    ACTIVE_USERS = "active_users"  # Users active in last 30 days


class BroadcastPriority(str, Enum):
    """Priority levels for broadcast notifications."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"


class BroadcastChannels(BaseModel):
    """Channels for broadcast delivery."""
    email: bool = True
    push: bool = True
    in_app: bool = True


class BroadcastNotificationRequest(BaseModel):
    """Request model for broadcasting notifications."""
    title: str = Field(..., max_length=255, description="Notification title")
    message: str = Field(..., max_length=1000, description="Notification message")
    target_type: BroadcastTargetType = Field(..., description="Who to send to")
    target_user_ids: Optional[List[str]] = Field(None, description="Specific user IDs (if target_type is specific_users)")
    priority: BroadcastPriority = Field(default=BroadcastPriority.MEDIUM, description="Broadcast priority")
    channels: BroadcastChannels = Field(default_factory=BroadcastChannels, description="Delivery channels")
    action_url: Optional[str] = Field(None, max_length=500, description="Deep link URL")
    schedule_for: Optional[str] = Field(None, description="Schedule for later (ISO datetime)")
    expires_hours: Optional[int] = Field(24, description="Notification expiry in hours")


class BroadcastResponse(BaseModel):
    """Response model for broadcast operations."""
    broadcast_id: str
    target_count: int
    message: str
    status: str
    scheduled_for: Optional[str] = None
    created_at: str


class BroadcastHistory(BaseModel):
    """Historical broadcast record."""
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
    status: str  # pending, sending, completed, failed


class BroadcastStats(BaseModel):
    """Statistics for broadcast notifications."""
    total_broadcasts: int
    total_recipients: int
    success_rate: float
    recent_broadcasts: List[BroadcastHistory]
    channel_usage: Dict[str, int]  # Count by channel
    priority_distribution: Dict[str, int]  # Count by priority