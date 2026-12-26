"""Who receives a notification meant for everyone, read past PostgREST's 1,000-row cap."""

from __future__ import annotations

from typing import Any, Callable, List

from core.supabase.paging import read_all


def active_user_ids(sb, narrow: Callable[[Any], Any] = lambda query: query) -> List[str]:
    """Sign-in ids of every active account; ``narrow`` adds filters such as a role."""
    rows = read_all(lambda: narrow(sb.table("students").select("user_id").eq("account_verified", "active")))
    return [row["user_id"] for row in rows if row.get("user_id")]
