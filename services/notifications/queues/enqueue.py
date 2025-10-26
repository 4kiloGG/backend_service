"""Helpers to enqueue notification jobs via Celery."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from services.notifications.tasks import dispatch_notification_batch


def enqueue_notification_batch(
    rendered: Dict[str, Any],
    recipients: List[str],
    channels: List[str],
    admin_override: bool = False,
    meta: Optional[Dict[str, Any]] = None,
) -> str:
    """Enqueue an asynchronous Celery task for the notification batch."""

    payload = {
        "rendered": rendered,
        "recipients": recipients,
        "channels": channels,
        "admin_override": admin_override,
        "meta": meta or {},
    }

    async_result = dispatch_notification_batch.apply_async(
        kwargs=payload,
        queue="notifications",
    )
    return async_result.id