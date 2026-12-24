"""In-memory versions of the database's functions, which every ``FakeSupabase`` can call.

Each mirrors its SQL migration; the local-stack tests check the real ones. A test can
replace one with ``db.function(name, fn)``.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List

from postgrest.exceptions import APIError


_MEMBER_ID = re.compile(r"^GG-(\d{4})-(\d+)$")


def next_member_id(db, params: Dict[str, Any]) -> str:
    """Mirror of ``next_member_id`` (migration 20261224000003): the batch's next ID."""
    batch_year = int(params["p_batch_year"])
    seq_rows = db.table("member_id_sequences").select("last_seq").eq("batch_year", batch_year).execute().data
    last = max([int(r.get("last_seq") or 0) for r in seq_rows] + [0])
    for row in db.table("students").select("member_id").execute().data:
        match = _MEMBER_ID.match(str(row.get("member_id") or ""))
        if match and int(match.group(1)) == batch_year:
            last = max(last, int(match.group(2)))
    db.table("member_id_sequences").upsert(
        {"batch_year": batch_year, "last_seq": last + 1}, on_conflict="batch_year"
    ).execute()
    return f"GG-{batch_year}-{last + 1:04d}"


def approve_family_change_request(db, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Mirror of ``approve_family_change_request`` (migration 20261224000011)."""
    request_id = params["p_request_id"]
    pending = [
        r for r in db.tables.get("family_change_requests", [])
        if r["id"] == request_id and r.get("status") == "pending"
    ]
    if not pending:
        raise APIError({"message": "family_change_request_already_decided", "code": "P0001",
                        "hint": None, "details": None})
    at = params["p_at"]
    student_id = pending[0]["student_id"]
    db.table("family_members").update({"left_at": at}).eq("student_id", student_id).is_("left_at", None).execute()
    db.table("family_members").insert({
        "family_id": params["p_family_id"],
        "student_id": student_id,
        "role": "member",
        "joined_at": at,
        "left_at": None,
        "assignment_source": "change_request",
    }).execute()
    return db.table("family_change_requests").update({
        "status": "approved",
        "assigned_family_id": params["p_family_id"],
        "decision_note": params["p_note"],
        "decided_by": params["p_admin_id"],
        "decided_at": at,
        "updated_at": at,
    }).eq("id", request_id).execute().data


DATABASE_FUNCTIONS: Dict[str, Callable[[Any, Dict[str, Any]], Any]] = {
    "next_member_id": next_member_id,
    "approve_family_change_request": approve_family_change_request,
}
