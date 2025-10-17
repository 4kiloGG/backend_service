"""Notification service package.

Exports helper functions to enqueue and run RQ workers for notification batch processing.
"""

from .enqueue import enqueue_notification_batch


def run_worker():
	"""Lazy import and run the notifications worker.

	Importing the worker at package import time caused circular import errors in
	some call sites. Import inside this helper to avoid that.
	"""
	from .worker import run_worker as _run  # local import to avoid cycles
	return _run()


__all__ = ["enqueue_notification_batch", "run_worker"]