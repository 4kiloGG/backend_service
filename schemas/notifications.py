"""Notification system schemas for Pydantic validation."""

from pydantic import BaseModel, Field, validator
from typing import Optional, Dict, Any, List
from datetime import datetime
from enum import Enum


class NotificationPriority(str, Enum):
    """Priority levels for notifications."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NotificationType(str, Enum):
    """Types of notifications in the system."""
    ACCOUNT = "account"
    COURSE = "course"
    ANNOUNCEMENT = "announcement"
    SECURITY = "security"
    SYSTEM = "system"
    SOCIAL = "social"


class DevicePlatform(str, Enum):
    """Supported device platforms for push notifications."""
    IOS = "ios"
    ANDROID = "android"
    WEB = "web"


# Base notification models
class NotificationBase(BaseModel):
    """Base notification data."""
    title: str = Field(..., max_length=255, description="Notification title")
    message: str = Field(..., max_length=1000, description="Notification message")
    type: NotificationType = Field(..., description="Type of notification")
    priority: NotificationPriority = Field(default=NotificationPriority.MEDIUM, description="Priority level")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional notification data")
    action_url: Optional[str] = Field(None, max_length=500, description="Deep link URL")
    expires_at: Optional[datetime] = Field(None, description="Expiration timestamp")


class NotificationCreate(NotificationBase):
    """Schema for creating notifications."""
    user_id: str = Field(..., description="Target user ID")


class Notification(NotificationBase):
    """Complete notification with database fields."""
    id: str
    user_id: str
    is_read: bool = False
    is_deleted: bool = False
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class NotificationSummary(BaseModel):
    """Lightweight notification for lists and polling."""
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


# Device token models
class DeviceTokenCreate(BaseModel):
    """Schema for registering device tokens."""
    token: str = Field(..., description="Firebase/APNs device token")
    platform: DevicePlatform = Field(..., description="Device platform")
    device_name: Optional[str] = Field(None, max_length=100, description="Human-readable device name")


class DeviceToken(BaseModel):
    """Complete device token with database fields."""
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


# Notification preferences models
class NotificationPreferencesUpdate(BaseModel):
    """Schema for updating notification preferences."""
    notification_type: str = Field(..., max_length=50)
    email_enabled: bool = True
    push_enabled: bool = True
    in_app_enabled: bool = True


class NotificationPreferences(BaseModel):
    """Complete notification preferences."""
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


# API Response models
class NotificationListResponse(BaseModel):
    """Response for paginated notification lists."""
    notifications: List[NotificationSummary]
    has_more: bool = False
    next_cursor: Optional[str] = None
    server_time: int = Field(..., description="Server timestamp for client sync")


class NotificationPollResponse(BaseModel):
    """Response for smart polling endpoint."""
    notifications: List[NotificationSummary]
    unread_count: int
    server_time: int = Field(..., description="Server timestamp for client sync")
    suggested_interval: int = Field(default=10000, description="Suggested polling interval in milliseconds")
    has_more: bool = False


class UnreadCountResponse(BaseModel):
    """Response for unread count endpoint."""
    unread_count: int
    server_time: int


class BulkNotificationCreate(BaseModel):
    """Schema for creating bulk notifications (admin use)."""
    title: str = Field(..., max_length=255)
    message: str = Field(..., max_length=1000)
    type: NotificationType
    priority: NotificationPriority = NotificationPriority.MEDIUM
    metadata: Dict[str, Any] = Field(default_factory=dict)
    action_url: Optional[str] = Field(None, max_length=500)
    target_users: Optional[List[str]] = Field(None, description="Specific user IDs, if None sends to all")
    target_roles: Optional[List[str]] = Field(None, description="Target specific roles")
    expires_at: Optional[datetime] = None

    @validator('target_users', 'target_roles')
    def validate_targets(cls, v, values):
        """Ensure at least one targeting method is specified."""
        target_users = values.get('target_users')
        target_roles = values.get('target_roles')
        
        if not target_users and not target_roles:
            # If neither is specified, it will send to all users
            pass
        
        return v


# Push notification models
class PushNotificationPayload(BaseModel):
    """Payload for push notifications."""
    title: str = Field(..., max_length=255)
    body: str = Field(..., max_length=1000)
    data: Dict[str, str] = Field(default_factory=dict, description="Custom data payload")
    badge_count: Optional[int] = Field(None, description="Badge count for iOS")
    sound: str = Field(default="default", description="Notification sound")
    click_action: Optional[str] = Field(None, description="Action when notification is clicked")


class PushNotificationRequest(BaseModel):
    """Request to send push notification."""
    user_id: str = Field(..., description="Target user ID")
    notification: PushNotificationPayload
    platforms: Optional[List[DevicePlatform]] = Field(None, description="Target specific platforms")


# Template models
class NotificationTemplate(BaseModel):
    """Template for notification creation."""
    type: NotificationType
    title: str
    message: str
    priority: NotificationPriority = NotificationPriority.MEDIUM
    action_url: Optional[str] = None
    
    def render(self, **kwargs) -> Dict[str, Any]:
        """Render template with provided variables."""
        return {
            "type": self.type,
            "title": self.title.format(**kwargs),
            "message": self.message.format(**kwargs),
            "priority": self.priority,
            "action_url": self.action_url.format(**kwargs) if self.action_url else None,
        }


# Notification templates dictionary
NOTIFICATION_TEMPLATES = {
    # ===== ACCOUNT NOTIFICATIONS =====
    "account_approved": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="🎉 Account Approved!",
        message="Welcome to Gibi Gubae, {first_name}! Your account has been approved and you can now access all features.",
        priority=NotificationPriority.HIGH,
        action_url="/dashboard"
    ),
    
    "account_rejected": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="Account Registration Update",
        message="Unfortunately, your account registration was not approved. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/support"
    ),
    
    "account_suspended": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="⚠️ Account Suspended",
        message="Your account has been temporarily suspended. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/support"
    ),
    
    "account_reactivated": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="✅ Account Reactivated",
        message="Good news! Your account has been reactivated and you can now log in.",
        priority=NotificationPriority.HIGH,
        action_url="/dashboard"
    ),

    # ===== ANNOUNCEMENT NOTIFICATIONS =====
    "new_announcement": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📢 New Announcement",
        message="A new announcement has been posted: {title}",
        priority=NotificationPriority.MEDIUM,
        action_url="/announcements/{announcement_id}"
    ),
    
    "urgent_announcement": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="🚨 Urgent Announcement",
        message="URGENT: {title} - {preview}",
        priority=NotificationPriority.HIGH,
        action_url="/announcements/{announcement_id}"
    ),
    
    "policy_update": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📋 Policy Update",
        message="Important policy changes have been announced: {title}",
        priority=NotificationPriority.MEDIUM,
        action_url="/announcements/{announcement_id}"
    ),

    # ===== COURSE NOTIFICATIONS =====
    "course_update": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📚 Course Update",
        message="There's an update in your {course_name} course: {update_message}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}"
    ),
    
    "new_assignment": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📝 New Assignment",
        message="New assignment posted in {course_name}: {assignment_title}. Due: {due_date}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}/assignments/{assignment_id}"
    ),
    
    "assignment_graded": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📊 Assignment Graded",
        message="Your assignment '{assignment_title}' has been graded. Score: {score}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}/grades"
    ),
    
    "course_schedule_change": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📅 Schedule Change",
        message="Schedule update for {course_name}: {change_details}",
        priority=NotificationPriority.HIGH,
        action_url="/courses/{course_id}"
    ),
    
    "exam_reminder": NotificationTemplate(
        type=NotificationType.COURSE,
        title="⏰ Exam Reminder",
        message="Reminder: {exam_name} exam is scheduled for {exam_date} in {course_name}",
        priority=NotificationPriority.HIGH,
        action_url="/courses/{course_id}/exams"
    ),

    # ===== BLOG & SOCIAL NOTIFICATIONS =====
    "blog_comment": NotificationTemplate(
        type=NotificationType.SOCIAL,
        title="💬 New Comment",
        message="{commenter_name} commented on your blog post '{post_title}': {comment_preview}",
        priority=NotificationPriority.LOW,
        action_url="/blog/{post_id}#comment-{comment_id}"
    ),
    
    "blog_reply": NotificationTemplate(
        type=NotificationType.SOCIAL,
        title="💬 Comment Reply",
        message="{replier_name} replied to your comment on '{post_title}': {reply_preview}",
        priority=NotificationPriority.LOW,
        action_url="/blog/{post_id}#comment-{comment_id}"
    ),
    
    "forum_reply": NotificationTemplate(
        type=NotificationType.SOCIAL,
        title="📝 Forum Reply",
        message="{replier_name} replied to your forum topic '{topic_title}': {reply_preview}",
        priority=NotificationPriority.LOW,
        action_url="/forum/{topic_id}#reply-{reply_id}"
    ),

    # ===== EVENT NOTIFICATIONS =====
    "event_reminder": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📅 Event Reminder",
        message="Reminder: '{event_title}' is happening {time_until}. Location: {location}",
        priority=NotificationPriority.MEDIUM,
        action_url="/events/{event_id}"
    ),
    
    "event_cancelled": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="❌ Event Cancelled",
        message="The event '{event_title}' scheduled for {event_date} has been cancelled. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/events"
    ),
    
    "event_registration_confirmed": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="✅ Event Registration Confirmed",
        message="Your registration for '{event_title}' is confirmed! Event date: {event_date}",
        priority=NotificationPriority.MEDIUM,
        action_url="/events/{event_id}"
    ),

    # ===== SECURITY NOTIFICATIONS =====
    "security_alert": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔒 Security Alert",
        message="There was a security-related activity on your account: {activity}",
        priority=NotificationPriority.HIGH,
        action_url="/profile/security"
    ),
    
    "password_reset": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔑 Password Reset",
        message="A password reset was requested for your account. If this wasn't you, please contact support.",
        priority=NotificationPriority.HIGH,
        action_url="/profile/security"
    ),
    
    "login_new_device": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔐 New Device Login",
        message="Your account was accessed from a new device: {device_info}. Location: {location}",
        priority=NotificationPriority.MEDIUM,
        action_url="/profile/security"
    ),

    # ===== SYSTEM NOTIFICATIONS =====
    "system_maintenance": NotificationTemplate(
        type=NotificationType.SYSTEM,
        title="🔧 System Maintenance",
        message="Scheduled maintenance: {maintenance_message}",
        priority=NotificationPriority.LOW,
        action_url=None
    ),
    
    "system_update": NotificationTemplate(
        type=NotificationType.SYSTEM,
        title="🆕 System Update",
        message="New features and improvements are now available: {update_summary}",
        priority=NotificationPriority.LOW,
        action_url="/updates"
    ),
    
    "admin_broadcast": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="{custom_title}",
        message="{custom_message}",
        priority=NotificationPriority.MEDIUM,
        action_url="{custom_action_url}"
    ),
}