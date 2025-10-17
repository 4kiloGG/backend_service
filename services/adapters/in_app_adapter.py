from typing import List, Dict, Any, Optional
from services.notification_service import NotificationService
import asyncio
from schemas.notifications import NotificationType, NotificationPriority
from services.notification_preferences import notification_preferences_service
from schemas.notification_preferences import NotificationType as PrefNotificationType, NotificationChannel

_svc = NotificationService()


def send_in_app(user_ids: List[str], template_name: str, template_vars: Optional[Dict[str, Any]] = None, admin_override: bool = False, preference_map: Optional[Dict[str, bool]] = None) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    for uid in user_ids:
        try:
            if template_name:
                res = _svc.create_notification_sync(user_id=uid, template_name=template_name, template_vars=template_vars or {})
                results[uid] = {"success": bool(res), "data": res}
            else:
                # Expect template_vars to be a rendered dict with title, message, type, priority, action_url
                title = template_vars.get("title")
                message = template_vars.get("message")
                ntype = template_vars.get("type")
                priority = template_vars.get("priority")
                # Map to enums if necessary
                if isinstance(ntype, str):
                    ntype = NotificationType(ntype)
                if isinstance(priority, str):
                    priority = NotificationPriority(priority)

                # Preference check (unless admin_override). If preference_map provided, use it.
                if not admin_override and isinstance(ntype, NotificationType):
                    if preference_map is not None:
                        if uid in preference_map and not preference_map[uid]:
                            results[uid] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                            continue
                    else:
                        mapping = {
                            "account": PrefNotificationType.ACCOUNT_UPDATES,
                            "security": PrefNotificationType.SECURITY_ALERTS,
                            "announcement": PrefNotificationType.ANNOUNCEMENTS,
                            "course": PrefNotificationType.COURSE_UPDATES,
                            "social": PrefNotificationType.BLOG_COMMENTS,
                            "event": PrefNotificationType.EVENT_REMINDERS,
                        }
                        pref_type = mapping.get(ntype.value, None)
                        if pref_type and not notification_preferences_service.should_send_notification(uid, pref_type, NotificationChannel.IN_APP):
                            results[uid] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                            continue

                # Call async create_notification
                notif = asyncio.run(_svc.create_notification(
                    user_id=uid,
                    title=title,
                    message=message,
                    notification_type=ntype,
                    priority=priority
                ))
                results[uid] = {"success": True, "data": notif}
        except Exception as e:
            results[uid] = {"success": False, "error": str(e)}
    return results
