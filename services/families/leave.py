from datetime import datetime, timezone
from typing import Any, Dict, Optional
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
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
import uuid
from utils.uuid_utils import ensure_uuid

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


def list_leave_requests(admin: bool, user_id: str) -> LeaveRequestsListResponse:
    """Admins see every request; leaders also see their family's; everyone sees their own."""
    sb = get_supabase_client()
    table = sb.table("family_leave_requests")
    if admin:
        rows = table.select("*").order("requested_at", desc=True).execute().data or []
        return LeaveRequestsListResponse(items=[LeaveRequest(**r) for r in rows])
    rows = sb.table("family_leave_requests").select("*").eq("requested_by", str(user_id)).execute().data or []
    family_id = _led_family_id(sb, str(user_id))
    if family_id:
        rows += sb.table("family_leave_requests").select("*").eq("family_id", family_id).execute().data or []
    unique = {r["id"]: r for r in rows}
    ordered = sorted(unique.values(), key=lambda r: str(r.get("requested_at") or ""), reverse=True)
    return LeaveRequestsListResponse(items=[LeaveRequest(**r) for r in ordered])

def admin_decide_leave_request(request_id: str, payload: AdminDecideLeaveRequestRequest) -> AdminDecideLeaveRequestResponse:
    # normalize in case calling code passed raw string

    sb = get_supabase_client()
    existing = sb.table("family_leave_requests").select("*").eq("id", request_id).single().execute().data
    if not existing:
        raise HTTPException(status_code=404, detail="request not found")
    if existing.get("resolved_at") or existing.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")

    now = datetime.now(timezone.utc).isoformat()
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

    if decision is not None:
        # The admin decides; either way the request is closed.
        merged = {**existing, **updates}
        said_no = any(
            merged.get(f"{leader}_answered_at") and merged.get(f"{leader}_approved") is False
            for leader in ("father", "mother")
        )
        updates.update({"admin_approved": decision, "overrode_leaders": bool(decision and said_no), "resolved_at": now})

    upd = sb.table("family_leave_requests").update(updates).eq("id", request_id).execute().data[0]
    if decision is True:
        sb.table("family_members").update({"left_at": now}).eq("id", upd["member_id"]).execute()

    return AdminDecideLeaveRequestResponse(request=LeaveRequest(**upd))

def cancel_leave_request(user_id: str, request_id: str) -> LeaveRequestsListResponse:

    sb = get_supabase_client()
    req = sb.table("family_leave_requests").select("requested_by,cancelled_at,resolved_at").eq("id", request_id).single().execute().data
    if not req:
        raise HTTPException(status_code=404, detail="request not found")
    if req.get("resolved_at") or req.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")
    if req["requested_by"] != str(user_id):
        raise HTTPException(status_code=403, detail="cannot cancel others' requests")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    sb.table("family_leave_requests").update({"cancelled_at": now}).eq("id", request_id).execute()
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
    answer = {f"{role}_approved": bool(payload.approve), f"{role}_answered_at": datetime.now(timezone.utc).isoformat()}
    upd = sb.table("family_leave_requests").update(answer).eq("id", request_id).execute().data[0]
    return LeaderApproveLeaveRequestResponse(request=LeaveRequest(**upd))
