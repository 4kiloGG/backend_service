"""Core enums for the notification domain."""

from enum import Enum


class NotificationPriority(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NotificationType(str, Enum):
    ACCOUNT = "account"
    COURSE = "course"
    ANNOUNCEMENT = "announcement"
    BLOG = "blog"
    BLOG_COMMENT = "blog_comment"
    FORUM_COMMENT = "forum_comment"
    SECURITY = "security"
    SYSTEM = "system"
    SOCIAL = "social"


class NotificationChannel(str, Enum):
    EMAIL = "email"
    PUSH = "push"
    IN_APP = "in_app"


class DevicePlatform(str, Enum):
    IOS = "ios"
    ANDROID = "android"
    WEB = "web"
