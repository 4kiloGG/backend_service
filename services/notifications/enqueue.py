import json
from typing import List, Dict, Any
from redis import Redis
from rq import Queue
from core.config import get_settings

settings = get_settings()
REDIS_URL = settings.effective_redis_url
_redis = None
if REDIS_URL:
    _redis = Redis.from_url(REDIS_URL)
_queue = Queue("notifications", connection=_redis) if _redis else None


def enqueue_notification_batch(rendered: Dict[str, Any], recipients: List[str], channels: List[str], admin_override: bool = False, meta: Dict[str, Any] = None):
    """Enqueue a notification batch job to the notifications queue.

    The job payload includes rendered template and recipient list. Worker will split/process.
    """
    if _queue is None:
        # If REST-only Upstash creds are provided, instruct the developer about the required variable
        if settings.upstash_redis_rest_url and settings.upstash_redis_rest_token:
            raise RuntimeError("Redis / RQ not configured for redis-py. You have UPSTASH_REDIS_REST_URL/TOKEN set — for RQ use UPSTASH_REDIS_URL or REDIS_URL (a redis-compatible URI).")
        raise RuntimeError("Redis / RQ not configured. Set UPSTASH_REDIS_URL or REDIS_URL.")

    payload = {
        "rendered": rendered,
        "recipients": recipients,
        "channels": channels,
        "admin_override": admin_override,
        "meta": meta or {}
    }

    # Enqueue with default retry behavior; worker will handle batch processing
    job = _queue.enqueue("services.notification_service.worker.process_notification_batch", json.dumps(payload), job_timeout=60*10)
    return job.id
