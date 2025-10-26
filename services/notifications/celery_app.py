"""Celery application factory and helpers for notification tasks."""

from __future__ import annotations

import ssl
from typing import List, Optional

from celery import Celery

from core.config import get_settings

_celery_app: Optional[Celery] = None


def _build_celery_app() -> Celery:
    """Instantiate a Celery app configured from settings with safe fallbacks."""

    settings = get_settings()
    broker_url = settings.effective_celery_broker or "memory://"
    result_backend = settings.effective_celery_backend or "cache+memory://"

    app = Celery("notifications", broker=broker_url, backend=result_backend)

    broker_use_ssl: bool | dict[str, object] = False
    backend_use_ssl: bool | dict[str, object] = False
    if broker_url.startswith("rediss://"):
        broker_use_ssl = {"ssl_cert_reqs": ssl.CERT_NONE}
    if result_backend.startswith("rediss://"):
        backend_use_ssl = {"ssl_cert_reqs": ssl.CERT_NONE}

    app.conf.update(
        task_default_queue="notifications",
        task_default_exchange="notifications",
        task_default_routing_key="notifications",
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        enable_utc=True,
        timezone="UTC",
        broker_use_ssl=broker_use_ssl,
        redis_backend_use_ssl=backend_use_ssl,
        broker_connection_retry_on_startup=True,
        broker_connection_max_retries=None,
        broker_pool_limit=1,
        broker_transport_options={
            "visibility_timeout": 60 * 60,
            "socket_keepalive": True,
            "socket_timeout": 30,
            "retry_on_timeout": True,
        },
        redis_socket_timeout=30,
        redis_socket_keepalive=True,
        redis_retry_on_timeout=True,
    )
    app.autodiscover_tasks(["services.notifications"])

    return app


def get_celery_app() -> Celery:
    """Create (or return) the singleton Celery app for notification tasks."""

    global _celery_app
    if _celery_app is None:
        _celery_app = _build_celery_app()
    return _celery_app


def run_worker(argv: Optional[List[str]] = None) -> None:
    """Convenience helper to run a Celery worker for notifications."""

    app = get_celery_app()
    worker_args = ["worker", "--loglevel=info", "-Q", "notifications"]
    if argv:
        worker_args.extend(argv)
    app.worker_main(worker_args)


celery_app = get_celery_app()

__all__ = ["celery_app", "get_celery_app", "run_worker"]
