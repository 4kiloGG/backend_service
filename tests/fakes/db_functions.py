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


def decide_family_leave_request(db, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Mirror of ``decide_family_leave_request`` (migration 20261224000013)."""
    request_id, approved, at = params["p_request_id"], params["p_approved"], params["p_at"]
    open_requests = [
        r for r in db.tables.get("family_leave_requests", [])
        if r["id"] == request_id and not r.get("resolved_at") and not r.get("cancelled_at")
    ]
    if not open_requests:
        raise APIError({"message": "family_leave_request_closed", "code": "P0001", "hint": None, "details": None})
    updates: Dict[str, Any] = {"admin_approved": approved, "resolved_at": at}
    for leader in ("father", "mother"):
        if params[f"p_{leader}"] is not None:
            updates[f"{leader}_approved"] = params[f"p_{leader}"]
            updates[f"{leader}_answered_at"] = at
    merged = {**open_requests[0], **updates}
    updates["overrode_leaders"] = approved and any(
        merged.get(f"{leader}_answered_at") and not merged.get(f"{leader}_approved") for leader in ("father", "mother")
    )
    decided = db.table("family_leave_requests").update(updates).eq("id", request_id).execute().data
    if approved:
        db.table("family_members").update({"left_at": at}).eq("id", decided[0]["member_id"]).is_("left_at", None).execute()
    return decided


def change_account(db, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Mirror of ``change_account`` (migration 20261224000017)."""
    def refuse(message: str):
        raise APIError({"message": message, "code": "P0001", "hint": None, "details": None})

    students = db.tables.get("students", [])
    actor, role, status = params["p_actor"], params["p_role"], params["p_status"]
    if not any(s["user_id"] == actor and s["role"] == "admin" and s["account_verified"] == "active" for s in students):
        refuse("insufficient_role")
    student = next((s for s in students if s["id"] == params["p_student_id"]), None)
    if student is None:
        refuse("student_not_found")
    if student["user_id"] == actor:
        refuse("cannot_change_own_account")
    old = (student["role"], student["account_verified"])
    new_role, new_status = old
    if role is not None:
        if new_status != "active":
            refuse("role_needs_active_account")
        new_role = role
    if status is not None:
        if new_status in ("pending", "rejected"):
            refuse("account_not_approved_yet")
        if status == "disabled":
            new_status = "disabled"
        elif new_status == "disabled":
            new_status = "graduated" if student.get("graduated_ec_year") else "active"
    if (new_role, new_status) == old:
        return []
    db.table("students").update({"role": new_role, "account_verified": new_status}).eq("id", student["id"]).execute()
    return db.table("account_changes").insert({
        "student_id": student["id"], "changed_by": actor, "from_role": old[0], "to_role": new_role,
        "from_status": old[1], "to_status": new_status, "reason": params["p_reason"], "created_at": params["p_at"],
    }).execute().data


DATABASE_FUNCTIONS: Dict[str, Callable[[Any, Dict[str, Any]], Any]] = {
    "next_member_id": next_member_id,
    "approve_family_change_request": approve_family_change_request,
    "decide_family_leave_request": decide_family_leave_request,
    "change_account": change_account,
}
