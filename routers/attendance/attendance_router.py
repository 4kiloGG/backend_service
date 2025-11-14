from fastapi import APIRouter, Depends, Query
from typing import Optional
from schemas.attendance import (
    AttendanceCreateQRRequest,
    AttendanceCreateManualRequest,
    AttendanceResponse,
    AttendanceQueryResponse,
    QRCodeResponse,
)
from services.attendance import (
    mark_attendance_qr,
    mark_attendance_manual,
    list_attendance,
    generate_qr_code_for_course,
    generate_qr_code_for_offering,
    generate_qr_code_for_event,
)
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
    course_offering_id: Optional[str] = Query(None),
    event_id: Optional[str] = Query(None),
    student_id: Optional[str] = Query(None),
    week_id: Optional[str] = Query(None),
    cursor: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
):
    return list_attendance(
        course_id=course_id,
        course_offering_id=course_offering_id,
        event_id=event_id,
        student_id=student_id,
        week_id=week_id,
        cursor=cursor,
        limit=limit,
    )


@router.get("/qr/course/{course_id}", response_model=QRCodeResponse, dependencies=[Depends(require_role("admin", "qr-moderator"))])
def generate_course_qr(course_id: str):
    """Generate a QR code for course attendance tracking."""
    return generate_qr_code_for_course(course_id)


@router.get(
    "/qr/offering/{offering_id}",
    response_model=QRCodeResponse,
    dependencies=[Depends(require_role("admin", "qr-moderator"))],
)
def generate_offering_qr(offering_id: str):
    """Generate a QR code for a specific course offering attendance window."""
    return generate_qr_code_for_offering(offering_id)


@router.get("/qr/event/{event_id}", response_model=QRCodeResponse, dependencies=[Depends(require_role("admin", "qr-moderator"))])
def generate_event_qr(event_id: str):
    """Generate a QR code for event attendance tracking."""
    return generate_qr_code_for_event(event_id)
