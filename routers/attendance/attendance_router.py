from fastapi import APIRouter, Depends, Query
from typing import Optional, List
from schemas.attendance import (
    AttendanceCreateQRRequest,
    AttendanceCreateManualRequest,
    AttendanceResponse,
    AttendanceQueryResponse,
)
from services.attendance import mark_attendance_qr, mark_attendance_manual, list_attendance
from security.authz import get_current_user, UserContext, require_role

router = APIRouter(prefix="/attendance", tags=["Attendance"])


@router.post("/qr", response_model=AttendanceResponse, dependencies=[Depends(require_role("student", "admin", "qr-moderator"))])
def mark_qr(payload: AttendanceCreateQRRequest, user: UserContext = Depends(get_current_user)):
    # Students mark themselves; moderators/admins could also test, but student_id must match resolved ID if provided
    return mark_attendance_qr(user.user_id, payload)


@router.post("/manual", response_model=list[AttendanceResponse], dependencies=[Depends(require_role("admin", "qr-moderator"))])
def mark_manual(payload: AttendanceCreateManualRequest, user: UserContext = Depends(get_current_user)):
    return mark_attendance_manual(user.user_id, payload)


@router.get("", response_model=AttendanceQueryResponse, dependencies=[Depends(require_role("admin", "qr-moderator"))])
def list_attendance_route(
    course_id: Optional[str] = Query(None),
    event_id: Optional[str] = Query(None),
    student_id: Optional[str] = Query(None),
    cursor: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
):
    return list_attendance(course_id=course_id, event_id=event_id, student_id=student_id, cursor=cursor, limit=limit)
