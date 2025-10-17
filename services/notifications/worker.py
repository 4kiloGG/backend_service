import json
import os
from typing import Dict, Any
from redis import Redis
from rq import Worker, Queue, connections
from core.config import get_settings

from services.notifications.integrator import notification_integrator


def process_notification_batch(payload_json: str) -> Dict[str, Any]:
    """RQ job entrypoint that processes a single notification batch.

    Payload is a JSON string containing rendered, recipients, channels, admin_override.
    """
    payload = json.loads(payload_json)
    rendered = payload.get("rendered")
    recipients = payload.get("recipients")
    channels = payload.get("channels")
    admin_override = payload.get("admin_override", False)

    # Use existing dispatch for a single batch (notification_integrator splits further if needed)
    result = notification_integrator._dispatch_batch(rendered, recipients, channels, admin_override)
    return {"status": "processed", "result_count": len(result)}


def run_worker():
    """Run an RQ worker for the notifications queue (used for local/dev and Render workers).

    Requires UPSTASH_REDIS_URL or REDIS_URL in environment.
    """
    settings = get_settings()
    redis_url = settings.effective_redis_url
    if not redis_url:
        if settings.upstash_redis_rest_url and settings.upstash_redis_rest_token:
            raise RuntimeError("UPSTASH_REDIS_REST_URL/TOKEN are set but no redis-compatible URL available. Set UPSTASH_REDIS_URL or REDIS_URL to run worker.")
        raise RuntimeError("UPSTASH_REDIS_URL or REDIS_URL must be set to run worker")

    redis_conn = Redis.from_url(redis_url)
    with connections(redis_conn):
        q = Queue("notifications")
        worker = Worker([q])
        worker.work()
