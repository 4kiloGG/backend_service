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


__all__ = ["dispatch_notification_batch"]
