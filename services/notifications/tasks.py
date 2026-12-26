"""Celery task definitions for the notification service."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from celery import shared_task

from services.notifications.orchestrator import notification_orchestrator


@shared_task(
    bind=True,
    name="services.notifications.dispatch_notification_batch",
    autoretry_for=(Exception,),
    retry_backoff=5,
    retry_backoff_max=300,
    retry_jitter=True,
    retry_kwargs={"max_retries": 5},
)
def dispatch_notification_batch(
    self,
    *,
    rendered: Dict[str, Any],
    recipients: List[str],
    channels: List[str],
    admin_override: bool = False,
    meta: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Process a notification batch asynchronously via Celery."""

    results = notification_orchestrator.dispatch_batch(
        rendered,
        recipients,
        channels,
        admin_override,
    )
    return {
        "status": "processed",
        "result_count": len(results),
        "results": results,
        "meta": meta or {},
    }


@shared_task(name="services.course_runs.complete_expired_course_runs")
def complete_expired_course_runs() -> Dict[str, Any]:
    """Auto-complete course runs whose effective end date has passed (Q32)."""
    from services.course_runs import complete_expired_runs

    res = complete_expired_runs()
    return res.model_dump()


@shared_task(name="services.reports.run_scheduled_reports")
def run_scheduled_reports() -> Dict[str, Any]:
    """Execute due scheduled report templates and archive immutable snapshots (Q36)."""
    from services.reports.service import run_scheduled_reports as _run_scheduled

    res = _run_scheduled()
    return res.model_dump()


@shared_task(name="services.events.send_due_event_reminders")
def send_due_event_reminders() -> Dict[str, Any]:
    """Dispatch scheduled event reminders whose trigger time has passed (Q-d)."""
    from services.events import send_due_event_reminders as _send_due

    res = _send_due()
    return res.model_dump()


__all__ = [
    "dispatch_notification_batch",
    "complete_expired_course_runs",
    "run_scheduled_reports",
    "send_due_event_reminders",
]
