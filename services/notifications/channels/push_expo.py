"""Expo push notification channel."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.notification import (
    DevicePlatform,
    NotificationChannel,
    NotificationPreferenceType as PrefNotificationType,
)
from services.notifications.preferences.service import notification_preferences_service


class ExpoPushService:
    """Service for sending push notifications via Expo."""

    def __init__(self) -> None:
        self.supabase = get_supabase_client()
        self.expo_push_url = "https://exp.host/--/api/v2/push/send"

    def register_device_token(
        self,
        user_id: str,
        token: str,
        platform: DevicePlatform,
        device_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not self._is_valid_expo_token(token):
            raise ValueError("Invalid Expo Push Token format")

        try:
            existing_resp = (
                self.supabase.table("device_tokens")
                .select("id,is_active")
                .eq("token", token)
                .execute()
            )

            if existing_resp.data:
                existing = existing_resp.data[0]
                self.supabase.table("device_tokens").update(
                    {
                        "user_id": user_id,
                        "platform": platform.value,
                        "device_name": device_name,
                        "is_active": True,
                        "updated_at": datetime.utcnow().isoformat(),
                    }
                ).eq("id", existing["id"]).execute()
            else:
                self.supabase.table("device_tokens").insert(
                    {
                        "user_id": user_id,
                        "token": token,
                        "platform": platform.value,
                        "device_name": device_name,
                        "is_active": True,
                    }
                ).execute()

            record_event("device_token_registered")
            return {"message": "Device token registered successfully", "success": True}

        except Exception as exc:  # pragma: no cover
            record_event("device_token_register_error")
            raise Exception(f"Failed to register device token: {exc}")

    def unregister_device_token(self, user_id: str, token: str) -> Dict[str, Any]:
        """Switch off one of the user's own devices. Someone else's token reads as not found."""
        try:
            update_resp = (
                self.supabase.table("device_tokens")
                .update({"is_active": False})
                .eq("token", token)
                .eq("user_id", user_id)
                .execute()
            )
            if not update_resp.data:
                return {"message": "Token not found", "success": False}

            record_event("device_token_unregistered")
            return {"message": "Device token unregistered successfully", "success": True}

        except Exception as exc:  # pragma: no cover
            record_event("device_token_unregister_error")
            raise Exception(f"Failed to unregister device token: {exc}")

    def get_user_device_tokens(
        self, user_id: str, platform: Optional[DevicePlatform] = None
    ) -> List[str]:
        try:
            query = (
                self.supabase.table("device_tokens")
                .select("token")
                .eq("user_id", user_id)
                .eq("is_active", True)
            )
            if platform:
                query = query.eq("platform", platform.value)

            response = query.execute()
            return [token["token"] for token in response.data] if response.data else []

        except Exception as exc:  # pragma: no cover
            print(f"[ERROR] Failed to get user device tokens: {exc}")
            return []

    def send_push_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        data: Optional[Dict[str, str]] = None,
        action_url: Optional[str] = None,
        platforms: Optional[List[DevicePlatform]] = None,
        notification_type: Optional[str] = None,
        admin_override: bool = False,
    ) -> Dict[str, Any]:
        try:
            if (
                not admin_override
                and notification_type
                and not self._should_send_push_notification(user_id, notification_type)
            ):
                return {"success": False, "skipped": True, "reason": "preference_disabled"}

            tokens: List[str] = []
            if platforms:
                for platform in platforms:
                    tokens.extend(self.get_user_device_tokens(user_id, platform))
            else:
                tokens = self.get_user_device_tokens(user_id)

            if not tokens:
                return {"success": False, "message": "No active device tokens"}

            notification_data = data or {}
            if action_url:
                notification_data.setdefault("action_url", action_url)

            success_count = 0
            failure_count = 0
            failed_tokens: List[str] = []

            for token in tokens:
                try:
                    self._send_single_notification(token, title, body, notification_data)
                    success_count += 1
                except Exception as exc:  # pragma: no cover
                    failure_count += 1
                    failed_tokens.append(token)
                    print(f"[WARN] Failed to send push to {token}: {exc}")

            if failed_tokens:
                self._cleanup_failed_tokens(failed_tokens)

            record_event("push_notification_sent", success_count)
            return {
                "success": True,
                "sent": success_count,
                "failed": failure_count,
                "failed_tokens": failed_tokens,
            }

        except Exception as exc:  # pragma: no cover
            record_event("push_notification_error")
            raise Exception(f"Failed to send push notification: {exc}")

    def _send_single_notification(self, token: str, title: str, body: str, data: Dict[str, str]) -> Dict[str, Any]:
        import requests

        payload = {
            "to": token,
            "title": title,
            "body": body,
            "data": data,
        }
        response = requests.post(self.expo_push_url, json=payload, timeout=10)
        response.raise_for_status()
        return response.json()

    def _cleanup_failed_tokens(self, failed_tokens: List[str]) -> None:
        try:
            self.supabase.table("device_tokens").update({"is_active": False}).in_("token", failed_tokens).execute()
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Failed to clean up tokens: {exc}")

    def _should_send_push_notification(self, user_id: str, notification_type: str) -> bool:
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
        pref_type = mapping.get(notification_type)
        if not pref_type:
            return True
        return notification_preferences_service.should_send_notification(
            user_id,
            pref_type,
            NotificationChannel.PUSH,
        )

    def _is_valid_expo_token(self, token: str) -> bool:
        if not token:
            return False
        if (token.startswith("ExponentPushToken[") and token.endswith("]")) or (
            token.startswith("ExpoPushToken[") and token.endswith("]")
        ):
            return True
        if len(token) > 20 and not token.startswith("http"):
            return True
        return False

    def send_test_notification(self, user_id: str) -> Dict[str, Any]:
        return self.send_push_notification(
            user_id=user_id,
            title="🧪 Test Notification",
            body="This is a test push notification from Gibi Gubae!",
            data={"test": "true"},
            action_url="/dashboard",
        )


expo_push_service = ExpoPushService()