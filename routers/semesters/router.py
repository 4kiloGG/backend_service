from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from schemas.semesters import (
    AutoCompleteRunsResponse,
    Semester,
    SemesterListResponse,
    SemesterUpsertRequest,
)
from security.authz import get_current_user, require_role
from services import course_runs as course_runs_service
from services import semesters as semesters_service
from utils.ethiopian_calendar import MAX_EC_YEAR, MIN_EC_YEAR

router = APIRouter(tags=["Semesters"])


@router.get("/semesters", response_model=SemesterListResponse, dependencies=[Depends(get_current_user)])
def list_semesters_route(
    ec_year: Optional[int] = Query(None, ge=MIN_EC_YEAR, le=MAX_EC_YEAR),
):
    return semesters_service.list_semesters(ec_year=ec_year)


@router.put(
    "/admin/semesters/{ec_year}/{semester_number}",
    response_model=Semester,
    dependencies=[Depends(require_role("admin"))],
)
def upsert_semester_route(
    ec_year: int,
    semester_number: int,
    payload: SemesterUpsertRequest,
):
    return semesters_service.upsert_semester(ec_year, semester_number, payload)


@router.post(
    "/admin/course-runs/auto-complete",
    response_model=AutoCompleteRunsResponse,
    dependencies=[Depends(require_role("admin"))],
)
def auto_complete_runs_route():
    return course_runs_service.complete_expired_runs()
