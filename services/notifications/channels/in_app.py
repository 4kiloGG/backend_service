"""In-app notification channel adapter."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional

from schemas.notification import (
    NotificationChannel,
    NotificationPreferenceType as PrefNotificationType,
    NotificationPriority,
    NotificationType,
)

from services.notifications.preferences.service import notification_preferences_service
from services.notifications.service import NotificationService


_service = NotificationService()


def send(
    user_ids: List[str],
    payload: Dict[str, Any],
    admin_override: bool = False,
    preference_map: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """Send in-app notifications using the core service."""

    results: Dict[str, Any] = {}
    for uid in user_ids:
        try:
            if not _should_send(uid, payload.get("type"), admin_override, preference_map):
                results[uid] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                continue

            notification_type = _coerce_type(payload.get("type"))
            priority = _coerce_priority(payload.get("priority"))

            notif = asyncio.run(
                _service.create_notification(
                    user_id=uid,
                    title=payload.get("title"),
                    message=payload.get("message"),
                    notification_type=notification_type,
                    priority=priority,
                    metadata=payload.get("metadata"),
                    action_url=payload.get("action_url"),
                )
            )
            results[uid] = {"success": True, "data": notif}
        except Exception as exc:  # pragma: no cover
            results[uid] = {"success": False, "error": str(exc)}
    return results


def _should_send(
    user_id: str,
    notification_type: Any,
    admin_override: bool,
    preference_map: Optional[Dict[str, bool]],
) -> bool:
    if admin_override:
        return True

    if preference_map is not None:
        return preference_map.get(user_id, True)

    pref_type = _map_to_pref(notification_type)
    if pref_type is None:
        return True

    return notification_preferences_service.should_send_notification(
        user_id,
        pref_type,
        NotificationChannel.IN_APP,
    )


def _map_to_pref(notification_type: Any):
    value = notification_type.value if isinstance(notification_type, NotificationType) else notification_type
    mapping = {
        "account": PrefNotificationType.ACCOUNT_UPDATES,
        "security": PrefNotificationType.SECURITY_ALERTS,
        "announcement": PrefNotificationType.ANNOUNCEMENTS,
        "course": PrefNotificationType.COURSE_UPDATES,
        "blog": PrefNotificationType.BLOG_UPDATES,
        "blog_comment": PrefNotificationType.BLOG_COMMENTS,
        "forum_comment": PrefNotificationType.FORUM_COMMENTS,
        "event": PrefNotificationType.EVENT_REMINDERS,
    }
    return mapping.get(value)


def _coerce_type(value: Any) -> NotificationType:
    if isinstance(value, NotificationType):
        return value
    if isinstance(value, str):
        try:
            return NotificationType(value)
        except ValueError:
            return NotificationType.SYSTEM
    return NotificationType.SYSTEM


def _coerce_priority(value: Any) -> NotificationPriority:
    if isinstance(value, NotificationPriority):
        return value
    if isinstance(value, str):
        try:
            return NotificationPriority(value)
        except ValueError:
            return NotificationPriority.MEDIUM
    return NotificationPriority.MEDIUM