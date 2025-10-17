from typing import List, Dict, Any, Optional
import asyncio
from services.expo_push import expo_push_service
from services.notification_preferences import notification_preferences_service
from schemas.notification_preferences import NotificationType as PrefNotificationType, NotificationChannel


async def _send_push_for_user(user_id: str, title: str, body: str, data: Optional[Dict[str, Any]], action_url: Optional[str], notification_type: Optional[str]):
    # Wrap existing expo_push_service async API
    return await expo_push_service.send_push_notification(
        user_id=user_id,
        title=title,
        body=body,
        data=data,
        action_url=action_url,
        notification_type=notification_type
    )


def send_push(user_ids: List[str], title: str, body: str, data: Optional[Dict[str, Any]] = None, action_url: Optional[str] = None, notification_type: Optional[str] = None, admin_override: bool = False, preference_map: Optional[Dict[str, bool]] = None) -> Dict[str, Any]:
    """Send push notifications to a list of users. Runs the underlying async call per-user but batches via loop.

    Returns a map of user_id -> result dict.
    """
    results: Dict[str, Any] = {}
    for uid in user_ids:
        try:
            # Preference check (unless admin override). If a preference_map is provided, use it.
            if not admin_override:
                if preference_map is not None:
                    # preference_map should be keyed by user_id -> bool
                    if uid in preference_map and not preference_map[uid]:
                        results[uid] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                        continue
                elif notification_type:
                    # Map string notification_type to PrefNotificationType
                    mapping = {
                        "account": PrefNotificationType.ACCOUNT_UPDATES,
                        "security": PrefNotificationType.SECURITY_ALERTS,
                        "announcement": PrefNotificationType.ANNOUNCEMENTS,
                        "course": PrefNotificationType.COURSE_UPDATES,
                        "blog": PrefNotificationType.BLOG_COMMENTS,
                        "event": PrefNotificationType.EVENT_REMINDERS,
                    }
                    pref_type = mapping.get(notification_type, None)
                    if pref_type and not notification_preferences_service.should_send_notification(uid, pref_type, NotificationChannel.PUSH):
                        results[uid] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                        continue

            # run the async send per user (expo_push_service handles token lookup)
            res = asyncio.run(_send_push_for_user(uid, title, body, data or {}, action_url, notification_type))
            results[uid] = res
        except Exception as e:
            results[uid] = {"success": False, "message": str(e)}
    return results
