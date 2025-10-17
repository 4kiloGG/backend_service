"""Notification integrator (facade) moved into `services.notifications` package.

This is largely copied from the previous `services/notification_integrator.py` with
small import adjustments so it lives inside the package.
"""

from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from fastapi import BackgroundTasks

from services.notifications import enqueue  # package-local enqueue helper
from core.metrics import record_event
from services.adapters import push_adapter, in_app_adapter, email_adapter
from schemas.notifications import NOTIFICATION_TEMPLATES
from services.notification_preferences import notification_preferences_service
from schemas.notification_preferences import NotificationType as PrefNotificationType, NotificationChannel


class NotificationRequest:
    def __init__(
        self,
        recipients: List[str],
        template_key: str,
        template_vars: Optional[Dict[str, Any]] = None,
        channels: Optional[List[str]] = None,
        priority: str = "medium",
        admin_override: bool = False,
        delivery_mode: Optional[str] = None,  # 'sync' or 'queued'
        batch_size: int = 100,
        trace_id: Optional[str] = None,
    ):
        self.recipients = recipients
        self.template_key = template_key
        self.template_vars = template_vars or {}
        self.channels = channels
        self.priority = priority
        self.admin_override = admin_override
        self.delivery_mode = delivery_mode
        self.batch_size = batch_size
        self.trace_id = trace_id


class DeliverySummary:
    def __init__(self, overall_status: str, per_recipient: Dict[str, Any], queued_task_id: Optional[str] = None):
        self.overall_status = overall_status
        self.per_recipient = per_recipient
        self.queued_task_id = queued_task_id


class NotificationIntegrator:
    def __init__(self):
        # import here to avoid circular import with services.notifications.enqueue
        from services.notifications.enqueue import enqueue_notification_batch  # type: ignore
        self._enqueue_helper = enqueue_notification_batch

    def _render_template(self, template_key: str, vars: Dict[str, Any]) -> Dict[str, Any]:
        if template_key not in NOTIFICATION_TEMPLATES:
            raise ValueError(f"Unknown template: {template_key}")
        tpl = NOTIFICATION_TEMPLATES[template_key]
        return tpl.render(**vars)

    def _dispatch_batch(self, rendered: Dict[str, Any], recipients: List[str], channels: Optional[List[str]], admin_override: bool) -> Dict[str, Any]:
        # Create in-app notifications first
        results: Dict[str, Any] = {}
        # In-app
        if channels is None or "in_app" in channels:
            # Bulk fetch preferences for in-app channel to avoid per-user DB hits
            try:
                pref_type = None
                if isinstance(rendered.get("type"), str):
                    # map string name to PrefNotificationType where possible
                    str_map = {
                        "account": PrefNotificationType.ACCOUNT_UPDATES,
                        "security": PrefNotificationType.SECURITY_ALERTS,
                        "announcement": PrefNotificationType.ANNOUNCEMENTS,
                        "course": PrefNotificationType.COURSE_UPDATES,
                        "blog": PrefNotificationType.BLOG_COMMENTS,
                        "event": PrefNotificationType.EVENT_REMINDERS,
                    }
                    pref_type = str_map.get(rendered.get("type"))

                preference_map = None
                if pref_type:
                    prefs = notification_preferences_service.get_preferences_for_users(recipients, pref_type)
                    # Convert to user_id -> bool for in_app
                    preference_map = {uid: pref.in_app_enabled for uid, pref in prefs.items()}
            except Exception:
                preference_map = None

            in_res = in_app_adapter.send_in_app(recipients, template_name=None, template_vars=rendered, preference_map=preference_map, admin_override=admin_override)
            # adapter returns dict per-user
            for uid, r in in_res.items():
                results.setdefault(uid, {})["in_app"] = r

        # Push
        if channels is None or "push" in channels:
            # Bulk fetch preferences for push channel
            try:
                pref_type = None
                if isinstance(rendered.get("type"), str):
                    str_map = {
                        "account": PrefNotificationType.ACCOUNT_UPDATES,
                        "security": PrefNotificationType.SECURITY_ALERTS,
                        "announcement": PrefNotificationType.ANNOUNCEMENTS,
                        "course": PrefNotificationType.COURSE_UPDATES,
                        "blog": PrefNotificationType.BLOG_COMMENTS,
                        "event": PrefNotificationType.EVENT_REMINDERS,
                    }
                    pref_type = str_map.get(rendered.get("type"))

                push_pref_map = None
                if pref_type:
                    prefs = notification_preferences_service.get_preferences_for_users(recipients, pref_type)
                    push_pref_map = {uid: pref.push_enabled for uid, pref in prefs.items()}
            except Exception:
                push_pref_map = None

            push_res = push_adapter.send_push(recipients, title=rendered.get("title"), body=rendered.get("message"), data={"template": rendered}, action_url=rendered.get("action_url"), notification_type=rendered.get("type"), admin_override=admin_override, preference_map=push_pref_map)
            for uid, r in push_res.items():
                results.setdefault(uid, {})["push"] = r

        # Email: best-effort; here we will attempt to fetch emails via Supabase per-recipient (left to adapter in future)
        if channels is None or "email" in channels:
            # For now, we expect callers to provide recipient emails if they want email sends.
            # We'll skip implementing email per-user lookup to keep change small.
            pass

        record_event("notification_batch_dispatched")
        return results

    def _process_queued(self, rendered: Dict[str, Any], recipients: List[str], channels: Optional[List[str]], admin_override: bool):
        # Attempt to enqueue batches to an external worker via RQ. If RQ isn't available,
        # fall back to synchronous processing.
        batches = [recipients[i:i + 100] for i in range(0, len(recipients), 100)]
        full_results: Dict[str, Any] = {}
        for batch in batches:
            try:
                job_id = self._enqueue_helper(rendered, batch, channels or [], admin_override)
                # Mark as queued in results so callers know each recipient was queued.
                for uid in batch:
                    full_results[uid] = {"queued": True, "job_id": job_id}
            except Exception:
                # Fallback to synchronous dispatch if enqueue fails
                res = self._dispatch_batch(rendered, batch, channels, admin_override)
                full_results.update(res)

        return full_results

    def deliver_notifications(self, req: NotificationRequest, background_tasks: Optional[BackgroundTasks] = None) -> DeliverySummary:
        """Main facade entrypoint. If `background_tasks` is provided and recipient count is large,
        the work will be enqueued to BackgroundTasks and a queued response returned.
        """
        rendered = self._render_template(req.template_key, req.template_vars)

        # Choose channels: if not provided, choose all
        channels = req.channels

        # Decide queued vs sync
        if req.delivery_mode == "queued" or len(req.recipients) > req.batch_size:
            if background_tasks is not None:
                background_tasks.add_task(self._process_queued, rendered, req.recipients, channels, req.admin_override)
                return DeliverySummary(overall_status="queued", per_recipient={}, queued_task_id=None)
            else:
                # Process inline but batched
                results = self._process_queued(rendered, req.recipients, channels, req.admin_override)
                return DeliverySummary(overall_status="completed", per_recipient=results)

        # Small recipient set -> sync fast path
        results = self._dispatch_batch(rendered, req.recipients, channels, req.admin_override)
        return DeliverySummary(overall_status="completed", per_recipient=results)


# Create singleton instance
notification_integrator = NotificationIntegrator()
