"""The one place services read the current time from.

Call ``clock.now()`` through the module (``from core import clock``), never
``from core.clock import now``, so tests can move time by patching ``core.clock.now``.
"""

from datetime import datetime, timezone


def now() -> datetime:
    """The current time, timezone-aware, in UTC."""
    return datetime.now(timezone.utc)
