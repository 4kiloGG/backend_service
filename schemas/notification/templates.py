"""Template definitions for notifications."""

from __future__ import annotations

from typing import Any, Dict

from pydantic import BaseModel

from .enums import NotificationPriority, NotificationType
from .preferences import NotificationPreferenceType


class NotificationTemplate(BaseModel):
    type: NotificationType
    title: str
    message: str
    priority: NotificationPriority = NotificationPriority.MEDIUM
    action_url: str | None = None
    # The setting that turns this on or off, when it isn't the one for ``type``.
    preference: NotificationPreferenceType | None = None

    def render(self, **kwargs: Any) -> Dict[str, Any]:
        return {
            "type": self.type,
            "title": self.title.format(**kwargs),
            "message": self.message.format(**kwargs),
            "priority": self.priority,
            "action_url": self.action_url.format(**kwargs) if self.action_url else None,
        }


NOTIFICATION_TEMPLATES: Dict[str, NotificationTemplate] = {
    "account_approved": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="🎉 Account Approved!",
        message="Welcome to Gibi Gubae, {first_name}! Your account has been approved and you can now access all features.",
        priority=NotificationPriority.HIGH,
        action_url="/(main)",
    ),
    "account_rejected": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="Account Registration Update",
        message="Unfortunately, your account registration was not approved. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/(auth)/login",
    ),
    "account_suspended": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="⚠️ Account Suspended",
        message="Your account has been temporarily suspended. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/support",
    ),
    "account_reactivated": NotificationTemplate(
        type=NotificationType.ACCOUNT,
        title="✅ Account Reactivated",
        message="Good news! Your account has been reactivated and you can now log in.",
        priority=NotificationPriority.HIGH,
        action_url="/(main)",
    ),
    "new_announcement": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📢 New Announcement",
        message="A new announcement has been posted: {title}",
        priority=NotificationPriority.MEDIUM,
        action_url="/announcements/{announcement_id}",
    ),
    "urgent_announcement": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="🚨 Urgent Announcement",
        message="URGENT: {title} - {preview}",
        priority=NotificationPriority.HIGH,
        action_url="/announcements/{announcement_id}",
    ),
    "blog_post_published": NotificationTemplate(
        type=NotificationType.BLOG,
        title="📝 New Blog Post: {title}",
        message="{preview}",
        priority=NotificationPriority.MEDIUM,
        action_url="/blog/{slug}",
    ),
    "admin_broadcast": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="{title}",
        message="{message}",
        priority=NotificationPriority.MEDIUM,
        action_url="{action_url}",
    ),
    "policy_update": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📋 Policy Update",
        message="Important policy changes have been announced: {title}",
        priority=NotificationPriority.MEDIUM,
        action_url="/announcements/{announcement_id}",
    ),
    "course_update": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📚 Course Update",
        message="There's an update in your {course_name} course: {update_message}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}",
    ),
    "new_assignment": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📝 New Assignment",
        message="New assignment posted in {course_name}: {assignment_title}. Due: {due_date}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}/assignments/{assignment_id}",
    ),
    "assignment_graded": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📊 Assignment Graded",
        message="Your assignment '{assignment_title}' has been graded. Score: {score}",
        priority=NotificationPriority.MEDIUM,
        action_url="/courses/{course_id}/grades",
    ),
    "course_schedule_change": NotificationTemplate(
        type=NotificationType.COURSE,
        title="📅 Schedule Change",
        message="Schedule update for {course_name}: {change_details}",
        priority=NotificationPriority.HIGH,
        action_url="/courses/{course_id}",
    ),
    "course_registration_request": NotificationTemplate(
        type=NotificationType.COURSE,
        title="Course Registration Request: {course_title}",
        message="You have been invited to register for {course_title} ({run_label}). Open the app to accept or decline.",
        priority=NotificationPriority.HIGH,
        action_url="/(main)/hub/course-invitations",
    ),
    "exam_reminder": NotificationTemplate(
        type=NotificationType.COURSE,
        title="⏰ Exam Reminder",
        message="Reminder: {exam_name} exam is scheduled for {exam_date} in {course_name}",
        priority=NotificationPriority.HIGH,
        action_url="/courses/{course_id}/exams",
    ),
    "blog_comment": NotificationTemplate(
        type=NotificationType.BLOG_COMMENT,
        title="💬 New Comment",
        message="{commenter_name} commented on your blog post '{post_title}': {comment_preview}",
        priority=NotificationPriority.LOW,
        action_url="/blog/{slug}#comment-{comment_id}",
    ),
    "blog_reply": NotificationTemplate(
        type=NotificationType.BLOG_COMMENT,
        title="💬 Comment Reply",
        message="{replier_name} replied to your comment on '{post_title}': {reply_preview}",
        priority=NotificationPriority.LOW,
        action_url="/blog/{slug}#comment-{comment_id}",
    ),
    "forum_comment": NotificationTemplate(
        type=NotificationType.FORUM_COMMENT,
        title="🗨️ New Forum Comment",
        message="{commenter_name} commented on '{topic_title}': {comment_preview}",
        priority=NotificationPriority.LOW,
        action_url="/forum/{topic_id}#comment-{comment_id}",
    ),
    "forum_reply": NotificationTemplate(
        type=NotificationType.FORUM_COMMENT,
        title="📝 Forum Reply",
        message="{replier_name} replied to your forum comment: {reply_preview}",
        priority=NotificationPriority.LOW,
        action_url="/forum/{topic_id}#reply-{reply_id}",
    ),
    "event_reminder": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="📅 Event Reminder",
        message="Reminder: '{event_title}' is happening {time_until}. Location: {location}",
        priority=NotificationPriority.MEDIUM,
        action_url="/events/{event_id}",
        preference=NotificationPreferenceType.EVENT_REMINDERS,
    ),
    "event_cancelled": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="❌ Event Cancelled",
        message="The event '{event_title}' scheduled for {event_date} has been cancelled. {reason}",
        priority=NotificationPriority.HIGH,
        action_url="/events",
        preference=NotificationPreferenceType.EVENT_REMINDERS,
    ),
    "event_registration_confirmed": NotificationTemplate(
        type=NotificationType.ANNOUNCEMENT,
        title="✅ Event Registration Confirmed",
        message="Your registration for '{event_title}' is confirmed! Event date: {event_date}",
        priority=NotificationPriority.MEDIUM,
        action_url="/events/{event_id}",
        preference=NotificationPreferenceType.EVENT_REMINDERS,
    ),
    "security_alert": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔒 Security Alert",
        message="There was a security-related activity on your account: {activity}",
        priority=NotificationPriority.HIGH,
        action_url="/profile/security",
    ),
    "password_reset": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔑 Password Reset",
        message="A password reset was requested for your account. If this wasn't you, please contact support.",
        priority=NotificationPriority.HIGH,
        action_url="/profile/security",
    ),
    "login_new_device": NotificationTemplate(
        type=NotificationType.SECURITY,
        title="🔐 New Device Login",
        message="Your account was accessed from a new device: {device_info}. Location: {location}",
        priority=NotificationPriority.MEDIUM,
        action_url="/profile/security",
    ),
    "system_maintenance": NotificationTemplate(
        type=NotificationType.SYSTEM,
        title="🔧 System Maintenance",
        message="Scheduled maintenance: {maintenance_message}",
        priority=NotificationPriority.LOW,
        action_url=None,
    ),
    "system_update": NotificationTemplate(
        type=NotificationType.SYSTEM,
        title="🆕 System Update",
        message="New features and improvements are now available: {update_summary}",
        priority=NotificationPriority.LOW,
        action_url="/updates",
    ),
}
