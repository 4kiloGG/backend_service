"""Family change requests service (Q33).

A student requests to change family (or get one) with a reason. An admin approves
and assigns the new family — ending the old active membership and starting the new
one immediately — or rejects with a note. No campus field.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all_in
from schemas.family_change_requests import (
    CreateFamilyChangeRequestPayload,
    DecideFamilyChangeRequestPayload,
    FamilyChangeRequestItem,
    FamilyChangeRequestListResponse,
)
from services.families.leader_gap import leader_gap_warnings

logger = logging.getLogger(__name__)

REQUEST_COLUMNS = (
    "id,student_id,current_family_id,assigned_family_id,reason,status,"
    "decision_note,decided_by,decided_at,created_at,updated_at"
)


def _full_name(student: Optional[Dict[str, Any]]) -> Optional[str]:
    if not student:
        return None
    full = f"{(student.get('first_name') or '').strip()} {(student.get('last_name') or '').strip()}".strip()
    return full or None


def _get_student_by_user_id(sb, user_id: str) -> Dict[str, Any]:
    rows = (
        sb.table("students")
        .select("id,user_id,member_id,first_name,last_name,account_verified")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_profile_not_found")
    return rows[0]


def _current_memberships(sb, student_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    rows = read_all_in(
        lambda: sb.table("family_members").select("id,family_id,student_id,role,left_at").is_("left_at", None),
        "student_id",
        student_ids,
    )
    return {str(m["student_id"]): m for m in rows}


def _enrich_items(
    sb,
    rows: List[Dict[str, Any]],
    decided_warnings: Optional[Dict[str, List[str]]] = None,
) -> List[FamilyChangeRequestItem]:
    """decided_warnings carries the warnings worked out just before an approval moved the student."""
    if not rows:
        return []
    student_ids = list({str(r["student_id"]) for r in rows if r.get("student_id")})
    family_ids = list({
        str(fid)
        for r in rows
        for fid in (r.get("current_family_id"), r.get("assigned_family_id"))
        if fid
    })

    students: Dict[str, Dict[str, Any]] = {}
    for start in range(0, len(student_ids), 100):
        chunk = student_ids[start : start + 100]
        for s in sb.table("students").select("id,member_id,first_name,last_name").in_("id", chunk).execute().data or []:
            students[str(s["id"])] = s

    families: Dict[str, Dict[str, Any]] = {}
    if family_ids:
        for f in sb.table("families").select("id,code,name").in_("id", family_ids).execute().data or []:
            families[str(f["id"])] = f

    pending_ids = [str(r["student_id"]) for r in rows if r.get("status") == "pending" and r.get("student_id")]
    memberships = _current_memberships(sb, pending_ids) if pending_ids else {}
    gaps = leader_gap_warnings(sb, memberships.values()) if memberships else {}

    items: List[FamilyChangeRequestItem] = []
    for row in rows:
        stu = students.get(str(row.get("student_id")))
        mem = memberships.get(str(row.get("student_id"))) if row.get("status") == "pending" else None
        warnings = (decided_warnings or {}).get(str(row["id"])) or (gaps.get(str(mem["id"]), []) if mem else [])
        cur_fam = families.get(str(row.get("current_family_id"))) if row.get("current_family_id") else None
        asg_fam = families.get(str(row.get("assigned_family_id"))) if row.get("assigned_family_id") else None
        items.append(
            FamilyChangeRequestItem(
                id=str(row["id"]),
                student_id=str(row["student_id"]),
                member_id=stu.get("member_id") if stu else None,
                student_name=_full_name(stu),
                current_family_id=str(row["current_family_id"]) if row.get("current_family_id") else None,
                current_family_code=cur_fam.get("code") if cur_fam else None,
                current_family_name=cur_fam.get("name") if cur_fam else None,
                assigned_family_id=str(row["assigned_family_id"]) if row.get("assigned_family_id") else None,
                assigned_family_code=asg_fam.get("code") if asg_fam else None,
                assigned_family_name=asg_fam.get("name") if asg_fam else None,
                reason=row.get("reason") or "",
                status=row["status"],
                decision_note=row.get("decision_note"),
                decided_by=row.get("decided_by"),
                decided_at=row.get("decided_at"),
                created_at=row.get("created_at"),
                current_family_role=mem.get("role") if mem else None,
                warnings=warnings,
            )
        )
    return items


def create_family_change_request(
    user_id: str,
    payload: CreateFamilyChangeRequestPayload,
) -> FamilyChangeRequestItem:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    if student.get("account_verified") == "graduated":
        raise HTTPException(status_code=403, detail="account_graduated")

    reason = (payload.reason or "").strip()
    if not reason:
        raise HTTPException(status_code=400, detail="reason_required")

    existing = (
        sb.table("family_change_requests")
        .select("id")
        .eq("student_id", student["id"])
        .eq("status", "pending")
        .limit(1)
        .execute()
        .data
        or []
    )
    if existing:
        raise HTTPException(status_code=409, detail="family_change_request_already_pending")

    active_mem = (
        sb.table("family_members")
        .select("family_id")
        .eq("student_id", student["id"])
        .is_("left_at", None)
        .limit(1)
        .execute()
        .data
        or []
    )
    current_family_id = active_mem[0].get("family_id") if active_mem else None

    now_iso = clock.now().isoformat()
    row = {
        "student_id": student["id"],
        "current_family_id": current_family_id,
        "assigned_family_id": None,
        "reason": reason,
        "status": "pending",
        "decision_note": None,
        "decided_by": None,
        "decided_at": None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    try:
        inserted = sb.table("family_change_requests").insert(row).execute().data or []
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="family_change_request_already_pending") from exc
        raise
    created = inserted[0] if inserted else row
    return _enrich_items(sb, [created])[0]


def list_my_family_change_requests(user_id: str) -> FamilyChangeRequestListResponse:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    rows = (
        sb.table("family_change_requests")
        .select(REQUEST_COLUMNS)
        .eq("student_id", student["id"])
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return FamilyChangeRequestListResponse(items=_enrich_items(sb, rows))


def cancel_family_change_request(user_id: str, request_id: str) -> FamilyChangeRequestItem:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    rows = (
        sb.table("family_change_requests")
        .select(REQUEST_COLUMNS)
        .eq("id", request_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="family_change_request_not_found")
    req = rows[0]
    if str(req["student_id"]) != str(student["id"]):
        raise HTTPException(status_code=403, detail="forbidden")
    if req.get("status") != "pending":
        raise HTTPException(status_code=409, detail="family_change_request_not_pending")

    now_iso = clock.now().isoformat()
    updated_rows = (
        sb.table("family_change_requests")
        .update({"status": "cancelled", "updated_at": now_iso})
        .eq("id", request_id)
        .eq("status", "pending")
        .execute()
        .data
        or []
    )
    if not updated_rows:  # decided after the read above
        raise HTTPException(status_code=409, detail="family_change_request_not_pending")
    return _enrich_items(sb, updated_rows)[0]


def list_admin_family_change_requests(status: Optional[str] = None) -> FamilyChangeRequestListResponse:
    sb = get_supabase_client()
    query = sb.table("family_change_requests").select(REQUEST_COLUMNS)
    if status:
        query = query.eq("status", status)
    rows = query.order("created_at", desc=True).execute().data or []
    return FamilyChangeRequestListResponse(items=_enrich_items(sb, rows))


def decide_family_change_request(
    admin_user_id: str,
    request_id: str,
    payload: DecideFamilyChangeRequestPayload,
) -> FamilyChangeRequestItem:
    sb = get_supabase_client()
    rows = (
        sb.table("family_change_requests")
        .select(REQUEST_COLUMNS)
        .eq("id", request_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="family_change_request_not_found")
    req = rows[0]
    if req.get("status") != "pending":
        raise HTTPException(status_code=409, detail="family_change_request_already_decided")

    now_iso = clock.now().isoformat()
    note = payload.note.strip() if payload.note and payload.note.strip() else None

    if payload.decision == "reject":
        updated_rows = (
            sb.table("family_change_requests")
            .update({
                "status": "rejected",
                "decision_note": note,
                "decided_by": admin_user_id,
                "decided_at": now_iso,
                "updated_at": now_iso,
            })
            .eq("id", request_id)
            .eq("status", "pending")
            .execute()
            .data
            or []
        )
        if not updated_rows:  # decided after the read above
            raise HTTPException(status_code=409, detail="family_change_request_already_decided")
        return _enrich_items(sb, updated_rows)[0]

    # Approve: assign active target family, ending any active membership immediately.
    if not payload.assigned_family_id:
        raise HTTPException(status_code=400, detail="assigned_family_id_required")

    fam_rows = (
        sb.table("families")
        .select("id,active")
        .eq("id", payload.assigned_family_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not fam_rows:
        raise HTTPException(status_code=404, detail="family_not_found")
    if not fam_rows[0].get("active", True):
        raise HTTPException(status_code=400, detail="family_inactive")

    student_id = req["student_id"]
    active_mems = (
        sb.table("family_members")
        .select("id,family_id,student_id,role,left_at")
        .eq("student_id", student_id)
        .is_("left_at", None)
        .execute()
        .data
        or []
    )
    if any(str(m.get("family_id")) == str(payload.assigned_family_id) for m in active_mems):
        raise HTTPException(status_code=400, detail="already_in_target_family")

    gaps = leader_gap_warnings(sb, active_mems)
    move_warnings = [w for m in active_mems for w in gaps.get(str(m["id"]), [])]
    if move_warnings:
        logger.warning("family change request %s leaves a family without a leader: %s", request_id, move_warnings)

    # One transaction: end the old membership, join the new family, approve the request.
    try:
        result = sb.rpc("approve_family_change_request", {
            "p_request_id": request_id,
            "p_family_id": payload.assigned_family_id,
            "p_admin_id": admin_user_id,
            "p_note": note,
            "p_at": now_iso,
        }).execute()
    except APIError as error:
        if "family_change_request_already_decided" in (error.message or ""):
            raise HTTPException(status_code=409, detail="family_change_request_already_decided") from error
        raise
    data = result.data
    updated_rows = data if isinstance(data, list) else ([data] if data else [])
    updated = updated_rows[0] if updated_rows else {
        **req,
        "status": "approved",
        "assigned_family_id": payload.assigned_family_id,
        "decision_note": note,
    }
    return _enrich_items(sb, [updated], decided_warnings={str(updated["id"]): move_warnings})[0]
