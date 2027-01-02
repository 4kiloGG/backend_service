import logging
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from schemas.family import (
    CreateLeaveRequestRequest,
    CreateLeaveRequestResponse,
    LeaveRequestsListResponse,
    AdminDecideLeaveRequestRequest,
    AdminDecideLeaveRequestResponse,
    LeaveRequest,
    LeaderApproveLeaveRequestRequest,
    LeaderApproveLeaveRequestResponse,
)
from services.families.leader_gap import leader_gap_warnings
from utils.uuid_utils import ensure_uuid

logger = logging.getLogger(__name__)

def create_leave_request(user_id: str, description: Optional[str] = None) -> CreateLeaveRequestResponse:
    sb = get_supabase_client()
    # Resolve student's membership (active)
    stu = sb.table("students").select("id").eq("user_id", user_id).single().execute().data
    if not stu:
        raise HTTPException(status_code=404, detail="student not found")
    student_id = stu["id"]
    mem = sb.table("family_members").select("id,family_id,student_id,left_at").eq("student_id", student_id).is_("left_at", None).limit(1).execute().data
    if not mem:
        raise HTTPException(status_code=400, detail="not in a family")
    member = mem[0]

    # Ensure no open request exists
    open_req = (
        sb.table("family_leave_requests")
        .select("id")
        .eq("member_id", member["id"])
        .is_("resolved_at", None)
        .is_("cancelled_at", None)
        .limit(1)
        .execute()
        .data
    )
    if open_req:
        raise HTTPException(status_code=409, detail="leave request already pending")

    ins = sb.table("family_leave_requests").insert({
        "family_id": member["family_id"],
        "member_id": member["id"],
        "student_id": student_id,
        "requested_by": str(user_id),
        "description": description,
    }).execute().data[0]

    return CreateLeaveRequestResponse(request=LeaveRequest(**ins))

def _led_family_id(sb, user_id: str) -> Optional[str]:
    """The family this user currently leads as father or mother, if any."""
    stu = sb.table("students").select("id").eq("user_id", user_id).limit(1).execute().data or []
    if not stu:
        return None
    rows = (
        sb.table("family_members").select("family_id,role")
        .eq("student_id", stu[0]["id"]).is_("left_at", None).limit(1).execute().data or []
    )
    if rows and rows[0].get("role") in ("father", "mother"):
        return rows[0]["family_id"]
    return None


def _names(sb, rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Who asks to leave, and which family, by request id."""
    student_ids = list({str(r["student_id"]) for r in rows})
    family_ids = list({str(r["family_id"]) for r in rows})
    students = {str(s["id"]): s for s in read_all_in(
        lambda: sb.table("students").select("id,member_id,first_name,last_name"), "id", student_ids)}
    families = {str(f["id"]): f for f in read_all_in(
        lambda: sb.table("families").select("id,code,name"), "id", family_ids)}
    names = {}
    for r in rows:
        student = students.get(str(r["student_id"]), {})
        family = families.get(str(r["family_id"]), {})
        full_name = " ".join(filter(None, ((student.get(k) or "").strip() for k in ("first_name", "last_name"))))
        names[r["id"]] = {
            "student_name": full_name or None,
            "student_member_id": student.get("member_id"),
            "family_name": family.get("name") or family.get("code"),
        }
    return names


def _list_items(sb, rows: List[Dict[str, Any]]) -> List[LeaveRequest]:
    if not rows:
        return []
    names = _names(sb, rows)
    return [item.model_copy(update=names[item.id]) for item in _with_leader_warnings(sb, rows)]


def _with_leader_warnings(sb, rows: List[Dict[str, Any]]) -> List[LeaveRequest]:
    """Open requests from a father or mother carry a warning when no other leader of that role remains."""
    open_ids = [str(r["member_id"]) for r in rows if not r.get("resolved_at") and not r.get("cancelled_at") and r.get("member_id")]
    memberships = read_all_in(
        lambda: sb.table("family_members").select("id,family_id,student_id,role,left_at"), "id", open_ids
    ) if open_ids else []
    gaps = leader_gap_warnings(sb, memberships)
    return [
        LeaveRequest(**r, warnings=gaps.get(str(r.get("member_id")), []) if not r.get("resolved_at") and not r.get("cancelled_at") else [])
        for r in rows
    ]


def list_leave_requests(admin: bool, user_id: str) -> LeaveRequestsListResponse:
    """Admins see every request; leaders also see their family's; everyone sees their own."""
    sb = get_supabase_client()
    if admin:
        rows = read_all(
            lambda: sb.table("family_leave_requests").select("*").order("requested_at", desc=True)
        )
        return LeaveRequestsListResponse(items=_list_items(sb, rows))
    rows = sb.table("family_leave_requests").select("*").eq("requested_by", str(user_id)).execute().data or []
    family_id = _led_family_id(sb, str(user_id))
    if family_id:
        rows += sb.table("family_leave_requests").select("*").eq("family_id", family_id).execute().data or []
    unique = {r["id"]: r for r in rows}
    ordered = sorted(unique.values(), key=lambda r: str(r.get("requested_at") or ""), reverse=True)
    return LeaveRequestsListResponse(items=_list_items(sb, ordered))

def admin_decide_leave_request(request_id: str, payload: AdminDecideLeaveRequestRequest) -> AdminDecideLeaveRequestResponse:
    # normalize in case calling code passed raw string

    sb = get_supabase_client()
    existing = sb.table("family_leave_requests").select("*").eq("id", request_id).single().execute().data
    if not existing:
        raise HTTPException(status_code=404, detail="request not found")
    if existing.get("resolved_at") or existing.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")

    now = clock.now().isoformat()
    updates: Dict[str, Any] = {}
    # Answers entered for a leader count as that leader's answer.
    for leader in ("father", "mother"):
        v = getattr(payload, f"{leader}_approved")
        if v is not None:
            updates[f"{leader}_approved"] = v
            updates[f"{leader}_answered_at"] = now
    decision = payload.admin_approved

    if not updates and decision is None:
        return AdminDecideLeaveRequestResponse(request=LeaveRequest(**existing))

    if decision is None:
        upd = sb.table("family_leave_requests").update(updates).eq("id", request_id).execute().data[0]
        return AdminDecideLeaveRequestResponse(request=LeaveRequest(**upd))

    warnings: List[str] = []
    if decision:
        [warned] = _with_leader_warnings(sb, [existing])  # read before the membership ends
        warnings = warned.warnings
    upd = _close_leave_request(sb, request_id, payload, now)
    if warnings:
        logger.warning("leave request %s leaves a family without a leader: %s", request_id, warnings)
    return AdminDecideLeaveRequestResponse(request=LeaveRequest(**upd, warnings=warnings))

def _close_leave_request(sb, request_id: str, payload: AdminDecideLeaveRequestRequest, now: str) -> Dict[str, Any]:
    """Record the admin's decision and, if approved, end the membership: all or nothing, in the database."""
    try:
        return sb.rpc("decide_family_leave_request", {
            "p_request_id": request_id,
            "p_approved": payload.admin_approved,
            "p_father": payload.father_approved,
            "p_mother": payload.mother_approved,
            "p_at": now,
        }).execute().data[0]
    except APIError as exc:
        if "family_leave_request_closed" in str(exc):
            raise HTTPException(status_code=400, detail="request already closed") from exc
        raise


def cancel_leave_request(user_id: str, request_id: str) -> LeaveRequestsListResponse:

    sb = get_supabase_client()
    req = sb.table("family_leave_requests").select("requested_by,cancelled_at,resolved_at").eq("id", request_id).single().execute().data
    if not req:
        raise HTTPException(status_code=404, detail="request not found")
    if req.get("resolved_at") or req.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")
    if req["requested_by"] != str(user_id):
        raise HTTPException(status_code=403, detail="cannot cancel others' requests")
    now = clock.now().isoformat()
    cancelled = (
        sb.table("family_leave_requests").update({"cancelled_at": now})
        .eq("id", request_id).is_("resolved_at", None).execute().data
    )
    if not cancelled:  # an admin decided it after the read above
        raise HTTPException(status_code=400, detail="request already closed")
    # return updated list for the user
    return list_leave_requests(admin=False, user_id=user_id)

def leader_decide_leave_request(user_id: str, request_id: str, payload: LeaderApproveLeaveRequestRequest) -> LeaderApproveLeaveRequestResponse:

    sb = get_supabase_client()
    # Resolve leader membership and role
    stu = sb.table("students").select("id").eq("user_id", user_id).single().execute().data
    if not stu:
        raise HTTPException(status_code=404, detail="student not found")
    student_id = stu["id"]
    leader = sb.table("family_members").select("id,family_id,role").eq("student_id", student_id).is_("left_at", None).single().execute().data
    if not leader or leader.get("role") not in ("mother", "father"):
        raise HTTPException(status_code=403, detail="not a family leader")
    req = sb.table("family_leave_requests").select("*").eq("id", request_id).single().execute().data
    if not req:
        raise HTTPException(status_code=404, detail="request not found")
    if req.get("resolved_at") or req.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")
    if req["family_id"] != leader["family_id"]:
        raise HTTPException(status_code=403, detail="not your family")
    role = leader["role"]
    answer = {f"{role}_approved": bool(payload.approve), f"{role}_answered_at": clock.now().isoformat()}
    answered = (
        sb.table("family_leave_requests").update(answer)
        .eq("id", request_id).is_("resolved_at", None).is_("cancelled_at", None).execute().data
    )
    if not answered:  # closed after the read above
        raise HTTPException(status_code=400, detail="request already closed")
    return LeaderApproveLeaveRequestResponse(request=LeaveRequest(**answered[0]))
