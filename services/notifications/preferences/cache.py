"""Optional caching helpers for notification preferences."""

from __future__ import annotations

from typing import Dict, Tuple

_cache: Dict[Tuple[str, str], bool] = {}


def set_cached(user_id: str, notification_type: str, channel: str, value: bool) -> None:
    _cache[(user_id, f"{notification_type}:{channel}")] = value


def get_cached(user_id: str, notification_type: str, channel: str) -> bool | None:
    return _cache.get((user_id, f"{notification_type}:{channel}"))


def clear() -> None:
    _cache.clear()