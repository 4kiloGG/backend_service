"""Repeat-year requests (Q26): request, list, cancel, and admin approve/reject.

Approving a repeat moves the student to `from_batch_year + 1` with a new joined date,
records a `repeat` entry in `student_batch_history`, keeps the student's active family
unchanged, and takes effect immediately for course-run registration.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.supabase.client import get_supabase_client
from schemas.repeat_requests import (
    CreateRepeatRequestPayload,
    DecideRepeatRequestPayload,
    DecideRepeatRequestResponse,
    RepeatRequestItem,
    RepeatRequestListResponse,
)
from services.batch import record_batch_change, validate_batch_year
from utils.ethiopian_calendar import ethiopian_year, year_of_study

REQUEST_COLUMNS = (
    "id,student_id,from_batch_year,to_batch_year,reason,status,"
    "decision_note,decided_by,decided_at,created_at,updated_at"
)


def _student_name(student: Optional[Dict[str, Any]]) -> Optional[str]:
    if not student:
        return None
    full = f"{(student.get('first_name') or '').strip()} {(student.get('last_name') or '').strip()}".strip()
    return full or None


def _get_student_by_user_id(sb, user_id: str) -> Dict[str, Any]:
    rows = (
        sb.table("students")
        .select("id,member_id,user_id,first_name,last_name,batch_year,joined_on,account_verified")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_profile_not_found")
    return rows[0]


def _to_item(
    row: Dict[str, Any],
    student_name: Optional[str] = None,
    member_id: Optional[str] = None,
) -> RepeatRequestItem:
    return RepeatRequestItem(
        id=str(row["id"]),
        student_id=str(row["student_id"]),
        member_id=member_id,
        student_name=student_name,
        from_batch_year=int(row["from_batch_year"]),
        to_batch_year=int(row["to_batch_year"]),
        reason=row.get("reason"),
        status=row["status"],
        decision_note=row.get("decision_note"),
        decided_by=row.get("decided_by"),
        decided_at=row.get("decided_at"),
        created_at=row["created_at"],
    )


def create_repeat_request(user_id: str, payload: CreateRepeatRequestPayload) -> RepeatRequestItem:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    if student.get("account_verified") == "graduated":
        raise HTTPException(status_code=403, detail="account_graduated")
    from_batch = student.get("batch_year")
    if from_batch is None:
        raise HTTPException(status_code=400, detail="batch_required")

    current_ec = ethiopian_year(clock.now().date())
    to_batch = int(from_batch) + 1
    if to_batch > current_ec:
        raise HTTPException(status_code=400, detail="cannot_repeat_current_year_batch")

    existing = (
        sb.table("repeat_year_requests")
        .select("id")
        .eq("student_id", student["id"])
        .eq("status", "pending")
        .limit(1)
        .execute()
        .data
        or []
    )
    if existing:
        raise HTTPException(status_code=409, detail="repeat_request_already_pending")

    now_iso = clock.now().isoformat()
    row = {
        "student_id": student["id"],
        "from_batch_year": int(from_batch),
        "to_batch_year": to_batch,
        "reason": payload.reason.strip() if payload.reason and payload.reason.strip() else None,
        "status": "pending",
        "decision_note": None,
        "decided_by": None,
        "decided_at": None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    try:
        inserted = sb.table("repeat_year_requests").insert(row).execute().data or []
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="repeat_request_already_pending") from exc
        raise
    created = inserted[0] if inserted else row
    return _to_item(created, student_name=_student_name(student), member_id=student.get("member_id"))


def list_my_repeat_requests(user_id: str) -> RepeatRequestListResponse:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    rows = (
        sb.table("repeat_year_requests")
        .select(REQUEST_COLUMNS)
        .eq("student_id", student["id"])
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    name = _student_name(student)
    mid = student.get("member_id")
    return RepeatRequestListResponse(items=[_to_item(r, student_name=name, member_id=mid) for r in rows])


def cancel_repeat_request(user_id: str, request_id: str) -> RepeatRequestItem:
    sb = get_supabase_client()
    student = _get_student_by_user_id(sb, user_id)
    rows = (
        sb.table("repeat_year_requests")
        .select(REQUEST_COLUMNS)
        .eq("id", request_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="repeat_request_not_found")
    req = rows[0]
    if str(req["student_id"]) != str(student["id"]):
        raise HTTPException(status_code=403, detail="forbidden")
    if req.get("status") != "pending":
        raise HTTPException(status_code=409, detail="repeat_request_not_pending")

    now_iso = clock.now().isoformat()
    updated_rows = (
        sb.table("repeat_year_requests")
        .update({"status": "cancelled", "updated_at": now_iso})
        .eq("id", request_id)
        .eq("status", "pending")
        .execute()
        .data
        or []
    )
    if not updated_rows:  # decided after the read above
        raise HTTPException(status_code=409, detail="repeat_request_not_pending")
    return _to_item(updated_rows[0], student_name=_student_name(student), member_id=student.get("member_id"))


def list_repeat_requests_admin(status: Optional[str] = None) -> RepeatRequestListResponse:
    sb = get_supabase_client()
    query = sb.table("repeat_year_requests").select(REQUEST_COLUMNS)
    if status:
        query = query.eq("status", status)
    rows = query.order("created_at", desc=True).execute().data or []

    student_ids = list({str(r["student_id"]) for r in rows if r.get("student_id")})
    name_map: Dict[str, Optional[str]] = {}
    member_id_map: Dict[str, Optional[str]] = {}
    for start in range(0, len(student_ids), 100):
        chunk = student_ids[start : start + 100]
        students = sb.table("students").select("id,member_id,first_name,last_name").in_("id", chunk).execute().data or []
        for s in students:
            name_map[str(s["id"])] = _student_name(s)
            member_id_map[str(s["id"])] = s.get("member_id")

    return RepeatRequestListResponse(
        items=[
            _to_item(
                r,
                student_name=name_map.get(str(r["student_id"])),
                member_id=member_id_map.get(str(r["student_id"])),
            )
            for r in rows
        ]
    )


def _close_pending(
    sb, request_id: str, status: str, admin_user_id: str, note: Optional[str], now_iso: str
) -> Dict[str, Any]:
    """Set the decision if the request is still pending; 409 if someone decided it first."""
    rows = (
        sb.table("repeat_year_requests")
        .update({
            "status": status,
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
    if not rows:
        raise HTTPException(status_code=409, detail="repeat_request_already_decided")
    return rows[0]


def decide_repeat_request(
    admin_user_id: str,
    request_id: str,
    payload: DecideRepeatRequestPayload,
) -> DecideRepeatRequestResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("repeat_year_requests")
        .select(REQUEST_COLUMNS)
        .eq("id", request_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="repeat_request_not_found")
    req = rows[0]
    if req.get("status") != "pending":
        raise HTTPException(status_code=409, detail="repeat_request_already_decided")

    student_rows = (
        sb.table("students")
        .select("id,member_id,first_name,last_name,batch_year,joined_on")
        .eq("id", req["student_id"])
        .limit(1)
        .execute()
        .data
        or []
    )
    if not student_rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    student = student_rows[0]

    now = clock.now()
    now_iso = now.isoformat()
    note = payload.note.strip() if payload.note and payload.note.strip() else None

    if payload.decision == "reject":
        updated = _close_pending(sb, request_id, "rejected", admin_user_id, note, now_iso)
        current_ec = ethiopian_year(now.date())
        cur_batch = student.get("batch_year")
        return DecideRepeatRequestResponse(
            request=_to_item(updated, student_name=_student_name(student), member_id=student.get("member_id")),
            batch_year=cur_batch,
            joined_on=date.fromisoformat(str(student["joined_on"])[:10]) if student.get("joined_on") else None,
            year_of_study=year_of_study(cur_batch, current_ec) if cur_batch is not None else None,
        )

    # Approve: move student to next batch immediately, record history, keep family untouched.
    from_batch = int(req["from_batch_year"])
    to_batch = int(req["to_batch_year"])
    if student.get("batch_year") is None or int(student["batch_year"]) != from_batch:
        # Someone changed the student's batch after they asked; approving would move them from a stale batch.
        raise HTTPException(status_code=409, detail="batch_changed_since_request")
    validate_batch_year(to_batch)

    new_joined = (payload.joined_on or now.date()).isoformat()
    # Approve first, so a parallel decision can't also act on the request; undo it if the move fails.
    updated = _close_pending(sb, request_id, "approved", admin_user_id, note, now_iso)
    try:
        sb.table("students").update(
            {"batch_year": to_batch, "joined_on": new_joined}
        ).eq("id", student["id"]).execute()
        record_batch_change(
            sb,
            student_id=str(student["id"]),
            from_batch_year=from_batch,
            to_batch_year=to_batch,
            joined_on=new_joined,
            reason="repeat",
            changed_by=admin_user_id,
            note=note or req.get("reason"),
        )
    except Exception:
        sb.table("students").update(
            {"batch_year": from_batch, "joined_on": student.get("joined_on")}
        ).eq("id", student["id"]).execute()
        sb.table("repeat_year_requests").update(
            {"status": "pending", "decision_note": None, "decided_by": None, "decided_at": None}
        ).eq("id", request_id).execute()
        raise
    current_ec = ethiopian_year(now.date())
    return DecideRepeatRequestResponse(
        request=_to_item(updated, student_name=_student_name(student), member_id=student.get("member_id")),
        batch_year=to_batch,
        joined_on=date.fromisoformat(new_joined),
        year_of_study=year_of_study(to_batch, current_ec),
    )
