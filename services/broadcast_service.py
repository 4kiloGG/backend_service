"""Admin broadcasting service for sending notifications to multiple users."""

import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional

from core.supabase.client import get_supabase_client
from core.metrics import record_event
from services.notifications.integrator import notification_integrator
from schemas.broadcast import (
    BroadcastNotificationRequest, BroadcastResponse, BroadcastHistory,
    BroadcastStats, BroadcastTargetType, BroadcastPriority
)


class BroadcastService:
    """Service for admin broadcasting notifications to multiple users."""
    
    def __init__(self):
        self.supabase = get_supabase_client()
    
    def get_target_user_ids(self, target_type: BroadcastTargetType, specific_user_ids: Optional[List[str]] = None) -> List[str]:
        """Get list of user IDs based on target type."""
        
        try:
            if target_type == BroadcastTargetType.SPECIFIC_USERS:
                return specific_user_ids or []
            
            elif target_type == BroadcastTargetType.ALL_USERS:
                # Get all active users
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data]
            
            elif target_type == BroadcastTargetType.STUDENTS:
                # Get students only
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("role", "student")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data]
            
            elif target_type == BroadcastTargetType.TEACHERS:
                # Get teachers/staff
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .in_("role", ["teacher", "staff", "instructor"])
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data]
            
            elif target_type == BroadcastTargetType.ADMINS:
                # Get admin users
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("role", "admin")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data]
            
            elif target_type == BroadcastTargetType.ACTIVE_USERS:
                # Get users active in last 30 days
                thirty_days_ago = (datetime.now() - timedelta(days=30)).isoformat()
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .gte("updated_at", thirty_days_ago)
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data]
            
            else:
                return []
                
        except Exception as e:
            print(f"[ERROR] Failed to get target users: {e}")
            return []
    
    def send_broadcast_notification(
        self, 
        request: BroadcastNotificationRequest,
        admin_user_id: str
    ) -> BroadcastResponse:
        """Send broadcast notification to multiple users."""
        
        broadcast_id = str(uuid.uuid4())
        
        try:
            # Get target user IDs
            target_user_ids = self.get_target_user_ids(
                request.target_type, 
                request.target_user_ids
            )
            
            if not target_user_ids:
                return BroadcastResponse(
                    broadcast_id=broadcast_id,
                    target_count=0,
                    message="No target users found",
                    status="failed",
                    created_at=datetime.now().isoformat()
                )
            
            # Create broadcast record
            broadcast_record = self._create_broadcast_record(
                broadcast_id, request, admin_user_id, len(target_user_ids)
            )
            
            # Send notifications using the integrator
            sent_count = 0
            failed_count = 0
            
            for user_id in target_user_ids:
                try:
                    # Create custom template variables
                    template_vars = {
                        "custom_title": request.title,
                        "custom_message": request.message,
                        "custom_action_url": request.action_url or ""
                    }
                    
                    # Send via triple delivery if all channels enabled, otherwise selective
                    if request.channels.email and request.channels.push and request.channels.in_app:
                        notification_integrator._send_triple_delivery(
                            user_id, "admin_broadcast", template_vars, "announcement"
                        )
                    else:
                        # Selective delivery based on channel preferences
                        if request.channels.in_app:
                            notification_integrator.notification_service.create_notification_sync(
                                user_id=user_id,
                                template_name="admin_broadcast",
                                template_vars=template_vars
                            )
                        
                        if request.channels.push:
                            import asyncio
                            asyncio.run(notification_integrator.expo_push_service.send_push_notification(
                                user_id=user_id,
                                title=request.title,
                                body=request.message,
                                action_url=request.action_url,
                                notification_type="announcement"
                            ))
                    
                    sent_count += 1
                    
                except Exception as e:
                    print(f"[WARN] Failed to send broadcast to user {user_id}: {e}")
                    failed_count += 1
            
            # Update broadcast record with results
            self._update_broadcast_record(broadcast_id, sent_count, failed_count)
            
            record_event("admin_broadcast_sent", {
                "target_count": len(target_user_ids),
                "sent_count": sent_count,
                "failed_count": failed_count
            })
            
            return BroadcastResponse(
                broadcast_id=broadcast_id,
                target_count=len(target_user_ids),
                message=f"Broadcast sent to {sent_count} users, {failed_count} failed",
                status="completed",
                created_at=datetime.now().isoformat()
            )
            
        except Exception as e:
            print(f"[ERROR] Failed to send broadcast: {e}")
            return BroadcastResponse(
                broadcast_id=broadcast_id,
                target_count=0,
                message=f"Broadcast failed: {str(e)}",
                status="failed",
                created_at=datetime.now().isoformat()
            )
    
    def _create_broadcast_record(
        self, 
        broadcast_id: str, 
        request: BroadcastNotificationRequest,
        admin_user_id: str,
        target_count: int
    ) -> Dict[str, Any]:
        """Create a record of the broadcast for history tracking."""
        
        try:
            broadcast_data = {
                "id": broadcast_id,
                "title": request.title,
                "message": request.message,
                "target_type": request.target_type.value,
                "target_count": target_count,
                "priority": request.priority.value,
                "channels": {
                    "email": request.channels.email,
                    "push": request.channels.push,
                    "in_app": request.channels.in_app
                },
                "action_url": request.action_url,
                "created_by": admin_user_id,
                "status": "sending",
                "sent_count": 0,
                "failed_count": 0,
                "created_at": datetime.now().isoformat()
            }
            
            # Store in broadcast_history table (we'll create this table)
            response = (
                self.supabase.table("broadcast_history")
                .insert(broadcast_data)
                .execute()
            )
            
            return response.data[0] if response.data else broadcast_data
            
        except Exception as e:
            print(f"[WARN] Failed to create broadcast record: {e}")
            return {}
    
    def _update_broadcast_record(self, broadcast_id: str, sent_count: int, failed_count: int):
        """Update broadcast record with completion stats."""
        
        try:
            update_data = {
                "sent_count": sent_count,
                "failed_count": failed_count,
                "status": "completed",
                "completed_at": datetime.now().isoformat()
            }
            
            self.supabase.table("broadcast_history").update(update_data).eq("id", broadcast_id).execute()
            
        except Exception as e:
            print(f"[WARN] Failed to update broadcast record: {e}")
    
    def get_broadcast_history(self, admin_user_id: str, limit: int = 50) -> List[BroadcastHistory]:
        """Get broadcast history for an admin user."""
        
        try:
            response = (
                self.supabase.table("broadcast_history")
                .select("*")
                .eq("created_by", admin_user_id)
                .order("created_at", desc=True)
                .limit(limit)
                .execute()
            )
            
            history = []
            for record in response.data:
                history.append(BroadcastHistory(
                    id=record["id"],
                    title=record["title"],
                    message=record["message"],
                    target_type=record["target_type"],
                    target_count=record["target_count"],
                    sent_count=record["sent_count"],
                    failed_count=record["failed_count"],
                    priority=record["priority"],
                    channels=record["channels"],
                    created_by=record["created_by"],
                    created_at=record["created_at"],
                    completed_at=record.get("completed_at"),
                    status=record["status"]
                ))
            
            return history
            
        except Exception as e:
            print(f"[ERROR] Failed to get broadcast history: {e}")
            return []
    
    def get_broadcast_stats(self, admin_user_id: str) -> BroadcastStats:
        """Get broadcast statistics for an admin user."""
        
        try:
            # Get all broadcasts for this admin
            response = (
                self.supabase.table("broadcast_history")
                .select("*")
                .eq("created_by", admin_user_id)
                .execute()
            )
            
            broadcasts = response.data
            total_broadcasts = len(broadcasts)
            total_recipients = sum(b["sent_count"] for b in broadcasts)
            total_attempts = sum(b["target_count"] for b in broadcasts)
            success_rate = (total_recipients / total_attempts * 100) if total_attempts > 0 else 0
            
            # Recent broadcasts (last 10)
            recent_broadcasts = self.get_broadcast_history(admin_user_id, limit=10)
            
            # Channel usage stats
            channel_usage = {"email": 0, "push": 0, "in_app": 0}
            priority_distribution = {"low": 0, "medium": 0, "high": 0, "urgent": 0}
            
            for broadcast in broadcasts:
                channels = broadcast.get("channels", {})
                if channels.get("email"):
                    channel_usage["email"] += 1
                if channels.get("push"):
                    channel_usage["push"] += 1
                if channels.get("in_app"):
                    channel_usage["in_app"] += 1
                
                priority = broadcast.get("priority", "medium")
                if priority in priority_distribution:
                    priority_distribution[priority] += 1
            
            return BroadcastStats(
                total_broadcasts=total_broadcasts,
                total_recipients=total_recipients,
                success_rate=round(success_rate, 2),
                recent_broadcasts=recent_broadcasts,
                channel_usage=channel_usage,
                priority_distribution=priority_distribution
            )
            
        except Exception as e:
            print(f"[ERROR] Failed to get broadcast stats: {e}")
            return BroadcastStats(
                total_broadcasts=0,
                total_recipients=0,
                success_rate=0.0,
                recent_broadcasts=[],
                channel_usage={"email": 0, "push": 0, "in_app": 0},
                priority_distribution={"low": 0, "medium": 0, "high": 0, "urgent": 0}
            )


# Create singleton instance
broadcast_service = BroadcastService()