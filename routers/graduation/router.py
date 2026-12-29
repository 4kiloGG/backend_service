from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query

from schemas.graduation import (
    GraduationEligibleResponse,
    GraduationRunRequest,
    GraduationRunResponse,
    GraduationSettingsResponse,
    GraduationSettingsUpdateRequest,
    StudentGraduationResponse,
    YearlyWrapResponse,
)
from security.authz import UserContext, get_current_user, require_role
from services.graduation import (
    get_graduation_settings,
    get_my_yearly_wrap,
    graduate_student,
    list_eligible_for_graduation,
    reinstate_student,
    run_graduation,
    update_graduation_settings,
)

router = APIRouter(tags=["Graduation"])


@router.get(
    "/admin/graduation/settings",
    response_model=GraduationSettingsResponse,
)
def get_graduation_settings_route(
    _admin: UserContext = Depends(require_role("admin")),
):
    return get_graduation_settings()


@router.patch(
    "/admin/graduation/settings",
    response_model=GraduationSettingsResponse,
)
def update_graduation_settings_route(
    payload: GraduationSettingsUpdateRequest,
    admin: UserContext = Depends(require_role("admin")),
):
    return update_graduation_settings(admin.user_id, payload)


@router.get(
    "/admin/graduation/eligible",
    response_model=GraduationEligibleResponse,
)
def list_eligible_route(
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
    batch_year: Optional[int] = Query(None, ge=1990, le=2200),
    _admin: UserContext = Depends(require_role("admin")),
):
    return list_eligible_for_graduation(ec_year=ec_year, batch_year=batch_year)


@router.post(
    "/admin/graduation/run",
    response_model=GraduationRunResponse,
)
def run_graduation_route(
    payload: GraduationRunRequest,
    admin: UserContext = Depends(require_role("admin")),
):
    return run_graduation(admin.user_id, payload)


@router.post(
    "/admin/students/{student_id}/graduate",
    response_model=StudentGraduationResponse,
)
def graduate_student_route(
    student_id: str,
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
    _admin: UserContext = Depends(require_role("admin")),
):
    return graduate_student(student_id, ec_year=ec_year)


@router.post(
    "/admin/students/{student_id}/reinstate",
    response_model=StudentGraduationResponse,
)
def reinstate_student_route(
    student_id: str,
    _admin: UserContext = Depends(require_role("admin")),
):
    return reinstate_student(student_id)


@router.get(
    "/profile/me/yearly-wrap",
    response_model=YearlyWrapResponse,
)
def get_my_yearly_wrap_route(
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
    user: UserContext = Depends(get_current_user),
):
    return get_my_yearly_wrap(user.user_id, ec_year=ec_year)
