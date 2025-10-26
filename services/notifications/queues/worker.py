"""Celery worker convenience helpers."""

from __future__ import annotations

from typing import List, Optional

from services.notifications.celery_app import run_worker as _run_celery_worker


def run_worker(argv: Optional[List[str]] = None) -> None:
    """Launch the Celery worker for notification tasks."""

    _run_celery_worker(argv)