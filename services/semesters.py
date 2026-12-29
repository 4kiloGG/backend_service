"""Academic semesters per Ethiopian calendar year (Q32)."""

from __future__ import annotations

from datetime import date
from typing import Any, List, Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from schemas.semesters import Semester, SemesterListResponse, SemesterUpsertRequest
from utils.ethiopian_calendar import MAX_EC_YEAR, MIN_EC_YEAR

SEMESTER_COLUMNS = "id,ec_year,semester_number,name,starts_on,ends_on,created_at,updated_at"


def _parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    return date.fromisoformat(text[:10])


def list_semesters(ec_year: Optional[int] = None) -> SemesterListResponse:
    sb = get_supabase_client()
    query = sb.table("semesters").select(SEMESTER_COLUMNS)
    if ec_year is not None:
        query = query.eq("ec_year", ec_year)
    rows = (
        query.order("ec_year", desc=True)
        .order("semester_number")
        .execute()
        .data
        or []
    )
    return SemesterListResponse(items=[Semester(**row) for row in rows])


def upsert_semester(
    ec_year: int,
    semester_number: int,
    payload: SemesterUpsertRequest,
) -> Semester:
    if ec_year < MIN_EC_YEAR or ec_year > MAX_EC_YEAR:
        raise HTTPException(status_code=400, detail="invalid_ec_year")
    if semester_number not in (1, 2):
        raise HTTPException(status_code=400, detail="invalid_semester_number")
    if payload.ends_on <= payload.starts_on:
        raise HTTPException(status_code=400, detail="invalid_date_range")

    sb = get_supabase_client()
    siblings = (
        sb.table("semesters")
        .select(SEMESTER_COLUMNS)
        .eq("ec_year", ec_year)
        .execute()
        .data
        or []
    )
    other = next((s for s in siblings if int(s.get("semester_number", 0)) != semester_number), None)
    if other:
        other_start = _parse_date(other.get("starts_on"))
        other_end = _parse_date(other.get("ends_on"))
        if semester_number == 2 and other_end is not None and other_end >= payload.starts_on:
            raise HTTPException(status_code=400, detail="semester_dates_overlap")
        if semester_number == 1 and other_start is not None and payload.ends_on >= other_start:
            raise HTTPException(status_code=400, detail="semester_dates_overlap")

    now_iso = clock.now().isoformat()
    row = {
        "ec_year": ec_year,
        "semester_number": semester_number,
        "name": (payload.name.strip() if payload.name and payload.name.strip() else f"Semester {semester_number}"),
        "starts_on": payload.starts_on.isoformat(),
        "ends_on": payload.ends_on.isoformat(),
        "updated_at": now_iso,
    }
    resp = sb.table("semesters").upsert(row, on_conflict="ec_year,semester_number").execute()
    data = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    saved = data[0] if data else row
    return Semester(**saved)
