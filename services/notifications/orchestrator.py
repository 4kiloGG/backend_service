"""High-level orchestration for notification delivery and queueing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional

from fastapi import BackgroundTasks

import logging
logger = logging.getLogger("notifications.orchestrator")
from core.config import get_settings
from core.metrics import record_event
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all_in
from schemas.notification import (
    NOTIFICATION_TEMPLATES,
    NotificationChannel,
    NotificationPreferenceType,
    NotificationPriority,
    NotificationType,
)

from services.notifications.channels import in_app as in_app_channel
from services.notifications.channels.push_expo import expo_push_service
from services.notifications.preferences.service import notification_preferences_service
from utils.email import email_service


DEFAULT_CHANNELS = ["in_app", "push"]
SUPPORTED_CHANNELS = {"in_app", "push", "email"}
QUEUE_BATCH_SIZE = 100

PREFERENCE_MAPPING = {
    "account": NotificationPreferenceType.ACCOUNT_UPDATES,
    "announcement": NotificationPreferenceType.ANNOUNCEMENTS,
    "blog": NotificationPreferenceType.BLOG_UPDATES,
    "course": NotificationPreferenceType.COURSE_UPDATES,
    "security": NotificationPreferenceType.SECURITY_ALERTS,
    "blog_comment": NotificationPreferenceType.BLOG_COMMENTS,
    "forum_comment": NotificationPreferenceType.FORUM_COMMENTS,
    "event": NotificationPreferenceType.EVENT_REMINDERS,
    # SYSTEM notifications intentionally omit explicit preference gates
}


@dataclass(slots=True)
class NotificationRequest:
    """Payload describing a notification delivery job."""

    recipients: List[str]
    template_key: str
    template_vars: Dict[str, Any] = field(default_factory=dict)
    channels: Optional[List[str]] = None
    priority: str = "medium"
    admin_override: bool = False
    delivery_mode: Optional[str] = None  # "queued" or None
    batch_size: int = 100
    trace_id: Optional[str] = None


@dataclass(slots=True)
class DeliverySummary:
    """Result payload returned to callers after attempting delivery."""

    overall_status: str
    per_recipient: Dict[str, Any]
    queued_task_id: Optional[str] = None


class NotificationOrchestrator:
    """Coordinates notification delivery flows across channels and queues."""

    def __init__(self) -> None:
        self._auth_email_fallback_enabled = True
        self._email_logger = logging.getLogger("notifications.email")

    def deliver(
        self,
        request: NotificationRequest,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> DeliverySummary:
        if not request.recipients:
            return DeliverySummary("skipped", {}, None)

        channels = self._normalize_channels(request.channels)
        rendered = self._render_template(request.template_key, request.template_vars)

        if request.priority:
            try:
                rendered["priority"] = NotificationPriority(request.priority)
            except ValueError:
                rendered["priority"] = request.priority

        template_action_url = request.template_vars.get("action_url")
        if template_action_url is not None:
            rendered["action_url"] = template_action_url or None

        rendered.setdefault("metadata", {})
        if request.trace_id:
            rendered["metadata"]["trace_id"] = request.trace_id
        if request.template_vars:
            rendered["metadata"].setdefault("template_vars", dict(request.template_vars))

        should_queue = request.delivery_mode == "queued" or len(request.recipients) > request.batch_size

        if should_queue:
            serialized = self._serialize_rendered(rendered)

            if background_tasks is not None:
                background_tasks.add_task(
                    self._background_process,
                    serialized,
                    request.recipients,
                    channels,
                    request.admin_override,
                )
                record_event(
                    "notifications_queued_background_task",
                    {"recipient_count": len(request.recipients)},
                )
                return DeliverySummary("queued", {}, None)

            per_recipient, job_id = self._process_queued(
                serialized,
                request.recipients,
                channels,
                request.admin_override,
            )
            status = "queued" if job_id else "completed"
            return DeliverySummary(status, per_recipient, job_id)

        per_recipient = self.dispatch_batch(rendered, request.recipients, channels, request.admin_override)
        return DeliverySummary("completed", per_recipient, None)

    def dispatch_batch(
        self,
        rendered_payload: Dict[str, Any],
        recipients: List[str],
        channels: Optional[List[str]] = None,
        admin_override: bool = False,
    ) -> Dict[str, Any]:
        normalized_payload = self._normalize_rendered(rendered_payload)
        normalized_channels = self._normalize_channels(channels)
        safe_recipients = [uid for uid in recipients if uid]

        if not safe_recipients:
            return {}

        template = NOTIFICATION_TEMPLATES.get(normalized_payload.get("template_key"))
        preference_type = (template and template.preference) or self._map_preference_type(normalized_payload.get("type"))
        preference_maps = self._build_preference_maps(safe_recipients, preference_type)

        results: Dict[str, Dict[str, Any]] = {uid: {} for uid in safe_recipients}

        if "in_app" in normalized_channels:
            in_app_results = in_app_channel.send(
                safe_recipients,
                normalized_payload,
                admin_override=admin_override,
                preference_map=preference_maps.get(NotificationChannel.IN_APP),
            )
            for uid, res in in_app_results.items():
                results.setdefault(uid, {})["in_app"] = res

        if "push" in normalized_channels:
            push_results = self._send_push_notifications(
                safe_recipients,
                normalized_payload,
                admin_override,
                preference_maps.get(NotificationChannel.PUSH),
            )
            for uid, res in push_results.items():
                results.setdefault(uid, {})["push"] = res

        if "email" in normalized_channels:
            email_results = self._send_email_notifications(
                safe_recipients,
                normalized_payload,
                admin_override,
                preference_maps.get(NotificationChannel.EMAIL),
            )
            for uid, res in email_results.items():
                results.setdefault(uid, {})["email"] = res

        record_event(
            "notification_batch_dispatched",
            {
                "recipient_count": len(safe_recipients),
                "channels": normalized_channels,
                "template_key": normalized_payload.get("template_key"),
            },
        )

        return results

    def queue_batch(
        self,
        rendered_payload: Dict[str, Any],
        recipients: List[str],
        channels: Optional[List[str]] = None,
        admin_override: bool = False,
    ) -> Dict[str, Any]:
        serialized = self._serialize_rendered(self._normalize_rendered(rendered_payload))
        per_recipient, job_id = self._process_queued(serialized, recipients, channels, admin_override)
        status = "queued" if job_id else "completed"
        return {
            "status": status,
            "job_id": job_id,
            "results": per_recipient,
        }

    # ------------------------------------------------------------------
    # High-level domain helpers

    def notify_event_reminder(
        self,
        user_ids: List[str],
        event_id: str,
        event_title: str,
        time_until: str,
        location: Optional[str],
        *,
        admin_override: bool = False,
        delivery_mode: Optional[str] = None,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=user_ids,
            template_key="event_reminder",
            template_vars={
                "event_id": event_id,
                "event_title": event_title,
                "time_until": time_until,
                "location_line": f" Location: {location}" if location else "",
            },
            channels=["in_app", "push", "email"],
            admin_override=admin_override,
            delivery_mode=delivery_mode,
            batch_size=QUEUE_BATCH_SIZE,
        )
        return self.deliver(request, background_tasks=background_tasks)

    def notify_new_announcement(
        self,
        user_ids: List[str],
        announcement_id: str,
        title: str,
        preview: str,
        *,
        urgent: bool = False,
        admin_override: bool = False,
        delivery_mode: Optional[str] = None,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> DeliverySummary:
        template_key = "urgent_announcement" if urgent else "new_announcement"
        request = NotificationRequest(
            recipients=user_ids,
            template_key=template_key,
            template_vars={
                "announcement_id": announcement_id,
                "title": title,
                "preview": preview,
            },
            channels=["in_app", "push", "email"],
            admin_override=admin_override,
            delivery_mode=delivery_mode,
            batch_size=QUEUE_BATCH_SIZE,
        )
        return self.deliver(request, background_tasks=background_tasks)

    def notify_blog_post_published(
        self,
        user_ids: List[str],
        post_id: str,
        title: str,
        preview: str,
        slug: str,
        *,
        admin_override: bool = False,
        delivery_mode: Optional[str] = None,
        background_tasks: Optional[BackgroundTasks] = None,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=user_ids,
            template_key="blog_post_published",
            template_vars={
                "post_id": post_id,
                "title": title,
                "preview": preview,
                "slug": slug,
            },
            channels=["in_app", "push", "email"],
            admin_override=admin_override,
            delivery_mode=delivery_mode,
            batch_size=QUEUE_BATCH_SIZE,
        )
        return self.deliver(request, background_tasks=background_tasks)

    def notify_new_assignment(
        self,
        user_ids: List[str],
        course_id: str,
        course_name: str,
        assignment_id: str,
        assignment_title: str,
        due_date: str,
        *,
        admin_override: bool = False,
        delivery_mode: Optional[str] = None,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=user_ids,
            template_key="new_assignment",
            template_vars={
                "course_id": course_id,
                "course_name": course_name,
                "assignment_id": assignment_id,
                "assignment_title": assignment_title,
                "due_date": due_date,
            },
            channels=["in_app", "push"],
            admin_override=admin_override,
            delivery_mode=delivery_mode,
            batch_size=QUEUE_BATCH_SIZE,
        )
        return self.deliver(request)

    def notify_assignment_graded(
        self,
        user_id: str,
        course_id: str,
        assignment_title: str,
        score: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[user_id],
            template_key="assignment_graded",
            template_vars={
                "course_id": course_id,
                "assignment_title": assignment_title,
                "score": score,
            },
            channels=["in_app", "email"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_blog_comment_reply(
        self,
        comment_author_id: str,
        replier_name: str,
        post_slug: str,
        post_title: str,
        comment_id: str,
        reply_preview: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[comment_author_id],
            template_key="blog_reply",
            template_vars={
                "slug": post_slug,
                "post_title": post_title,
                "comment_id": comment_id,
                "replier_name": replier_name,
                "reply_preview": reply_preview,
            },
            channels=["in_app", "email"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_forum_comment(
        self,
        post_author_id: str,
        commenter_name: str,
        topic_id: str,
        topic_title: str,
        comment_id: str,
        comment_preview: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[post_author_id],
            template_key="forum_comment",
            template_vars={
                "topic_id": topic_id,
                "topic_title": topic_title,
                "comment_id": comment_id,
                "commenter_name": commenter_name,
                "comment_preview": comment_preview,
            },
            channels=["in_app", "email"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_forum_reply(
        self,
        comment_author_id: str,
        replier_name: str,
        topic_id: str,
        reply_id: str,
        reply_preview: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[comment_author_id],
            template_key="forum_reply",
            template_vars={
                "topic_id": topic_id,
                "reply_id": reply_id,
                "replier_name": replier_name,
                "reply_preview": reply_preview,
            },
            channels=["in_app", "email"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_blog_comment(
        self,
        post_author_id: str,
        commenter_name: str,
        post_slug: str,
        post_title: str,
        comment_id: str,
        comment_preview: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[post_author_id],
            template_key="blog_comment",
            template_vars={
                "slug": post_slug,
                "post_title": post_title,
                "comment_id": comment_id,
                "commenter_name": commenter_name,
                "comment_preview": comment_preview,
            },
            channels=["in_app", "email"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_password_reset(
        self,
        user_id: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[user_id],
            template_key="password_reset",
            template_vars={},
            channels=["in_app", "push"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    def notify_new_device_login(
        self,
        user_id: str,
        device_info: str,
        location: str,
        *,
        admin_override: bool = False,
    ) -> DeliverySummary:
        request = NotificationRequest(
            recipients=[user_id],
            template_key="login_new_device",
            template_vars={
                "device_info": device_info,
                "location": location,
            },
            channels=["in_app", "push"],
            admin_override=admin_override,
            batch_size=1,
        )
        return self.deliver(request)

    # Additional helper wrappers can be expanded as the application integrates.

    # ------------------------------------------------------------------
    # Internal helpers

    def _background_process(
        self,
        serialized_payload: Dict[str, Any],
        recipients: List[str],
        channels: List[str],
        admin_override: bool,
    ) -> None:
        self._process_queued(serialized_payload, recipients, channels, admin_override)

    def _process_queued(
        self,
        serialized_payload: Dict[str, Any],
        recipients: List[str],
        channels: Optional[List[str]],
        admin_override: bool,
    ) -> tuple[Dict[str, Any], Optional[str]]:
        normalized_channels = self._normalize_channels(channels)
        per_recipient: Dict[str, Any] = {}
        last_job_id: Optional[str] = None

        if not get_settings().effective_celery_broker:
            # No broker means no worker (production runs without Celery): Celery would fall back
            # to an in-memory queue that nothing reads, so send each batch now instead.
            payload = self._normalize_rendered(serialized_payload)
            for chunk in self._chunk(recipients, QUEUE_BATCH_SIZE):
                per_recipient.update(
                    self.dispatch_batch(payload, list(chunk), normalized_channels, admin_override)
                )
            return per_recipient, None

        from services.notifications.queues.enqueue import enqueue_notification_batch

        for index, chunk in enumerate(self._chunk(recipients, QUEUE_BATCH_SIZE)):
            if not chunk:
                continue
            try:
                job_id = enqueue_notification_batch(
                    serialized_payload,
                    list(chunk),
                    normalized_channels,
                    admin_override,
                )
                record_event(
                    "notification_batch_enqueued",
                    {
                        "batch_index": index,
                        "recipient_count": len(chunk),
                        "channels": normalized_channels,
                        "template_key": serialized_payload.get("template_key"),
                    },
                )
                for uid in chunk:
                    per_recipient[uid] = {
                        "queued": True,
                        "job_id": job_id,
                        "batch_index": index,
                    }
                last_job_id = job_id
            except Exception as exc:  # pragma: no cover - queue fallback
                fallback_payload = self._normalize_rendered(serialized_payload)
                fallback_results = self.dispatch_batch(
                    fallback_payload,
                    list(chunk),
                    normalized_channels,
                    admin_override,
                )
                for uid, res in fallback_results.items():
                    per_recipient[uid] = res
                record_event(
                    "notification_batch_enqueue_failed",
                    {
                        "error": str(exc),
                        "batch_index": index,
                        "fallback_count": len(chunk),
                    },
                )
        return per_recipient, last_job_id

    def _render_template(self, template_key: str, template_vars: Dict[str, Any]) -> Dict[str, Any]:
        template = NOTIFICATION_TEMPLATES.get(template_key)
        if template is None:
            raise ValueError(f"Unknown notification template: {template_key}")

        rendered = template.render(**template_vars)
        rendered.setdefault("priority", NotificationPriority.MEDIUM)
        rendered.setdefault("metadata", {})
        rendered["template_key"] = template_key
        rendered.setdefault("action_url", rendered.get("action_url"))
        return rendered

    def _serialize_rendered(self, rendered: Dict[str, Any]) -> Dict[str, Any]:
        serialized = dict(rendered)
        notification_type = serialized.get("type")
        if isinstance(notification_type, NotificationType):
            serialized["type"] = notification_type.value

        priority = serialized.get("priority")
        if isinstance(priority, NotificationPriority):
            serialized["priority"] = priority.value

        return serialized

    def _normalize_rendered(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        normalized = dict(payload)

        notif_type = normalized.get("type")
        if isinstance(notif_type, str):
            try:
                normalized["type"] = NotificationType(notif_type)
            except ValueError:
                normalized["type"] = notif_type

        priority = normalized.get("priority")
        if isinstance(priority, str):
            try:
                normalized["priority"] = NotificationPriority(priority)
            except ValueError:
                normalized["priority"] = priority

        normalized.setdefault("metadata", {})
        return normalized

    def _normalize_channels(self, channels: Optional[Iterable[str]]) -> List[str]:
        if not channels:
            return list(DEFAULT_CHANNELS)

        normalized = [channel for channel in channels if channel in SUPPORTED_CHANNELS]
        return normalized or list(DEFAULT_CHANNELS)

    def _map_preference_type(self, notification_type: Any) -> Optional[NotificationPreferenceType]:
        if isinstance(notification_type, NotificationType):
            key = notification_type.value
        else:
            key = str(notification_type) if notification_type else None
        if not key:
            return None
        return PREFERENCE_MAPPING.get(key)

    def _build_preference_maps(
        self,
        recipients: List[str],
        preference_type: Optional[NotificationPreferenceType],
    ) -> Dict[NotificationChannel, Dict[str, bool]]:
        if preference_type is None:
            return {}

        preference_map = notification_preferences_service.get_preferences_for_users(
            recipients,
            preference_type,
        )

        channel_maps: Dict[NotificationChannel, Dict[str, bool]] = {
            NotificationChannel.IN_APP: {},
            NotificationChannel.PUSH: {},
            NotificationChannel.EMAIL: {},
        }

        for uid, pref in preference_map.items():
            channel_maps[NotificationChannel.IN_APP][uid] = pref.in_app_enabled
            channel_maps[NotificationChannel.PUSH][uid] = pref.push_enabled
            channel_maps[NotificationChannel.EMAIL][uid] = pref.email_enabled

        return channel_maps

    def _send_push_notifications(
        self,
        recipients: List[str],
        payload: Dict[str, Any],
        admin_override: bool,
        preference_map: Optional[Dict[str, bool]],
    ) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        title = payload.get("title", "")
        message = payload.get("message", "")
        action_url = payload.get("action_url")
        template_key = payload.get("template_key")

        to_send: List[str] = []
        for uid in recipients:
            if (
                not admin_override
                and preference_map is not None
                and preference_map.get(uid) is False
            ):
                results[uid] = {
                    "success": False,
                    "skipped": True,
                    "reason": "preference_disabled",
                }
            else:
                to_send.append(uid)

        if to_send:
            try:
                results.update(
                    expo_push_service.send_push_to_users(
                        to_send,
                        title=title,
                        body=message,
                        action_url=action_url,
                        data={
                            "template_key": template_key,
                            "metadata": payload.get("metadata", {}),
                        },
                    )
                )
            except Exception as exc:
                logger.warning("push delivery failed", exc_info=True)
                for uid in to_send:
                    results[uid] = {"success": False, "error": str(exc)}

        return results

    def _normalize_email_subject(self, payload: Dict[str, Any]) -> str:
        title = payload.get("title")
        if isinstance(title, str) and title.strip():
            return title.strip()

        template_key = payload.get("template_key")
        if isinstance(template_key, str) and template_key:
            return f"Gibi Gubae Notification ({template_key})"
        return "Gibi Gubae Notification"

    def _format_email_body(self, payload: Dict[str, Any], action_url: Optional[str]) -> str:
        message = payload.get("message")
        lines: List[str] = []
        if isinstance(message, str) and message.strip():
            lines.append(message.strip())
        else:
            lines.append("You have a new notification in Gibi Gubae.")

        metadata = payload.get("metadata") or {}
        template_vars = metadata.get("template_vars") if isinstance(metadata, dict) else None
        preview = template_vars.get("preview") if isinstance(template_vars, dict) else None
        if preview and isinstance(preview, str) and preview.strip() and preview.strip() not in lines[0]:
            lines.append("")
            lines.append(preview.strip())

        if action_url:
            lines.append("")
            lines.append(f"View details: {action_url}")

        lines.append("")
        lines.append("Sent by the Gibi Gubae team.")
        return "\n".join(lines)

    def _resolve_action_url(self, action_url: Optional[str]) -> Optional[str]:
        if not action_url or not isinstance(action_url, str):
            return None
        if action_url.startswith("http://") or action_url.startswith("https://"):
            return action_url

        base_url = get_settings().app_base_url
        if base_url:
            return f"{base_url.rstrip('/')}/{action_url.lstrip('/')}"
        return action_url

    def _fetch_user_emails(self, user_ids: List[str]) -> Dict[str, str]:
        unique_ids = [uid for uid in dict.fromkeys(user_ids) if uid]
        if not unique_ids:
            return {}

        email_map: Dict[str, str] = {}

        try:
            rows = read_all_in(
                lambda: get_supabase_client().table("students").select("user_id,email"), "user_id", unique_ids
            )
        except Exception as exc:  # pragma: no cover - database connectivity issues
            print(f"[WARN] Failed to load user emails: {exc}")
            rows = []

        for row in rows:
            user_id = row.get("user_id")
            email = row.get("email")
            if isinstance(user_id, str) and isinstance(email, str) and email:
                email_map[user_id] = email

        missing_ids = [uid for uid in unique_ids if uid not in email_map]
        if missing_ids:
            email_map.update(self._fetch_auth_emails(missing_ids))

        return email_map

    def _fetch_auth_emails(self, user_ids: List[str]) -> Dict[str, str]:
        results: Dict[str, str] = {}
        if not getattr(self, "_auth_email_fallback_enabled", True):
            return results

        client = get_supabase_client()
        admin = getattr(client.auth, "admin", None)
        if admin is None:
            self._auth_email_fallback_enabled = False
            return results

        for uid in user_ids:
            if not uid:
                continue
            try:
                response = admin.get_user_by_id(uid)
            except Exception as exc:  # pragma: no cover - Supabase admin API errors
                if self._auth_email_fallback_enabled:
                    print(f"[WARN] Failed to fetch auth email for {uid}: {exc}")
                self._auth_email_fallback_enabled = False
                break

            user_obj = getattr(response, "user", None) or getattr(response, "data", None) or response
            email = None
            if hasattr(user_obj, "email"):
                email = getattr(user_obj, "email")
            elif isinstance(user_obj, dict):
                email = user_obj.get("email")
            if email:
                results[uid] = email

        return results

    def _send_email_notifications(
        self,
        recipients: List[str],
        payload: Dict[str, Any],
        admin_override: bool,
        preference_map: Optional[Dict[str, bool]],
    ) -> Dict[str, Any]:
        results: Dict[str, Any] = {}
        if not recipients:
            return results

        template_key = payload.get("template_key")
        email_map = self._fetch_user_emails(recipients)
        subject = self._normalize_email_subject(payload)
        action_url = self._resolve_action_url(payload.get("action_url"))
        body = self._format_email_body(payload, action_url)

        success_count = 0
        failure_count = 0
        skipped_pref_count = 0
        missing_email_count = 0

        for uid in recipients:
            if not uid:
                continue

            if (
                not admin_override
                and preference_map is not None
                and preference_map.get(uid) is False
            ):
                results[uid] = {
                    "success": False,
                    "skipped": True,
                    "reason": "preference_disabled",
                }
                skipped_pref_count += 1
                continue

            recipient_email = email_map.get(uid)
            if not recipient_email:
                results[uid] = {
                    "success": False,
                    "skipped": True,
                    "reason": "missing_email",
                }
                missing_email_count += 1
                failure_count += 1
                continue

            try:
                send_success = email_service.send_email(recipient_email, subject, body)
            except Exception as exc:  # pragma: no cover - dependent on SMTP connectivity
                results[uid] = {
                    "success": False,
                    "error": str(exc),
                }
                failure_count += 1
                continue

            if send_success:
                results[uid] = {"success": True}
                success_count += 1
            else:
                results[uid] = {
                    "success": False,
                    "error": "send_failed",
                }
                failure_count += 1

        if success_count or failure_count or skipped_pref_count or missing_email_count:
            # Log a structured line that will show up in your JSON logs
            try:
                self._email_logger.info(
                    "email_delivery_summary",
                    extra={
                        "template_key": template_key,
                        "attempted": len(recipients),
                        "sent": success_count,
                        "failed": failure_count,
                        "skipped_pref": skipped_pref_count,
                        "missing_email": missing_email_count,
                    },
                )
            except Exception:
                logger.warning("could not log the email delivery summary", exc_info=True)

        return results

    def _chunk(self, items: List[str], size: int) -> Iterable[List[str]]:
        for index in range(0, len(items), size):
            yield items[index : index + size]


notification_orchestrator = NotificationOrchestrator()

__all__ = [
    "NotificationOrchestrator",
    "notification_orchestrator",
    "NotificationRequest",
    "DeliverySummary",
]
