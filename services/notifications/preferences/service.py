"""Notification preferences service lives inside the notifications package."""

from typing import List, Dict

try:
    from postgrest.exceptions import APIError  # type: ignore
except Exception:  # pragma: no cover
    APIError = Exception  # type: ignore

from core.config import get_settings
from core.supabase.client import get_supabase_client
from schemas.notification import (
    NotificationChannel,
    NotificationPreference,
    NotificationPreferenceSettings,
    NotificationPreferenceType,
    NotificationPreferencesResponse,
)

NotificationType = NotificationPreferenceType


class NotificationPreferencesService:
    """Service for managing user notification preferences."""

    def __init__(self) -> None:
        self.supabase = get_supabase_client()
        settings = get_settings()
        self._can_persist_defaults = bool(getattr(settings, "supabase_service_role_key", None))
        self._warned_default_write_failure = False

    def get_user_preferences(self, user_id: str) -> NotificationPreferencesResponse:
        """Return all preferences for a user, filling defaults when missing."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .select("*")
                .eq("user_id", user_id)
                .execute()
            )

            preferences: List[NotificationPreference] = []
            for pref in response.data or []:
                preferences.append(
                    NotificationPreference(
                        notification_type=pref["notification_type"],
                        email_enabled=pref.get("email_enabled", True),
                        push_enabled=pref.get("push_enabled", True),
                        in_app_enabled=pref.get("in_app_enabled", True),
                    )
                )

            existing_types = {pref.notification_type for pref in preferences}
            for notification_type in NotificationType:
                if notification_type not in existing_types:
                    preferences.append(self._create_default_preference(user_id, notification_type))

            return NotificationPreferencesResponse(user_id=user_id, preferences=preferences)

        except APIError as exc:  # pragma: no cover - prefer defaults when errors happen
            if getattr(exc, "code", "") != "PGRST116":
                print(f"[ERROR] Failed to get user preferences: {exc}")
            return self._get_default_preferences(user_id)
        except Exception as exc:  # pragma: no cover
            print(f"[ERROR] Failed to get user preferences: {exc}")
            return self._get_default_preferences(user_id)

    def update_user_preferences(
        self,
        user_id: str,
        preferences_update: Dict[str, NotificationPreferenceSettings],
    ) -> NotificationPreferencesResponse:
        """Upsert provided preferences and return the refreshed list."""
        try:
            for notification_type, settings in preferences_update.items():
                if notification_type not in [nt.value for nt in NotificationType]:
                    raise ValueError(f"Invalid notification type: {notification_type}")

                pref_data = {
                    "user_id": user_id,
                    "notification_type": notification_type,
                    "email_enabled": settings.email,
                    "push_enabled": settings.push,
                    "in_app_enabled": settings.in_app,
                }
                # Match the unique (user_id, notification_type) key, not just the id.
                self.supabase.table("notification_preferences").upsert(
                    pref_data, on_conflict="user_id,notification_type"
                ).execute()

            return self.get_user_preferences(user_id)

        except Exception as exc:
            print(f"[ERROR] Failed to update preferences: {exc}")
            raise Exception(f"Failed to update notification preferences: {exc}") from exc

    def get_preference_for_type(
        self,
        user_id: str,
        notification_type: NotificationType,
    ) -> NotificationPreference:
        """Fetch a single preference record, falling back to defaults."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .select("email_enabled,push_enabled,in_app_enabled")
                .eq("user_id", user_id)
                .eq("notification_type", notification_type.value)
                .limit(1)
                .execute()
            )

            rows = response.data or []
            if rows:
                pref = rows[0]
                return NotificationPreference(
                    notification_type=notification_type,
                    email_enabled=pref.get("email_enabled", True),
                    push_enabled=pref.get("push_enabled", True),
                    in_app_enabled=pref.get("in_app_enabled", True),
                )

            return self._create_default_preference(user_id, notification_type)

        except APIError as exc:  # pragma: no cover
            if getattr(exc, "code", "") != "PGRST116":
                print(f"[WARN] Failed to get preference for {notification_type}: {exc}")
            return NotificationPreference(
                notification_type=notification_type,
                email_enabled=True,
                push_enabled=True,
                in_app_enabled=True,
            )

    def should_send_notification(
        self,
        user_id: str,
        notification_type: NotificationType,
        channel: NotificationChannel,
    ) -> bool:
        """Return whether a channel is enabled for a user/type."""
        try:
            preference = self.get_preference_for_type(user_id, notification_type)
            if channel == NotificationChannel.EMAIL:
                return preference.email_enabled
            if channel == NotificationChannel.PUSH:
                return preference.push_enabled
            if channel == NotificationChannel.IN_APP:
                return preference.in_app_enabled
            return True
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Error checking notification preference: {exc}")
            return True

    def get_preferences_for_users(
        self,
        user_ids: List[str],
        notification_type: NotificationType,
    ) -> Dict[str, NotificationPreference]:
        """Bulk-load preferences for many users, filling defaults as needed."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .select("user_id,email_enabled,push_enabled,in_app_enabled")
                .in_("user_id", user_ids)
                .eq("notification_type", notification_type.value)
                .execute()
            )
            prefs_map: Dict[str, NotificationPreference] = {}
            for row in response.data or []:
                prefs_map[row["user_id"]] = NotificationPreference(
                    notification_type=notification_type,
                    email_enabled=row.get("email_enabled", True),
                    push_enabled=row.get("push_enabled", True),
                    in_app_enabled=row.get("in_app_enabled", True),
                )

            for uid in user_ids:
                if uid not in prefs_map:
                    prefs_map[uid] = self._create_default_preference(uid, notification_type)

            return prefs_map

        except APIError as exc:  # pragma: no cover
            if getattr(exc, "code", "") != "PGRST116":
                print(f"[WARN] Bulk preference lookup failed: {exc}")
            return {uid: self._create_default_preference(uid, notification_type) for uid in user_ids}
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Bulk preference lookup failed: {exc}")
            return {uid: self._create_default_preference(uid, notification_type) for uid in user_ids}

    def delete_user_preferences(self, user_id: str) -> bool:
        """Delete all preference records for a user."""
        try:
            self.supabase.table("notification_preferences").delete().eq("user_id", user_id).execute()
            return True
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Failed to delete preferences for {user_id}: {exc}")
            return False

    def _create_default_preference(
        self,
        user_id: str,
        notification_type: NotificationType,
    ) -> NotificationPreference:
        defaults = self._get_type_defaults(notification_type)
        pref_data = {
            "user_id": user_id,
            "notification_type": notification_type.value,
            "email_enabled": defaults.get("email", True),
            "push_enabled": defaults.get("push", True),
            "in_app_enabled": defaults.get("in_app", True),
        }
        if self._can_persist_defaults:
            try:
                self.supabase.table("notification_preferences").insert(pref_data).execute()
            except APIError as exc:  # pragma: no cover
                if getattr(exc, "code", "") == "42501":
                    if not self._warned_default_write_failure:
                        print(
                            "[INFO] Notification preference defaults cannot be persisted due to RLS; using in-memory defaults only."
                        )
                        self._warned_default_write_failure = True
                    self._can_persist_defaults = False
                else:
                    if not self._warned_default_write_failure:
                        print(f"[WARN] Failed to insert default preference: {exc}")
                        self._warned_default_write_failure = True
            except Exception as exc:  # pragma: no cover
                if not self._warned_default_write_failure:
                    print(f"[WARN] Failed to insert default preference: {exc}")
                    self._warned_default_write_failure = True
                self._can_persist_defaults = False

        return NotificationPreference(
            notification_type=notification_type,
            email_enabled=pref_data["email_enabled"],
            push_enabled=pref_data["push_enabled"],
            in_app_enabled=pref_data["in_app_enabled"],
        )

    def _get_type_defaults(self, notification_type: NotificationType) -> Dict[str, bool]:
        defaults_map = {
            NotificationType.ACCOUNT_UPDATES: {"email": True, "push": True, "in_app": True},
            NotificationType.SECURITY_ALERTS: {"email": True, "push": True, "in_app": True},
            NotificationType.ANNOUNCEMENTS: {"email": False, "push": True, "in_app": True},
            NotificationType.COURSE_UPDATES: {"email": True, "push": False, "in_app": True},
            NotificationType.BLOG_UPDATES: {"email": True, "push": True, "in_app": True},
            NotificationType.BLOG_COMMENTS: {"email": True, "push": False, "in_app": True},
            NotificationType.FORUM_COMMENTS: {"email": True, "push": False, "in_app": True},
            NotificationType.EVENT_REMINDERS: {"email": False, "push": True, "in_app": True},
        }
        return defaults_map.get(notification_type, {"email": True, "push": True, "in_app": True})

    def _get_default_preferences(self, user_id: str) -> NotificationPreferencesResponse:
        preferences = []
        for notification_type in NotificationType:
            defaults = self._get_type_defaults(notification_type)
            preferences.append(
                NotificationPreference(
                    notification_type=notification_type,
                    email_enabled=defaults.get("email", True),
                    push_enabled=defaults.get("push", True),
                    in_app_enabled=defaults.get("in_app", True),
                )
            )
        return NotificationPreferencesResponse(user_id=user_id, preferences=preferences)


notification_preferences_service = NotificationPreferencesService()