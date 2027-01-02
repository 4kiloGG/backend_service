from fastapi import APIRouter, Depends, Query
from typing import Optional
from schemas.attendance import (
    AttendanceCreateQRRequest,
    AttendanceCreateManualRequest,
    AttendanceResponse,
    AttendanceQueryResponse,
    ManualMarkResult,
    MarkingRosterResponse,
    MyAttendanceResponse,
    QRCodeResponse,
)
from services.attendance import (
    mark_attendance_qr,
    mark_attendance_manual,
    delete_attendance,
    list_attendance,
    generate_qr_code_for_course,
    generate_qr_code_for_offering,
    generate_qr_code_for_event,
)
from schemas.attendance_analytics import (
    AttendanceOverviewResponse,
    RunAttendanceAnalyticsResponse,
    StudentScorecardResponse,
)
from services.attendance_analytics import (
    get_attendance_overview,
    get_my_scorecard,
    get_run_attendance_analytics,
    get_student_scorecard_by_student_id,
)
from services.attendance_history import my_attendance
from services.attendance_roster import marking_roster
from security.authz import get_current_user, UserContext, require_role

router = APIRouter(prefix="/attendance", tags=["Attendance"])


@router.post("/qr", response_model=AttendanceResponse, dependencies=[Depends(require_role("student", "admin", "qr-moderator"))])
def mark_qr(payload: AttendanceCreateQRRequest, user: UserContext = Depends(get_current_user)):
    # The caller is the student being marked present.
    return mark_attendance_qr(user.user_id, payload)


@router.post(
    "/manual",
    response_model=list[ManualMarkResult],
    dependencies=[Depends(require_role("admin", "qr-moderator", "course_manager"))],
)
def mark_manual(payload: AttendanceCreateManualRequest, user: UserContext = Depends(get_current_user)):
    """Mark students present by hand: one week of an offering (admin, qr-moderator, course_manager)
    or an event (admin, qr-moderator). Every student is listed with an outcome."""
    return mark_attendance_manual(user, payload)


@router.get(
    "/roster",
    response_model=MarkingRosterResponse,
    dependencies=[Depends(require_role("admin", "qr-moderator", "course_manager"))],
)
def marking_roster_route(
    course_offering_id: Optional[str] = Query(None, description="Students registered in this offering's run"),
    week_id: Optional[str] = Query(None, description="With an offering: show who already counts for this week"),
    event_id: Optional[str] = Query(None, description="Active students, for an event (admin, qr-moderator)"),
    user: UserContext = Depends(get_current_user),
):
    """The students to choose from when marking by hand: names, member IDs and batches only."""
    return marking_roster(user, course_offering_id=course_offering_id, week_id=week_id, event_id=event_id)


@router.get("/me", response_model=MyAttendanceResponse)
def my_attendance_route(
    run_id: Optional[str] = Query(None, description="Only this run (one course card); events are then left out"),
    user: UserContext = Depends(get_current_user),
):
    """The caller's attendance: each held week of every run they're registered in, present or
    absent, and the events they attended."""
    return my_attendance(user.user_id, run_id)


@router.get("/scorecard/me", response_model=StudentScorecardResponse)
def my_scorecard_route(
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
    user: UserContext = Depends(get_current_user),
):
    """The caller's attendance scorecard (separate course & event figures, no ranking)."""
    return get_my_scorecard(user.user_id, ec_year=ec_year)


@router.get(
    "/scorecard/students/{student_id}",
    response_model=StudentScorecardResponse,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def student_scorecard_route(
    student_id: str,
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
):
    """Staff view of one student's attendance scorecard."""
    return get_student_scorecard_by_student_id(student_id, ec_year=ec_year)


@router.get(
    "/analytics/runs/{run_id}",
    response_model=RunAttendanceAnalyticsResponse,
    dependencies=[Depends(require_role("admin", "course_manager", "qr-moderator"))],
)
def run_attendance_analytics_route(run_id: str):
    """Per-week turnout and alphabetical per-student breakdown for one course run."""
    return get_run_attendance_analytics(run_id)


@router.get(
    "/analytics/overview",
    response_model=AttendanceOverviewResponse,
    dependencies=[Depends(require_role("admin", "course_manager", "qr-moderator"))],
)
def attendance_overview_route(
    ec_year: Optional[int] = Query(None, ge=1990, le=2200),
    batch_year: Optional[int] = Query(None, ge=1990, le=2200),
):
    """Staff attendance overview for an E.C. year (and optional batch), separate course & event totals."""
    return get_attendance_overview(ec_year=ec_year, batch_year=batch_year)


@router.get(
    "",
    response_model=AttendanceQueryResponse,
    dependencies=[Depends(require_role("admin", "qr-moderator", "course_manager"))],
)
def list_attendance_route(
    run_id: Optional[str] = Query(None, description="Records counted for this course run"),
    course_id: Optional[str] = Query(None),
    course_offering_id: Optional[str] = Query(None),
    event_id: Optional[str] = Query(None),
    student_id: Optional[str] = Query(None),
    week_id: Optional[str] = Query(None),
    cursor: Optional[str] = Query(None),
    limit: int = Query(50, le=100),
):
    """Staff list. Give exactly one of run_id, course_id, course_offering_id or event_id."""
    return list_attendance(
        run_id=run_id,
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
    dependencies=[Depends(require_role("admin", "qr-moderator", "course_manager"))],
)
def generate_offering_qr(offering_id: str):
    """Generate a QR code for a specific course offering attendance window."""
    return generate_qr_code_for_offering(offering_id)


@router.get("/qr/event/{event_id}", response_model=QRCodeResponse, dependencies=[Depends(require_role("admin", "qr-moderator"))])
def generate_event_qr(event_id: str):
    """Generate a QR code for event attendance tracking."""
    return generate_qr_code_for_event(event_id)


@router.delete(
    "/{record_id}",
    status_code=204,
    dependencies=[Depends(require_role("admin", "qr-moderator", "course_manager"))],
)
def undo_attendance(record_id: str, user: UserContext = Depends(get_current_user)):
    """Undo one attendance record. Event records: admin and qr-moderator only."""
    delete_attendance(user, record_id)
