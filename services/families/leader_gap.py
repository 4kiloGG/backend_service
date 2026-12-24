"""Warn the admin when a father or mother leaving would leave their family without that leader."""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from core.supabase.paging import read_all_in

LEADER_ROLES = ("father", "mother")


def leader_gap_warnings(sb, memberships: Iterable[Dict[str, Any]]) -> Dict[str, List[str]]:
    """Map each current membership id to its warnings, e.g. ["family_left_without_father"].

    A leader's departure is only flagged when no other current member of the family holds the same role.
    """
    leaders = [m for m in memberships if m.get("role") in LEADER_ROLES and not m.get("left_at")]
    if not leaders:
        return {}
    family_ids = {str(m["family_id"]) for m in leaders}
    current = read_all_in(
        lambda: sb.table("family_members").select("id,family_id,student_id,role").is_("left_at", None),
        "family_id",
        family_ids,
    )
    warnings: Dict[str, List[str]] = {}
    for m in leaders:
        others = [
            o for o in current
            if str(o["family_id"]) == str(m["family_id"]) and o.get("role") == m["role"] and str(o["id"]) != str(m["id"])
        ]
        if not others:
            warnings[str(m["id"])] = [f"family_left_without_{m['role']}"]
    return warnings
