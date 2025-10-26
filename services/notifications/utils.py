"""Shared utilities for the notifications package."""

from __future__ import annotations

from datetime import datetime


def iso_now() -> str:
    """Return the current UTC timestamp as ISO string."""
    return datetime.utcnow().isoformat() + "Z"
