from typing import Optional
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

def create_leave_request(user_id: uuid.UUID, description: Optional[str] = None) -> CreateLeaveRequestResponse:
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
        "requested_by": user_id,
        "description": description,
    }).execute().data[0]

    return CreateLeaveRequestResponse(request=LeaveRequest(**ins))

def list_leave_requests(admin: bool, user_id: uuid.UUID) -> LeaveRequestsListResponse:
    sb = get_supabase_client()
    if admin:
        resp = sb.table("family_leave_requests").select("*").order("requested_at", desc=True).execute()
    else:
        # list own requests (as student)
        resp = sb.table("family_leave_requests").select("*").eq("requested_by", user_id).order("requested_at", desc=True).execute()
    rows = resp.data or []
    return LeaveRequestsListResponse(items=[LeaveRequest(**r) for r in rows])

def admin_decide_leave_request(request_id: uuid.UUID, payload: AdminDecideLeaveRequestRequest) -> AdminDecideLeaveRequestResponse:
    # normalize in case calling code passed raw string
    request_id = ensure_uuid(request_id, "request_id")
    sb = get_supabase_client()
    existing = sb.table("family_leave_requests").select("*").eq("id", request_id).single().execute().data
    if not existing:
        raise HTTPException(status_code=404, detail="request not found")
    if existing.get("resolved_at") or existing.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")

    updates = {}
    for k in ["father_approved", "mother_approved", "admin_approved"]:
        v = getattr(payload, k)
        if v is not None:
            updates[k] = v

    if not updates:
        # no-op
        return AdminDecideLeaveRequestResponse(request=LeaveRequest(**existing))

    # If admin_approved is true, we will immediately resolve and set member.left_at
    finalize = False
    if updates.get("admin_approved") is True:
        finalize = True

    upd = sb.table("family_leave_requests").update(updates).eq("id", request_id).execute().data[0]

    if finalize:
        # Close request and set left_at on member
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).isoformat()
        sb.table("family_leave_requests").update({"resolved_at": now}).eq("id", request_id).execute()
        sb.table("family_members").update({"left_at": now}).eq("id", upd["member_id"]).execute()
        upd["resolved_at"] = now

    return AdminDecideLeaveRequestResponse(request=LeaveRequest(**upd))

def cancel_leave_request(user_id: uuid.UUID, request_id: uuid.UUID) -> LeaveRequestsListResponse:
    request_id = ensure_uuid(request_id, "request_id")
    sb = get_supabase_client()
    req = sb.table("family_leave_requests").select("requested_by,cancelled_at,resolved_at").eq("id", request_id).single().execute().data
    if not req:
        raise HTTPException(status_code=404, detail="request not found")
    if req.get("resolved_at") or req.get("cancelled_at"):
        raise HTTPException(status_code=400, detail="request already closed")
    if req["requested_by"] != user_id:
        raise HTTPException(status_code=403, detail="cannot cancel others' requests")
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    sb.table("family_leave_requests").update({"cancelled_at": now}).eq("id", request_id).execute()
    # return updated list for the user
    return list_leave_requests(admin=False, user_id=user_id)

def leader_decide_leave_request(user_id: uuid.UUID, request_id: uuid.UUID, payload: LeaderApproveLeaveRequestRequest) -> LeaderApproveLeaveRequestResponse:
    request_id = ensure_uuid(request_id, "request_id")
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
    field = "father_approved" if leader["role"] == "father" else "mother_approved"
    upd = sb.table("family_leave_requests").update({field: bool(payload.approve)}).eq("id", request_id).execute().data[0]
    return LeaderApproveLeaveRequestResponse(request=LeaveRequest(**upd))
