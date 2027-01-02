"""Attendance counts from the day a student started (Q44).

A class counts when its check-in was still open at the time the student registered in the run, and an
event when it began after the account was created. Whatever the student attended always counts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional, Set


def parse_dt(value: Any) -> Optional[datetime]:
    if not isinstance(value, datetime):
        text = str(value or "").strip()
        if not text:
            return None
        try:
            value = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def started_by(start: Any, when: datetime) -> bool:
    """Whether the student had started at `when`. An unknown start means they always had."""
    started = parse_dt(start)
    return started is None or started <= when


def counted_weeks(held: Mapping[int, datetime], registered_at: Any) -> Set[int]:
    """The held weeks (number -> when check-in last closed) that count for a student."""
    return {number for number, closed_at in held.items() if started_by(registered_at, closed_at)}


def add_held(into: Dict[int, datetime], more: Mapping[int, datetime]) -> None:
    """Merge another offering's held weeks: a week closes when its last offering closes."""
    for number, closed_at in more.items():
        into[number] = max(closed_at, into.get(number, closed_at))
