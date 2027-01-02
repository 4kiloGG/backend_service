"""Author names for posts and comments, which store only the author's user id."""

from __future__ import annotations

from typing import Dict, List, TypeVar

from pydantic import BaseModel

from core.supabase.paging import read_all_in

Item = TypeVar("Item", bound=BaseModel)


def add_author_names(sb, items: List[Item]) -> List[Item]:
    """Fill ``author_name`` from ``author_user_id`` with one query. Stays None for an account that is gone."""
    user_ids = sorted({item.author_user_id for item in items})
    if not user_ids:
        return items
    rows = read_all_in(lambda: sb.table("students").select("id,user_id,first_name,last_name"), "user_id", user_ids)
    names: Dict[str, str] = {
        str(r["user_id"]): f"{(r.get('first_name') or '').strip()} {(r.get('last_name') or '').strip()}".strip() for r in rows
    }
    for item in items:
        item.author_name = names.get(item.author_user_id) or None
    return items
