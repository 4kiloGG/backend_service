"""Expo push notification channel."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

import requests

from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.notification import (
    DevicePlatform,
    NotificationChannel,
    NotificationPreferenceType as PrefNotificationType,
)
from services.notifications.preferences.service import notification_preferences_service

logger = logging.getLogger("notifications.push_expo")

# Expo accepts at most 100 messages per request; Supabase `in.(...)` lists use the same size.
BATCH_SIZE = 100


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
            logger.error("failed to get device tokens", exc_info=exc)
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
                    logger.warning("push to one device failed", exc_info=exc)

            if failed_tokens:
                self._cleanup_failed_tokens(failed_tokens)

            record_event("push_notification_sent", success_count)
            return {
                "success": True,
                "message": "sent",
                "sent": success_count,
                "failed": failure_count,
                "failed_tokens": failed_tokens,
            }

        except Exception as exc:  # pragma: no cover
            record_event("push_notification_error")
            raise Exception(f"Failed to send push notification: {exc}")

    def send_push_to_users(
        self,
        user_ids: List[str],
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        action_url: Optional[str] = None,
        platforms: Optional[List[DevicePlatform]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """Send one message to every active device of these users, 100 per Expo request.

        Preferences are the caller's job. Returns one result per user; a token Expo
        rejects is switched off, as with single sends.
        """
        notification_data = dict(data or {})
        if action_url:
            notification_data.setdefault("action_url", action_url)

        owner_by_token: Dict[str, str] = {}
        for start in range(0, len(user_ids), BATCH_SIZE):
            query = (
                self.supabase.table("device_tokens")
                .select("user_id,token")
                .in_("user_id", user_ids[start:start + BATCH_SIZE])
                .eq("is_active", True)
            )
            if platforms:
                query = query.in_("platform", [p.value for p in platforms])
            for row in query.execute().data or []:
                owner_by_token[row["token"]] = row["user_id"]

        sent: Dict[str, int] = {}
        failed: Dict[str, List[str]] = {}
        rejected: List[str] = []
        tokens = list(owner_by_token)
        for start in range(0, len(tokens), BATCH_SIZE):
            chunk = tokens[start:start + BATCH_SIZE]
            messages = [{"to": t, "title": title, "body": body, "data": notification_data} for t in chunk]
            try:
                response = requests.post(self.expo_push_url, json=messages, timeout=10)
                response.raise_for_status()
                tickets = response.json().get("data") or []
            except Exception as exc:
                # A whole request failing is Expo or the network, not the devices: keep the tokens.
                logger.warning("expo push batch failed", exc_info=exc)
                for token in chunk:
                    sent.setdefault(owner_by_token[token], 0)
                    failed.setdefault(owner_by_token[token], []).append(token)
                continue
            for token, ticket in zip(chunk, tickets):
                owner = owner_by_token[token]
                sent.setdefault(owner, 0)
                if ticket.get("status") == "ok":
                    sent[owner] += 1
                else:
                    failed.setdefault(owner, []).append(token)
                    rejected.append(token)

        for start in range(0, len(rejected), BATCH_SIZE):
            self._cleanup_failed_tokens(rejected[start:start + BATCH_SIZE])
        record_event("push_notification_sent", sum(sent.values()))

        results: Dict[str, Dict[str, Any]] = {}
        for uid in user_ids:
            if uid not in sent:
                results[uid] = {"success": False, "message": "No active device tokens"}
                continue
            results[uid] = {
                "success": sent[uid] > 0,
                "message": "sent" if sent[uid] else "not delivered",
                "sent": sent[uid],
                "failed": len(failed.get(uid, [])),
                "failed_tokens": failed.get(uid, []),
            }
        return results

    def _send_single_notification(self, token: str, title: str, body: str, data: Dict[str, str]) -> Dict[str, Any]:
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
            logger.warning("failed to switch off rejected tokens", exc_info=exc)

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