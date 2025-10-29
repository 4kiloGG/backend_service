"""Notification schema package exports."""

from . import broadcast, enums, models, preferences, requests, responses, templates
from .broadcast import (
    BroadcastChannels,
    BroadcastHistory,
    BroadcastNotificationRequest,
    BroadcastPriority,
    BroadcastResponse,
    BroadcastStats,
    BroadcastTargetType,
)
from .enums import DevicePlatform, NotificationChannel, NotificationPriority, NotificationType
from .models import (
    DeviceToken,
    DeviceTokenCreate,
    Notification,
    NotificationBase,
    NotificationCreate,
    NotificationPreferences,
    NotificationSummary,
)
from .preferences import (
    NotificationPreference,
    NotificationPreferenceSettings,
    NotificationPreferenceType,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdate,
    UpdateNotificationPreferences,
    UserNotificationSummary,
)
from .requests import (
    BulkNotificationCreate,
    PushNotificationPayload,
    PushNotificationRequest,
)
from .responses import (
    NotificationListResponse,
    NotificationPollResponse,
    UnreadCountResponse,
)
from .templates import NotificationTemplate, NOTIFICATION_TEMPLATES

__all__ = [
    "broadcast",
    "enums",
    "models",
    "preferences",
    "requests",
    "responses",
    "templates",
    "BroadcastChannels",
    "BroadcastHistory",
    "BroadcastNotificationRequest",
    "BroadcastPriority",
    "BroadcastResponse",
    "BroadcastStats",
    "BroadcastTargetType",
    "DevicePlatform",
    "NotificationChannel",
    "NotificationPriority",
    "NotificationType",
    "DeviceToken",
    "DeviceTokenCreate",
    "Notification",
    "NotificationBase",
    "NotificationCreate",
    "NotificationPreferences",
    "NotificationSummary",
    "NotificationPreference",
    "NotificationPreferenceSettings",
    "NotificationPreferenceType",
    "NotificationPreferencesResponse",
    "NotificationPreferencesUpdate",
    "UpdateNotificationPreferences",
    "UserNotificationSummary",
    "BulkNotificationCreate",
    "PushNotificationPayload",
    "PushNotificationRequest",
    "NotificationListResponse",
    "NotificationPollResponse",
    "UnreadCountResponse",
    "NotificationTemplate",
    "NOTIFICATION_TEMPLATES",
]
