"""Firebase Cloud Messaging push notification channel."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from core.config import get_settings
from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.notification.enums import DevicePlatform

try:  # pragma: no cover - optional dependency
    import firebase_admin
    from firebase_admin import credentials, messaging

    FIREBASE_AVAILABLE = True
except ImportError:  # pragma: no cover
    FIREBASE_AVAILABLE = False
    print("[WARN] Firebase Admin SDK not installed. Push notifications disabled.")


class PushNotificationService:
    def __init__(self) -> None:
        self.supabase = get_supabase_client()
        self.settings = get_settings()
        self._firebase_app = None

        if FIREBASE_AVAILABLE:
            self._initialize_firebase()

    def _initialize_firebase(self) -> None:
        try:
            if firebase_admin._apps:
                self._firebase_app = firebase_admin.get_app()
                return

            if self.settings.firebase_credentials_path:
                cred = credentials.Certificate(self.settings.firebase_credentials_path)
                self._firebase_app = firebase_admin.initialize_app(cred)
            else:
                self._firebase_app = firebase_admin.initialize_app()

        except Exception as exc:  # pragma: no cover
            print(f"[ERROR] Failed to initialize Firebase: {exc}")
            self._firebase_app = None

    def is_available(self) -> bool:
        return FIREBASE_AVAILABLE and self._firebase_app is not None

    async def register_device_token(
        self,
        user_id: str,
        token: str,
        platform: DevicePlatform,
        device_name: Optional[str] = None,
    ) -> Dict[str, Any]:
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

    async def unregister_device_token(self, token: str) -> Dict[str, Any]:
        try:
            update_resp = (
                self.supabase.table("device_tokens")
                .update({"is_active": False})
                .eq("token", token)
                .execute()
            )

            if not update_resp.data:
                return {"message": "Token not found", "success": False}

            record_event("device_token_unregistered")
            return {"message": "Device token unregistered successfully", "success": True}

        except Exception as exc:  # pragma: no cover
            record_event("device_token_unregister_error")
            raise Exception(f"Failed to unregister device token: {exc}")

    async def get_user_device_tokens(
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

    async def send_push_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        data: Optional[Dict[str, str]] = None,
        action_url: Optional[str] = None,
        platforms: Optional[List[DevicePlatform]] = None,
    ) -> Dict[str, Any]:
        if not self.is_available():
            return {"success": False, "message": "Push notifications not configured"}

        try:
            tokens: List[str] = []
            if platforms:
                for platform in platforms:
                    tokens.extend(await self.get_user_device_tokens(user_id, platform))
            else:
                tokens = await self.get_user_device_tokens(user_id)

            if not tokens:
                return {"success": False, "message": "No active device tokens"}

            notification_data = data or {}
            if action_url:
                notification_data.setdefault("action_url", action_url)

            message = messaging.MulticastMessage(
                notification=messaging.Notification(title=title, body=body),
                data=notification_data,
                tokens=tokens,
                android=messaging.AndroidConfig(
                    notification=messaging.AndroidNotification(channel_id="default", priority="high")
                ),
                apns=messaging.APNSConfig(
                    payload=messaging.APNSPayload(
                        aps=messaging.Aps(
                            alert=messaging.ApsAlert(title=title, body=body),
                            badge=1,
                            sound="default",
                        )
                    )
                ),
            )

            response = messaging.send_multicast(message)

            if response.failure_count > 0:
                await self._cleanup_failed_tokens(tokens, response.responses)

            record_event("push_notification_sent", response.success_count)
            return {
                "success": True,
                "sent": response.success_count,
                "failed": response.failure_count,
            }

        except Exception as exc:  # pragma: no cover
            record_event("push_notification_error")
            raise Exception(f"Failed to send push notification: {exc}")

    async def _cleanup_failed_tokens(self, tokens: List[str], responses: List[Any]) -> None:
        try:
            invalid_tokens = [tokens[i] for i, res in enumerate(responses) if hasattr(res, "exception") and res.exception]
            if not invalid_tokens:
                return
            self.supabase.table("device_tokens").update({"is_active": False}).in_("token", invalid_tokens).execute()

        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Failed to clean up tokens: {exc}")

    async def send_test_notification(self, user_id: str) -> Dict[str, Any]:
        return await self.send_push_notification(
            user_id=user_id,
            title="🧪 Test Notification",
            body="This is a test push notification from Gibi Gubae!",
            data={"test": "true"},
            action_url="/dashboard",
        )


push_notification_service = PushNotificationService()
