"""Compatibility shim for notification preferences service.

Existing code may import services.notification_preferences. Keep that import working
by re-exporting the implementation from services.notifications.notification_preferences.
"""

from services.notifications.notification_preferences import (
    NotificationPreferencesService,
    notification_preferences_service,
)

__all__ = ["NotificationPreferencesService", "notification_preferences_service"]
"""Notification preferences service."""

from typing import List, Dict, Any, Optional
from core.supabase.client import get_supabase_client
from schemas.notification_preferences import (
    NotificationPreference, 
    NotificationPreferencesResponse,
    NotificationType,
    NotificationChannel,
    NotificationPreferenceSettings
)


class NotificationPreferencesService:
    """Service for managing user notification preferences."""
    
    def __init__(self):
        self.supabase = get_supabase_client()
    
    def get_user_preferences(self, user_id: str) -> NotificationPreferencesResponse:
        """Get all notification preferences for a user."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .select("*")
                .eq("user_id", user_id)
                .execute()
            )
            
            preferences = []
            for pref in response.data:
                preferences.append(NotificationPreference(
                    notification_type=pref["notification_type"],
                    email_enabled=pref["email_enabled"],
                    push_enabled=pref["push_enabled"],
                    in_app_enabled=pref["in_app_enabled"]
                ))
            
            # Ensure all notification types have preferences
            existing_types = {pref.notification_type for pref in preferences}
            for notification_type in NotificationType:
                if notification_type not in existing_types:
                    # Create default preference
                    default_pref = self._create_default_preference(user_id, notification_type)
                    preferences.append(default_pref)
            
            return NotificationPreferencesResponse(
                user_id=user_id,
                preferences=preferences
            )
            
        except Exception as e:
            print(f"[ERROR] Failed to get user preferences: {e}")
            # Return default preferences on error
            return self._get_default_preferences(user_id)
    
    def update_user_preferences(
        self, 
        user_id: str, 
        preferences_update: Dict[str, NotificationPreferenceSettings]
    ) -> NotificationPreferencesResponse:
        """Update user's notification preferences."""
        try:
            updated_preferences = []
            
            for notification_type, settings in preferences_update.items():
                # Validate notification type
                if notification_type not in [nt.value for nt in NotificationType]:
                    continue
                
                # Upsert preference
                preference_data = {
                    "user_id": user_id,
                    "notification_type": notification_type,
                    "email_enabled": settings.email,
                    "push_enabled": settings.push,
                    "in_app_enabled": settings.in_app
                }
                
                response = (
                    self.supabase.table("notification_preferences")
                    .upsert(preference_data)
                    .execute()
                )
                
                if response.data:
                    pref_data = response.data[0]
                    updated_preferences.append(NotificationPreference(
                        notification_type=pref_data["notification_type"],
                        email_enabled=pref_data["email_enabled"],
                        push_enabled=pref_data["push_enabled"],
                        in_app_enabled=pref_data["in_app_enabled"]
                    ))
            
            # Return complete updated preferences
            return self.get_user_preferences(user_id)
            
        except Exception as e:
            print(f"[ERROR] Failed to update preferences: {e}")
            raise Exception(f"Failed to update notification preferences: {str(e)}")
    
    def get_preference_for_type(
        self, 
        user_id: str, 
        notification_type: NotificationType
    ) -> NotificationPreference:
        """Get preference for a specific notification type."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .select("*")
                .eq("user_id", user_id)
                .eq("notification_type", notification_type.value)
                .single()
                .execute()
            )
            
            if response.data:
                pref = response.data
                return NotificationPreference(
                    notification_type=pref["notification_type"],
                    email_enabled=pref["email_enabled"],
                    push_enabled=pref["push_enabled"],
                    in_app_enabled=pref["in_app_enabled"]
                )
            else:
                # Create and return default preference
                return self._create_default_preference(user_id, notification_type)
                
        except Exception as e:
            print(f"[WARN] Failed to get preference for {notification_type}: {e}")
            # Return default preference
            return NotificationPreference(
                notification_type=notification_type,
                email_enabled=True,
                push_enabled=True,
                in_app_enabled=True
            )
    
    def should_send_notification(
        self, 
        user_id: str, 
        notification_type: NotificationType, 
        channel: NotificationChannel
    ) -> bool:
        """Check if a notification should be sent for a user, type, and channel."""
        try:
            preference = self.get_preference_for_type(user_id, notification_type)
            
            if channel == NotificationChannel.EMAIL:
                return preference.email_enabled
            elif channel == NotificationChannel.PUSH:
                return preference.push_enabled
            elif channel == NotificationChannel.IN_APP:
                return preference.in_app_enabled
            
            return False
            
        except Exception as e:
            print(f"[WARN] Error checking notification preference: {e}")
            # Default to sending on error (fail-safe)
            return True
    
    def _create_default_preference(
        self, 
        user_id: str, 
        notification_type: NotificationType
    ) -> NotificationPreference:
        """Create a default preference for a user and notification type."""
        try:
            # Set sensible defaults based on notification type
            defaults = self._get_type_defaults(notification_type)
            
            preference_data = {
                "user_id": user_id,
                "notification_type": notification_type.value,
                "email_enabled": defaults["email"],
                "push_enabled": defaults["push"],
                "in_app_enabled": defaults["in_app"]
            }
            
            response = (
                self.supabase.table("notification_preferences")
                .upsert(preference_data)
                .execute()
            )
            
            return NotificationPreference(
                notification_type=notification_type,
                email_enabled=defaults["email"],
                push_enabled=defaults["push"],
                in_app_enabled=defaults["in_app"]
            )
            
        except Exception as e:
            print(f"[WARN] Failed to create default preference: {e}")
            return NotificationPreference(
                notification_type=notification_type,
                email_enabled=True,
                push_enabled=True,
                in_app_enabled=True
            )
    
    def _get_type_defaults(self, notification_type: NotificationType) -> Dict[str, bool]:
        """Get sensible defaults for different notification types."""
        defaults_map = {
            NotificationType.ACCOUNT_UPDATES: {"email": True, "push": True, "in_app": True},
            NotificationType.SECURITY_ALERTS: {"email": True, "push": True, "in_app": True},
            NotificationType.ANNOUNCEMENTS: {"email": False, "push": True, "in_app": True},
            NotificationType.COURSE_UPDATES: {"email": True, "push": False, "in_app": True},
            NotificationType.BLOG_COMMENTS: {"email": False, "push": False, "in_app": True},
            NotificationType.EVENT_REMINDERS: {"email": True, "push": True, "in_app": True},
        }
        
        return defaults_map.get(notification_type, {"email": True, "push": True, "in_app": True})
    
    def _get_default_preferences(self, user_id: str) -> NotificationPreferencesResponse:
        """Get default preferences for all notification types."""
        preferences = []
        for notification_type in NotificationType:
            defaults = self._get_type_defaults(notification_type)
            preferences.append(NotificationPreference(
                notification_type=notification_type,
                email_enabled=defaults["email"],
                push_enabled=defaults["push"],
                in_app_enabled=defaults["in_app"]
            ))
        
        return NotificationPreferencesResponse(
            user_id=user_id,
            preferences=preferences
        )

    def get_preferences_for_users(
        self,
        user_ids: List[str],
        notification_type: NotificationType
    ) -> Dict[str, NotificationPreference]:
        """Bulk fetch preferences for a set of users for the same notification type.

        Returns a map of user_id -> NotificationPreference. If a user's preference row is
        missing or an error occurs, a default preference is returned for that user.
        """
        try:
            # Query all preferences for the provided users and notification_type
            response = (
                self.supabase.table("notification_preferences")
                .select("user_id,notification_type,email_enabled,push_enabled,in_app_enabled")
                .in_("user_id", user_ids)
                .eq("notification_type", notification_type.value)
                .execute()
            )

            prefs_map: Dict[str, NotificationPreference] = {}
            rows = response.data or []
            for row in rows:
                prefs_map[row["user_id"]] = NotificationPreference(
                    notification_type=notification_type,
                    email_enabled=row.get("email_enabled", True),
                    push_enabled=row.get("push_enabled", True),
                    in_app_enabled=row.get("in_app_enabled", True)
                )

            # Fill missing users with defaults
            for uid in user_ids:
                if uid not in prefs_map:
                    prefs_map[uid] = self._create_default_preference(uid, notification_type)

            return prefs_map

        except Exception as e:
            print(f"[WARN] Failed to bulk fetch preferences: {e}")
            # Fallback: return defaults for all users
            return {uid: self._create_default_preference(uid, notification_type) for uid in user_ids}
    
    def delete_user_preferences(self, user_id: str) -> bool:
        """Delete all preferences for a user (for account deletion)."""
        try:
            response = (
                self.supabase.table("notification_preferences")
                .delete()
                .eq("user_id", user_id)
                .execute()
            )
            return True
            
        except Exception as e:
            print(f"[ERROR] Failed to delete user preferences: {e}")
            return False


# Create a singleton instance
notification_preferences_service = NotificationPreferencesService()