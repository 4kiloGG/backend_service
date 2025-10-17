"""Notification integrations for different system components."""

import asyncio
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta

from services.notification_service import NotificationService
from services.expo_push import expo_push_service
from utils.email import email_service
from core.metrics import record_event


class NotificationIntegrator:
    """Service for integrating notifications across different system components."""
    
    def __init__(self):
        self.notification_service = NotificationService()
    
    def _send_triple_delivery(
        self, 
        user_id: str, 
        template_name: str, 
        template_vars: Dict[str, Any],
        notification_type: str = None
    ):
        """Send notification via all three channels (Email + In-App + Push)."""
        
        # 1. Create in-app notification
        try:
            in_app_result = self.notification_service.create_notification_sync(
                user_id=user_id,
                template_name=template_name,
                template_vars=template_vars
            )
            if in_app_result:
                print(f"[INFO] In-app notification created: {template_name}")
        except Exception as e:
            print(f"[WARN] Failed to create in-app notification: {e}")
        
        # 2. Send push notification
        try:
            from schemas.notifications import NOTIFICATION_TEMPLATES
            if template_name in NOTIFICATION_TEMPLATES:
                template = NOTIFICATION_TEMPLATES[template_name]
                rendered = template.render(**template_vars)
                
                push_result = asyncio.run(expo_push_service.send_push_notification(
                    user_id=user_id,
                    title=rendered["title"],
                    body=rendered["message"],
                    data={"type": template_name, "template_vars": template_vars},
                    action_url=rendered["action_url"],
                    notification_type=notification_type
                ))
                print(f"[INFO] Push notification sent: {push_result.get('message', 'Success')}")
        except Exception as e:
            print(f"[WARN] Failed to send push notification: {e}")
        
        # 3. Send email notification (if applicable)
        # TODO: Integrate with email service based on template
        
        record_event("triple_delivery_notification")

    # ===== ANNOUNCEMENT INTEGRATIONS =====
    
    def notify_new_announcement(
        self, 
        user_ids: List[str], 
        announcement_id: str,
        title: str,
        preview: str = None,
        is_urgent: bool = False
    ):
        """Send notifications for new announcements."""
        
        template_name = "urgent_announcement" if is_urgent else "new_announcement"
        template_vars = {
            "title": title,
            "announcement_id": announcement_id,
            "preview": preview or title[:100]
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, template_name, template_vars, "announcement")
            except Exception as e:
                print(f"[WARN] Failed to send announcement notification to {user_id}: {e}")
        
        record_event("announcement_notifications_sent", {"count": len(user_ids)})
    
    def notify_policy_update(
        self, 
        user_ids: List[str], 
        announcement_id: str,
        title: str
    ):
        """Send notifications for policy updates."""
        
        template_vars = {
            "title": title,
            "announcement_id": announcement_id
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "policy_update", template_vars, "announcement")
            except Exception as e:
                print(f"[WARN] Failed to send policy update notification to {user_id}: {e}")

    # ===== COURSE INTEGRATIONS =====
    
    def notify_new_assignment(
        self,
        user_ids: List[str],
        course_id: str,
        course_name: str,
        assignment_id: str,
        assignment_title: str,
        due_date: str
    ):
        """Send notifications for new assignments."""
        
        template_vars = {
            "course_name": course_name,
            "course_id": course_id,
            "assignment_id": assignment_id,
            "assignment_title": assignment_title,
            "due_date": due_date
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "new_assignment", template_vars, "course")
            except Exception as e:
                print(f"[WARN] Failed to send assignment notification to {user_id}: {e}")
    
    def notify_assignment_graded(
        self,
        user_id: str,
        course_id: str,
        assignment_title: str,
        score: str
    ):
        """Send notification when assignment is graded."""
        
        template_vars = {
            "course_id": course_id,
            "assignment_title": assignment_title,
            "score": score
        }
        
        try:
            self._send_triple_delivery(user_id, "assignment_graded", template_vars, "course")
        except Exception as e:
            print(f"[WARN] Failed to send grade notification to {user_id}: {e}")
    
    def notify_exam_reminder(
        self,
        user_ids: List[str],
        course_id: str,
        course_name: str,
        exam_name: str,
        exam_date: str
    ):
        """Send exam reminder notifications."""
        
        template_vars = {
            "course_id": course_id,
            "course_name": course_name,
            "exam_name": exam_name,
            "exam_date": exam_date
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "exam_reminder", template_vars, "course")
            except Exception as e:
                print(f"[WARN] Failed to send exam reminder to {user_id}: {e}")

    # ===== BLOG & SOCIAL INTEGRATIONS =====
    
    def notify_blog_comment(
        self,
        post_author_id: str,
        commenter_name: str,
        post_id: str,
        post_title: str,
        comment_id: str,
        comment_preview: str
    ):
        """Send notification for new blog comment."""
        
        template_vars = {
            "commenter_name": commenter_name,
            "post_id": post_id,
            "post_title": post_title,
            "comment_id": comment_id,
            "comment_preview": comment_preview[:100]
        }
        
        try:
            self._send_triple_delivery(post_author_id, "blog_comment", template_vars, "blog")
        except Exception as e:
            print(f"[WARN] Failed to send blog comment notification: {e}")
    
    def notify_comment_reply(
        self,
        original_commenter_id: str,
        replier_name: str,
        post_id: str,
        post_title: str,
        comment_id: str,
        reply_preview: str
    ):
        """Send notification for comment reply."""
        
        template_vars = {
            "replier_name": replier_name,
            "post_id": post_id,
            "post_title": post_title,
            "comment_id": comment_id,
            "reply_preview": reply_preview[:100]
        }
        
        try:
            self._send_triple_delivery(original_commenter_id, "blog_reply", template_vars, "blog")
        except Exception as e:
            print(f"[WARN] Failed to send comment reply notification: {e}")

    # ===== EVENT INTEGRATIONS =====
    
    def notify_event_reminder(
        self,
        user_ids: List[str],
        event_id: str,
        event_title: str,
        time_until: str,
        location: str
    ):
        """Send event reminder notifications."""
        
        template_vars = {
            "event_id": event_id,
            "event_title": event_title,
            "time_until": time_until,
            "location": location
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "event_reminder", template_vars, "event")
            except Exception as e:
                print(f"[WARN] Failed to send event reminder to {user_id}: {e}")
    
    def notify_event_cancelled(
        self,
        user_ids: List[str],
        event_title: str,
        event_date: str,
        reason: str = "No reason provided"
    ):
        """Send event cancellation notifications."""
        
        template_vars = {
            "event_title": event_title,
            "event_date": event_date,
            "reason": reason
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "event_cancelled", template_vars, "event")
            except Exception as e:
                print(f"[WARN] Failed to send event cancellation to {user_id}: {e}")

    # ===== SECURITY INTEGRATIONS =====
    
    def notify_password_reset(self, user_id: str):
        """Send password reset notification."""
        
        try:
            self._send_triple_delivery(user_id, "password_reset", {}, "security")
        except Exception as e:
            print(f"[WARN] Failed to send password reset notification: {e}")
    
    def notify_new_device_login(
        self,
        user_id: str,
        device_info: str,
        location: str = "Unknown"
    ):
        """Send new device login notification."""
        
        template_vars = {
            "device_info": device_info,
            "location": location
        }
        
        try:
            self._send_triple_delivery(user_id, "login_new_device", template_vars, "security")
        except Exception as e:
            print(f"[WARN] Failed to send new device login notification: {e}")

    # ===== SYSTEM INTEGRATIONS =====
    
    def notify_system_maintenance(
        self,
        user_ids: List[str],
        maintenance_message: str
    ):
        """Send system maintenance notifications."""
        
        template_vars = {
            "maintenance_message": maintenance_message
        }
        
        for user_id in user_ids:
            try:
                self._send_triple_delivery(user_id, "system_maintenance", template_vars, "system")
            except Exception as e:
                print(f"[WARN] Failed to send maintenance notification to {user_id}: {e}")


# Create singleton instance
notification_integrator = NotificationIntegrator()