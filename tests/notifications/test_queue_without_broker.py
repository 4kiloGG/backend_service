"""Without a Celery broker (no worker in production), large deliveries are sent inline, not lost."""

from __future__ import annotations

import pytest

import services.notifications.orchestrator as orchestrator
import services.notifications.queues.enqueue as enqueue
from core.config import get_settings


@pytest.fixture
def no_broker(monkeypatch):
    for name in ("CELERY_BROKER_URL", "REDIS_URL", "UPSTASH_REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_queued_delivery_is_sent_inline_without_a_broker(no_broker, monkeypatch):
    sent, enqueued = [], []
    monkeypatch.setattr(enqueue, "enqueue_notification_batch", lambda *a, **k: enqueued.append(a) or "job")
    monkeypatch.setattr(
        orchestrator.NotificationOrchestrator, "dispatch_batch",
        lambda self, payload, recipients, channels=None, admin_override=False:
            sent.extend(recipients) or {uid: {"push": {"success": True}} for uid in recipients},
    )
    recipients = [f"u-{i}" for i in range(250)]

    per_recipient, job_id = orchestrator.notification_orchestrator._process_queued(
        {"title": "t", "message": "m"}, recipients, ["push"], False,
    )

    assert enqueued == []
    assert sorted(sent) == sorted(recipients)
    assert job_id is None
    assert per_recipient["u-0"]["push"]["success"] is True
