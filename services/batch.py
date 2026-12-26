"""Student batch validation, updates, and batch history (Q25)."""

from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from schemas.batch import (
    AdminUpdateBatchRequest,
    BatchChangeReason,
    BatchHistoryEntry,
    BatchHistoryListResponse,
    StudentBatchResponse,
)
from services.member_id import ensure_member_id
from utils.ethiopian_calendar import MIN_EC_YEAR, ethiopian_year, year_of_study


def validate_batch_year(batch_year: int) -> int:
    """Validate that batch_year is within allowed E.C. bounds and not in the future."""
    current_ec = ethiopian_year(clock.now().date())
    if batch_year < MIN_EC_YEAR or batch_year > current_ec:
        raise HTTPException(status_code=400, detail="batch_year_in_future" if batch_year > current_ec else "invalid_batch_year")
    return batch_year


def validate_self_selected_batch(batch_year: int, sb=None) -> int:
    """A student picks their own batch only from the years still in the program.

    With the default 5-year program in E.C. 2019 that is Batches 2015 to 2019. Admins may set any
    batch (validate_batch_year); an older one would make the student due for graduation at once.
    """
    from services.graduation import get_program_length_years  # graduation imports this module's neighbours

    current_ec = ethiopian_year(clock.now().date())
    if batch_year > current_ec:
        raise ValueError("batch_year_in_future")
    if batch_year < current_ec - get_program_length_years(sb) + 1:
        raise ValueError("batch_year_too_old")
    return batch_year


def record_batch_change(
    sb,
    *,
    student_id: str,
    from_batch_year: Optional[int],
    to_batch_year: int,
    joined_on: Optional[str],
    reason: BatchChangeReason,
    changed_by: Optional[str],
    note: Optional[str] = None,
) -> dict:
    row = {
        "student_id": student_id,
        "from_batch_year": from_batch_year,
        "to_batch_year": to_batch_year,
        "joined_on": joined_on,
        "reason": reason,
        "changed_by": changed_by,
        "note": note,
    }
    resp = sb.table("student_batch_history").insert(row).execute()
    data = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    return data[0] if data else row


def update_student_batch(
    student_id: str,
    payload: AdminUpdateBatchRequest,
    admin_user_id: str,
) -> StudentBatchResponse:
    validate_batch_year(payload.batch_year)
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,batch_year,joined_on")
        .eq("id", student_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    student = rows[0]
    from_batch = student.get("batch_year")
    new_joined = (
        payload.joined_on.isoformat()
        if payload.joined_on is not None
        else (student.get("joined_on") or clock.now().date().isoformat())
    )
    sb.table("students").update(
        {"batch_year": payload.batch_year, "joined_on": new_joined}
    ).eq("id", student_id).execute()

    record_batch_change(
        sb,
        student_id=student_id,
        from_batch_year=from_batch,
        to_batch_year=payload.batch_year,
        joined_on=new_joined,
        reason="admin_correction",
        changed_by=admin_user_id,
        note=payload.note,
    )
    ensure_member_id(sb, student_id, payload.batch_year)
    current_ec = ethiopian_year(clock.now().date())
    return StudentBatchResponse(
        student_id=student_id,
        batch_year=payload.batch_year,
        joined_on=date.fromisoformat(str(new_joined)[:10]) if new_joined else None,
        year_of_study=year_of_study(payload.batch_year, current_ec),
    )


def list_batch_history(student_id: str) -> BatchHistoryListResponse:
    sb = get_supabase_client()
    exists = sb.table("students").select("id").eq("id", student_id).limit(1).execute().data or []
    if not exists:
        raise HTTPException(status_code=404, detail="student_not_found")
    rows = (
        sb.table("student_batch_history")
        .select("id,student_id,from_batch_year,to_batch_year,joined_on,reason,changed_by,note,created_at")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return BatchHistoryListResponse(items=[BatchHistoryEntry(**row) for row in rows])


def list_my_batch_history(user_id: str) -> BatchHistoryListResponse:
    sb = get_supabase_client()
    rows = sb.table("students").select("id").eq("user_id", user_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=404, detail="profile_not_found")
    return list_batch_history(str(rows[0]["id"]))
