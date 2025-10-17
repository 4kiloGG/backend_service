"""Compatibility shim: re-export the canonical NotificationService from
`services.notifications.notification_service` to preserve existing import paths.

This file should remain thin — implementation lives in the package copy.
"""

from services.notifications.service import NotificationService, notification_service

__all__ = ["NotificationService", "notification_service"]
"""Core notification service for managing in-app notifications.

Moved from the previous `services/notifications.py` into its own module so the
`services.notifications` package can be imported without triggering circular
imports.
"""

import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from fastapi import HTTPException

from core.supabase.client import get_supabase_client
from core.metrics import record_event
from schemas.notifications import (
    Notification, NotificationCreate, NotificationSummary, 
    NotificationListResponse, NotificationPollResponse, UnreadCountResponse,
    NotificationTemplate, NOTIFICATION_TEMPLATES, NotificationPriority,
    NotificationType, BulkNotificationCreate
)
from schemas.notification_preferences import NotificationType as PrefNotificationType, NotificationChannel


class NotificationService:
    """Service for managing in-app notifications with smart polling optimization."""
    
    def __init__(self):
        self.supabase = get_supabase_client()
    
    def _should_create_in_app_notification(self, user_id: str, notification_type: str) -> bool:
        """Check if an in-app notification should be created based on user preferences."""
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
                user_id, pref_type, NotificationChannel.IN_APP
            )
            
        except Exception as e:
            print(f"[WARN] Error checking notification preferences: {e}")
            # Default to sending on error (fail-safe)
            return True
    
    def create_notification_sync(
        self, 
        user_id: str, 
        template_name: str, 
        template_vars: Dict[str, Any] = None
    ) -> Optional[Dict[str, Any]]:
        """Synchronous notification creation using templates for legacy integration."""
        
        if template_name not in NOTIFICATION_TEMPLATES:
            print(f"[WARN] Unknown notification template: {template_name}")
            return None
        
        template = NOTIFICATION_TEMPLATES[template_name]
        template_vars = template_vars or {}
        
        try:
            rendered = template.render(**template_vars)
            
            # Check user preferences before creating in-app notification
            if not self._should_create_in_app_notification(user_id, rendered["type"].value):
                print(f"[INFO] Skipping in-app notification for user {user_id} due to preferences")
                record_event("notification_skipped_preferences")
                return None
            
            notification_data = {
                "user_id": user_id,
                "title": rendered["title"][:255],
                "message": rendered["message"][:1000],
                "type": rendered["type"].value,
                "priority": rendered["priority"].value,
                "metadata": {"template": template_name, "template_vars": template_vars},
                "action_url": rendered["action_url"]
            }
            
            response = self.supabase.table("notifications").insert(notification_data).execute()
            
            if response.data:
                record_event("notification_created")
                return response.data[0]
            else:
                print(f"[WARN] Failed to create notification: No data returned")
                return None
                
        except KeyError as e:
            print(f"[WARN] Missing template variable for {template_name}: {str(e)}")
            return None
        except Exception as e:
            print(f"[WARN] Failed to create notification: {str(e)}")
            record_event("notification_create_error")
            return None
    
    async def create_notification(
        self, 
        user_id: str, 
        title: str, 
        message: str, 
        notification_type: NotificationType,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        metadata: Dict[str, Any] = None,
        action_url: str = None,
        expires_at: datetime = None
    ) -> Notification:
        """Create a new notification for a user."""
        
        
        notification_data = {
            "user_id": user_id,
            "title": title[:255],  # Ensure max length
            "message": message[:1000],  # Ensure max length
            "type": notification_type.value,
            "priority": priority.value,
            "metadata": metadata or {},
            "action_url": action_url,
            "expires_at": expires_at.isoformat() if expires_at else None
        }
        
        try:
            response = self.supabase.table("notifications").insert(notification_data).execute()
            
            if not response.data:
                raise HTTPException(status_code=500, detail="Failed to create notification")
            
            record_event("notification_created")
            
            # Return the created notification
            notification_dict = response.data[0]
            return Notification(**notification_dict)
            
        except Exception as e:
            record_event("notification_create_error")
            raise HTTPException(status_code=500, detail=f"Failed to create notification: {str(e)}")
    
    async def create_from_template(
        self, 
        user_id: str, 
        template_name: str, 
        template_vars: Dict[str, Any] = None
    ) -> Notification:
        """Create notification using a predefined template."""
        
        if template_name not in NOTIFICATION_TEMPLATES:
            raise HTTPException(status_code=400, detail=f"Unknown template: {template_name}")
        
        template = NOTIFICATION_TEMPLATES[template_name]
        template_vars = template_vars or {}
        
        try:
            rendered = template.render(**template_vars)
            
            return await self.create_notification(
                user_id=user_id,
                title=rendered["title"],
                message=rendered["message"],
                notification_type=rendered["type"],
                priority=rendered["priority"],
                action_url=rendered["action_url"],
                metadata={"template": template_name, "template_vars": template_vars}
            )
            
        except KeyError as e:
            raise HTTPException(status_code=400, detail=f"Missing template variable: {str(e)}")
    
    async def get_notifications_poll(
        self, 
        user_id: str, 
        since: Optional[int] = None, 
        limit: int = 20
    ) -> NotificationPollResponse:
        """Smart polling endpoint that returns recent notifications with server hints."""
        
        current_time = int(time.time() * 1000)
        
        # Build query for notifications since timestamp
        query = (
            self.supabase.table("notifications")
            .select("id,title,message,type,priority,is_read,action_url,created_at")
            .eq("user_id", user_id)
            .eq("is_deleted", False)
            .order("created_at", desc=True)
            .limit(limit + 1)  # Get one extra to check if there are more
        )
        
        # Add since filter if provided
        if since:
            since_datetime = datetime.fromtimestamp(since / 1000).isoformat()
            query = query.gt("created_at", since_datetime)
        
        try:
            response = query.execute()
            notifications_data = response.data or []
            
            # Check if there are more notifications
            has_more = len(notifications_data) > limit
            if has_more:
                notifications_data = notifications_data[:limit]
            
            # Convert to NotificationSummary objects
            notifications = [
                NotificationSummary(**notification) 
                for notification in notifications_data
            ]
            
            # Get unread count
            unread_count = await self._get_unread_count(user_id)
            
            # Calculate suggested polling interval based on activity
            suggested_interval = self._calculate_polling_interval(
                new_notifications_count=len(notifications),
                current_time=current_time
            )
            
            record_event("notification_poll")
            
            return NotificationPollResponse(
                notifications=notifications,
                unread_count=unread_count,
                server_time=current_time,
                suggested_interval=suggested_interval,
                has_more=has_more
            )
        
        except Exception as e:
            record_event("notification_poll_error")
            raise HTTPException(status_code=500, detail=f"Failed to poll notifications: {str(e)}")
    
    async def get_unread_count(self, user_id: str) -> UnreadCountResponse:
        """Get count of unread notifications for badge display."""
        
        unread_count = await self._get_unread_count(user_id)
        
        return UnreadCountResponse(
            unread_count=unread_count,
            server_time=int(time.time() * 1000)
        )
    
    async def get_notifications_paginated(
        self, 
        user_id: str, 
        limit: int = 20, 
        cursor: str = None,
        notification_type: str = None,
        unread_only: bool = False
    ) -> NotificationListResponse:
        """Get paginated list of notifications for history view."""
        
        
        query = (
            self.supabase.table("notifications")
            .select("id,title,message,type,priority,is_read,action_url,created_at")
            .eq("user_id", user_id)
            .eq("is_deleted", False)
            .order("created_at", desc=True)
            .limit(limit + 1)
        )
        
        # Add filters
        if notification_type:
            query = query.eq("type", notification_type)
        
        if unread_only:
            query = query.eq("is_read", False)
        
        if cursor:
            # Decode cursor (assuming it's a timestamp)
            try:
                cursor_datetime = datetime.fromtimestamp(int(cursor) / 1000).isoformat()
                query = query.lt("created_at", cursor_datetime)
            except (ValueError, TypeError):
                raise HTTPException(status_code=400, detail="Invalid cursor")
        
        try:
            response = query.execute()
            notifications_data = response.data or []
            
            # Check if there are more notifications
            has_more = len(notifications_data) > limit
            next_cursor = None
            
            if has_more:
                notifications_data = notifications_data[:limit]
                # Use the last notification's timestamp as next cursor
                last_notification = notifications_data[-1]
                next_cursor = str(int(datetime.fromisoformat(last_notification["created_at"].replace('Z', '+00:00')).timestamp() * 1000))
            
            notifications = [
                NotificationSummary(**notification) 
                for notification in notifications_data
            ]
            
            return NotificationListResponse(
                notifications=notifications,
                has_more=has_more,
                next_cursor=next_cursor,
                server_time=int(time.time() * 1000)
            )
            
        except Exception as e:
            record_event("notification_list_error")
            raise HTTPException(status_code=500, detail=f"Failed to get notifications: {str(e)}")
    
    async def mark_as_read(self, user_id: str, notification_id: str) -> bool:
        """Mark a specific notification as read."""
        try:
            response = (
                self.supabase.table("notifications")
                .update({"is_read": True})
                .eq("id", notification_id)
                .eq("user_id", user_id)
                .execute()
            )
            
            success = bool(response.data)
            if success:
                record_event("notification_marked_read")
            
            return success
            
        except Exception as e:
            record_event("notification_mark_read_error")
            raise HTTPException(status_code=500, detail=f"Failed to mark notification as read: {str(e)}")
    
    async def mark_all_as_read(self, user_id: str) -> int:
        """Mark all notifications as read for a user."""
        
        
        try:
            response = (
                self.supabase.table("notifications")
                .update({"is_read": True})
                .eq("user_id", user_id)
                .eq("is_read", False)
                .execute()
            )
            
            count = len(response.data) if response.data else 0
            record_event("notification_marked_all_read", count)
            
            return count
            
        except Exception as e:
            record_event("notification_mark_all_read_error")
            raise HTTPException(status_code=500, detail=f"Failed to mark all notifications as read: {str(e)}")
    
    async def delete_notification(self, user_id: str, notification_id: str) -> bool:
        """Soft delete a notification."""
        
        
        try:
            response = (
                self.supabase.table("notifications")
                .update({"is_deleted": True})
                .eq("id", notification_id)
                .eq("user_id", user_id)
                .execute()
            )
            
            success = bool(response.data)
            if success:
                record_event("notification_deleted")
            
            return success
            
        except Exception as e:
            record_event("notification_delete_error")
            raise HTTPException(status_code=500, detail=f"Failed to delete notification: {str(e)}")
    
    async def create_bulk_notification(
        self, 
        bulk_request: BulkNotificationCreate,
        admin_user_id: str = None
    ) -> int:
        """Create notifications for multiple users (admin function)."""
        
        # Get target user IDs
        target_users = []
        
        if bulk_request.target_users:
            target_users = bulk_request.target_users
        elif bulk_request.target_roles:
            # Get users by roles
            response = (
                self.supabase.table("students")
                .select("user_id")
                .in_("role", bulk_request.target_roles)
                .eq("account_verified", "active")
                .execute()
            )
            target_users = [row["user_id"] for row in (response.data or [])]
        else:
            # Send to all active users
            response = (
                self.supabase.table("students")
                .select("user_id")
                .eq("account_verified", "active")
                .execute()
            )
            target_users = [row["user_id"] for row in (response.data or [])]
        
        if not target_users:
            return 0
        
        # Create notification data for all users
        notifications_data = []
        for user_id in target_users:
            notifications_data.append({
                "user_id": user_id,
                "title": bulk_request.title[:255],
                "message": bulk_request.message[:1000],
                "type": bulk_request.type.value,
                "priority": bulk_request.priority.value,
                "metadata": {
                    **bulk_request.metadata,
                    "bulk_notification": True,
                    "created_by": admin_user_id
                },
                "action_url": bulk_request.action_url,
                "expires_at": bulk_request.expires_at.isoformat() if bulk_request.expires_at else None
            })
        
        try:
            # Insert all notifications
            response = self.supabase.table("notifications").insert(notifications_data).execute()
            
            created_count = len(response.data) if response.data else 0
            record_event("bulk_notification_created", created_count)
            
            return created_count
            
        except Exception as e:
            record_event("bulk_notification_error")
            raise HTTPException(status_code=500, detail=f"Failed to create bulk notifications: {str(e)}")
    
    async def cleanup_old_notifications(self, days_old: int = 30) -> int:
        """Clean up old notifications to maintain performance."""
        
        cutoff_date = datetime.now() - timedelta(days=days_old)
        
        try:
            response = (
                self.supabase.table("notifications")
                .delete()
                .lt("created_at", cutoff_date.isoformat())
                .execute()
            )
            
            deleted_count = len(response.data) if response.data else 0
            record_event("notification_cleanup", deleted_count)
            
            return deleted_count
            
        except Exception as e:
            record_event("notification_cleanup_error")
            raise HTTPException(status_code=500, detail=f"Failed to cleanup notifications: {str(e)}")
    
    # Private helper methods
    
    async def _get_unread_count(self, user_id: str) -> int:
        """Get unread notification count for a user."""
        try:
            response = (
                self.supabase.table("notifications")
                .select("id", count="exact")
                .eq("user_id", user_id)
                .eq("is_read", False)
                .eq("is_deleted", False)
                .execute()
            )
            
            return response.count or 0
            
        except Exception:
            # Return 0 on error rather than failing
            return 0
    
    def _calculate_polling_interval(self, new_notifications_count: int, current_time: int) -> int:
        """Calculate suggested polling interval based on activity."""
        
        # Base intervals in milliseconds
        if new_notifications_count > 0:
            # Got new notifications, suggest faster polling
            return 5000  # 5 seconds
        
        # Check time of day for activity-based adjustment
        current_hour = datetime.fromtimestamp(current_time / 1000).hour
        
        if 22 <= current_hour or current_hour <= 6:
            # Night time, slower polling
            return 60000  # 1 minute
        elif 9 <= current_hour <= 17:
            # Business hours, moderate polling
            return 15000  # 15 seconds
        else:
            # Off-hours, balanced polling
            return 30000  # 30 seconds
    
    def _is_peak_hours(self) -> bool:
        """Check if current time is peak activity hours."""
        current_hour = datetime.now().hour
        return 9 <= current_hour <= 17  # 9 AM to 5 PM


# Global service instance
notification_service = NotificationService()
