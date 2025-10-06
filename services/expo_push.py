"""Expo Push Notifications service for sending push notifications via Expo."""

import requests
from typing import List, Dict, Any, Optional
from datetime import datetime

from core.supabase.client import get_supabase_client
from core.metrics import record_event
from schemas.notifications import DevicePlatform
from schemas.notification_preferences import NotificationType as PrefNotificationType, NotificationChannel


class ExpoPushService:
    """Service for sending push notifications via Expo Push Notifications."""
    
    def __init__(self):
        self.supabase = get_supabase_client()
        self.expo_push_url = "https://exp.host/--/api/v2/push/send"
        
    def is_available(self) -> bool:
        """Expo Push is always available - no configuration needed."""
        return True
    
    async def register_device_token(
        self, 
        user_id: str, 
        token: str, 
        platform: DevicePlatform,
        device_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """Register an Expo Push Token for push notifications."""
        
        # Validate Expo token format
        if not self._is_valid_expo_token(token):
            raise Exception("Invalid Expo Push Token format")
        
        try:
            # Check if token already exists
            existing_resp = (
                self.supabase.table("device_tokens")
                .select("id,is_active")
                .eq("token", token)
                .execute()
            )
            
            if existing_resp.data:
                # Update existing token
                update_resp = (
                    self.supabase.table("device_tokens")
                    .update({
                        "user_id": user_id,
                        "platform": platform.value,
                        "device_name": device_name,
                        "is_active": True,
                        "last_used_at": datetime.utcnow().isoformat()
                    })
                    .eq("token", token)
                    .execute()
                )
                record_event("device_token_updated")
                return {"message": "Device token updated successfully", "token_id": existing_resp.data[0]["id"]}
            else:
                # Insert new token
                insert_resp = (
                    self.supabase.table("device_tokens")
                    .insert({
                        "user_id": user_id,
                        "token": token,
                        "platform": platform.value,
                        "device_name": device_name,
                        "is_active": True,
                        "last_used_at": datetime.utcnow().isoformat()
                    })
                    .execute()
                )
                
                if not insert_resp.data:
                    raise Exception("Failed to register device token")
                
                record_event("device_token_registered")
                return {"message": "Device token registered successfully", "token_id": insert_resp.data[0]["id"]}
                
        except Exception as e:
            record_event("device_token_register_error")
            raise Exception(f"Failed to register device token: {str(e)}")
    
    async def unregister_device_token(self, token: str) -> Dict[str, Any]:
        """Unregister a device token (mark as inactive)."""
        
        try:
            update_resp = (
                self.supabase.table("device_tokens")
                .update({"is_active": False})
                .eq("token", token)
                .execute()
            )
            
            if not update_resp.data:
                return {"message": "Device token not found", "success": False}
            
            record_event("device_token_unregistered")
            return {"message": "Device token unregistered successfully", "success": True}
            
        except Exception as e:
            record_event("device_token_unregister_error")
            raise Exception(f"Failed to unregister device token: {str(e)}")
    
    async def get_user_device_tokens(self, user_id: str, platform: Optional[DevicePlatform] = None) -> List[str]:
        """Get active Expo Push Tokens for a user."""
        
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
            
        except Exception as e:
            print(f"[ERROR] Failed to get user device tokens: {e}")
            return []
    
    async def send_push_notification(
        self, 
        user_id: str, 
        title: str, 
        body: str,
        data: Optional[Dict[str, str]] = None,
        action_url: Optional[str] = None,
        platforms: Optional[List[DevicePlatform]] = None,
        notification_type: Optional[str] = None
    ) -> Dict[str, Any]:
        """Send push notification to all user's devices via Expo."""
        
        try:
            # Check user preferences before sending push notification
            if notification_type and not self._should_send_push_notification(user_id, notification_type):
                return {"success": False, "message": "Push notifications disabled for this type"}
            
            # Get user's device tokens
            tokens = []
            if platforms:
                for platform in platforms:
                    platform_tokens = await self.get_user_device_tokens(user_id, platform)
                    tokens.extend(platform_tokens)
            else:
                tokens = await self.get_user_device_tokens(user_id)
            
            if not tokens:
                return {"success": False, "message": "No active device tokens found"}
            
            # Prepare notification data
            notification_data = data or {}
            if action_url:
                notification_data["action_url"] = action_url
            
            # Send notifications to Expo Push service
            success_count = 0
            failure_count = 0
            failed_tokens = []
            
            for token in tokens:
                try:
                    result = self._send_single_notification(token, title, body, notification_data)
                    if result["success"]:
                        success_count += 1
                    else:
                        failure_count += 1
                        if result.get("invalid_token"):
                            failed_tokens.append(token)
                except Exception as e:
                    print(f"[ERROR] Failed to send to token {token}: {e}")
                    failure_count += 1
                    failed_tokens.append(token)
            
            # Clean up invalid tokens
            if failed_tokens:
                await self._cleanup_failed_tokens(failed_tokens)
            
            record_event("push_notification_sent", success_count)
            
            return {
                "success": True,
                "message": f"Push notification sent to {success_count} devices",
                "success_count": success_count,
                "failure_count": failure_count
            }
            
        except Exception as e:
            record_event("push_notification_error")
            print(f"[ERROR] Failed to send push notification: {e}")
            return {"success": False, "message": f"Failed to send push notification: {str(e)}"}
    
    def _send_single_notification(
        self, 
        token: str, 
        title: str, 
        body: str, 
        data: Dict[str, str]
    ) -> Dict[str, Any]:
        """Send a single push notification via Expo API."""
        
        try:
            payload = {
                "to": token,
                "title": title,
                "body": body,
                "data": data,
                "sound": "default",
                "priority": "high"
            }
            
            response = requests.post(
                self.expo_push_url,
                json=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Check for Expo-specific errors
                if "data" in result and len(result["data"]) > 0:
                    push_result = result["data"][0]
                    
                    if push_result.get("status") == "error":
                        error_code = push_result.get("details", {}).get("error")
                        
                        # Check if token is invalid
                        if error_code in ["DeviceNotRegistered", "InvalidCredentials"]:
                            return {"success": False, "invalid_token": True}
                        else:
                            print(f"[WARN] Expo push error: {error_code}")
                            return {"success": False, "invalid_token": False}
                    else:
                        return {"success": True}
                else:
                    return {"success": True}
            else:
                print(f"[ERROR] Expo API error: {response.status_code} - {response.text}")
                return {"success": False, "invalid_token": False}
                
        except Exception as e:
            print(f"[ERROR] Failed to send single notification: {e}")
            return {"success": False, "invalid_token": False}
    
    async def _cleanup_failed_tokens(self, failed_tokens: List[str]):
        """Clean up device tokens that failed to send (invalid tokens)."""
        
        try:
            for token in failed_tokens:
                await self.unregister_device_token(token)
            
            print(f"[INFO] Cleaned up {len(failed_tokens)} invalid device tokens")
            
        except Exception as e:
            print(f"[ERROR] Failed to cleanup failed tokens: {e}")
    
    def _should_send_push_notification(self, user_id: str, notification_type: str) -> bool:
        """Check if a push notification should be sent based on user preferences."""
        try:
            # Import here to avoid circular imports
            from services.notification_preferences import notification_preferences_service
            
            # Map notification types to preference types
            type_mapping = {
                "account": PrefNotificationType.ACCOUNT_UPDATES,
                "security": PrefNotificationType.SECURITY_ALERTS,
                "announcement": PrefNotificationType.ANNOUNCEMENTS,
                "course": PrefNotificationType.COURSE_UPDATES,
                "blog": PrefNotificationType.BLOG_COMMENTS,
                "event": PrefNotificationType.EVENT_REMINDERS,
            }
            
            pref_type = type_mapping.get(notification_type)
            if not pref_type:
                # Default to sending if type not mapped
                return True
            
            return notification_preferences_service.should_send_notification(
                user_id, pref_type, NotificationChannel.PUSH
            )
            
        except Exception as e:
            print(f"[WARN] Error checking push notification preferences: {e}")
            # Default to sending on error (fail-safe)
            return True

    def _is_valid_expo_token(self, token: str) -> bool:
        """Validate Expo Push Token format."""
        
        # Expo tokens start with 'ExponentPushToken[' or 'ExpoPushToken['
        # Or can be just the UUID part for newer SDK versions
        if not token:
            return False
        
        # Check for new format (ExponentPushToken[...] or ExpoPushToken[...])
        if (token.startswith("ExponentPushToken[") and token.endswith("]")) or \
           (token.startswith("ExpoPushToken[") and token.endswith("]")):
            return True
        
        # Check for UUID format (newer SDK versions)
        if len(token) > 20 and not token.startswith("http"):
            return True
        
        return False
    
    async def send_test_notification(self, user_id: str) -> Dict[str, Any]:
        """Send a test push notification to a user."""
        
        return await self.send_push_notification(
            user_id=user_id,
            title="🧪 Test Notification",
            body="This is a test push notification from Gibi Gubae!",
            data={"test": "true"},
            action_url="/dashboard"
        )


# Global instance
expo_push_service = ExpoPushService()