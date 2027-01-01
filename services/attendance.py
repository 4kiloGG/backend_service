from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.metrics import record_event
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all_in
from schemas.event import stored_event_times
from schemas.attendance import (
    AttendanceCreateManualRequest,
    AttendanceCreateQRRequest,
    AttendanceQueryResponse,
    AttendanceResponse,
    ManualMarkResult,
    QRCodeResponse,
)
from services import attendance_qr
from services.course_curriculum import get_current_session_window
from services.utils import get_student_id_by_userid
from security.authz import UserContext
from utils.cursor import apply_cursor, decode_timestamp_cursor, encode_timestamp_cursor
from utils.qr_image import qr_png_base64

# Who may mark and undo event attendance; course managers work only with courses.
EVENT_STAFF = ("admin", "qr-moderator")


def _ensure_target_exists(kind: str, target_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    if kind == "course":
        table, columns = "courses", "id"
    elif kind == "event":
        table, columns = "events", "id,starts_at,ends_at,qr_opens_at,qr_closes_at"
    elif kind == "offering":
        table, columns = "course_offerings", "id,course_id,run_id"
    else:
        raise HTTPException(status_code=400, detail="invalid_target_kind")

    resp = sb.table(table).select(columns).eq("id", target_id).limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail=f"{kind}_not_found")
    return rows[0]


def _find_existing_attendance(
    student_id: str,
    *,
    course_id: Optional[str],
    event_id: Optional[str],
    course_offering_id: Optional[str],
    week_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    sb = get_supabase_client()
    query = sb.table("attendance").select("*").eq("student_id", student_id)
    if course_id:
        query = query.eq("course_id", course_id)
    if event_id:
        query = query.eq("event_id", event_id)
    if course_offering_id:
        query = query.eq("course_offering_id", course_offering_id)
    if week_id:
        query = query.eq("week_id", week_id)
    resp = query.limit(1).execute()
    rows = resp.data if isinstance(resp.data, list) else ([resp.data] if resp.data else [])
    return rows[0] if rows else None


def _parse_timestamp(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        parsed = value.replace("Z", "+00:00")
        return datetime.fromisoformat(parsed)
    return datetime.now(timezone.utc)


def _attendance_response(row: Dict[str, Any], method: str) -> AttendanceResponse:
    return AttendanceResponse(
        id=str(row.get("id")),
        student_id=str(row.get("student_id")),
        course_id=row.get("course_id"),
        course_offering_id=row.get("course_offering_id"),
        event_id=row.get("event_id"),
        week_id=row.get("week_id"),
        run_id=row.get("run_id"),
        week_number=row.get("week_number"),
        timestamp=_parse_timestamp(row.get("timestamp")),
        method=method,  # type: ignore[arg-type]
        recorded_by=row.get("recorded_by"),
    )


def mark_attendance_qr(user_id: str, payload: AttendanceCreateQRRequest) -> AttendanceResponse:
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_profile_not_found")

    # The student is always the caller; a student_id sent by older app builds is ignored.
    kind, target_id = attendance_qr.verify(payload.qr_code)
    target_row = _ensure_target_exists(kind, target_id)
    if kind == "offering":
        return _check_in_offering(student_id, target_row)
    return _check_in_event(student_id, target_row)


def _check_in_offering(student_id: str, offering: Dict[str, Any]) -> AttendanceResponse:
    """Check a student in for this week's meeting of an offering.

    Checks, in order: the run isn't completed, the student is registered in it, the
    attendance window is open, and a Course Week resolves for the meeting. A student
    counts once per run-week, whichever offering of the run they attend.
    """
    run_id = offering.get("run_id")
    run = _load_run(run_id) if run_id else None
    if run and run.get("status") == "completed":
        raise HTTPException(status_code=409, detail="run_completed")
    # An offering outside any run has nobody registered in it.
    if not run or not _is_registered(student_id, run_id):
        raise HTTPException(status_code=403, detail="not_registered")

    window = get_current_session_window(offering["id"], user_role="student", reference_time=clock.now())
    if not window.window_open:
        raise HTTPException(status_code=403, detail="attendance_window_closed")
    week = window.week.week if window.week else None
    if week is None:
        raise HTTPException(status_code=409, detail="no_course_week")
    if _week_used_at_earlier_meeting(offering["id"], week.id, window.window_starts_at):
        raise HTTPException(status_code=409, detail="week_not_published")

    row = {
        "student_id": student_id,
        "course_id": offering.get("course_id"),
        "course_offering_id": offering["id"],
        "week_id": week.id,
        "run_id": run_id,
        "week_number": week.week_number,
        "event_id": None,
        "recorded_by": None,
    }

    record, made = _insert_once(
        lambda: _existing_run_week_record(student_id, run_id, week.week_number),
        row,
        method="qr",
    )

    if made:
        record_event("attendance_qr_success")
    else:
        record_event("attendance_qr_duplicate")

    return _attendance_response(record, method=record.get("method") or "qr")


def _check_in_event(student_id: str, event: Dict[str, Any]) -> AttendanceResponse:
    """Check a student in for an event while its QR window is live, once per event."""
    event_id = event["id"]
    _starts, _ends, qr_opens_at, qr_closes_at = stored_event_times(event)

    if not qr_opens_at <= clock.now() < qr_closes_at:
        raise HTTPException(status_code=403, detail="event_qr_not_live")

    row = {
        "student_id": student_id,
        "course_id": None,
        "course_offering_id": None,
        "week_id": None,
        "event_id": event_id,
        "recorded_by": None,
    }

    record, made = _insert_once(
        lambda: _find_existing_attendance(
            student_id,
            course_id=None,
            event_id=event_id,
            course_offering_id=None,
        ),
        row,
        method="qr",
    )

    if made:
        record_event("attendance_qr_success")
    else:
        record_event("attendance_qr_duplicate")

    return _attendance_response(record, method=record.get("method") or "qr")

def _load_run(run_id: str) -> Optional[Dict[str, Any]]:
    sb = get_supabase_client()
    rows = sb.table("course_runs").select("id,status").eq("id", run_id).limit(1).execute().data or []
    return rows[0] if rows else None


def _is_registered(student_id: str, run_id: str) -> bool:
    sb = get_supabase_client()
    rows = (
        sb.table("course_enrollments")
        .select("id")
        .eq("run_id", run_id)
        .eq("student_id", student_id)
        .limit(1)
        .execute()
        .data
    )
    return bool(rows)


def _week_used_at_earlier_meeting(offering_id: str, week_id: str, window_starts_at: datetime) -> bool:
    """Whether students already scanned in for this week before the current meeting's window.

    If so, the newest published week is last meeting's, and this meeting's isn't published
    yet. A week nobody scanned for (a holiday, or published early) still counts.
    """
    rows = (
        get_supabase_client().table("attendance")
        .select("id")
        .eq("course_offering_id", offering_id)
        .eq("week_id", week_id)
        .eq("method", "qr")
        .lt("timestamp", window_starts_at.isoformat())
        .limit(1)
        .execute()
        .data
    )
    return bool(rows)


def _existing_run_week_record(student_id: str, run_id: str, week_number: int) -> Optional[Dict[str, Any]]:
    sb = get_supabase_client()
    rows = (
        sb.table("attendance")
        .select("*")
        .eq("student_id", student_id)
        .eq("run_id", run_id)
        .eq("week_number", week_number)
        .limit(1)
        .execute()
        .data
    )
    return rows[0] if rows else None


def _insert_attendance(row: Dict[str, Any]) -> Dict[str, Any]:
    resp = get_supabase_client().table("attendance").insert(row).execute()
    created = resp.data[0] if isinstance(resp.data, list) and resp.data else resp.data
    if not created:
        raise HTTPException(status_code=500, detail="attendance_insert_failed")
    return created


def mark_attendance_manual(user: UserContext, payload: AttendanceCreateManualRequest) -> List[ManualMarkResult]:
    """Mark students present by hand for one week of an offering, or for an event.

    Each student gets an outcome. For an offering the student must be registered in its
    run, and counts once per run-week whichever offering or method marked them; for an
    event, once per event. ``recorded_by`` is the caller.
    """
    if payload.event_id:
        if user.role not in EVENT_STAFF:
            raise HTTPException(status_code=403, detail="insufficient_role")
        _ensure_target_exists("event", payload.event_id)
        place: Any = _EventPlace(payload.event_id)
    else:
        place = _week_place(payload.course_offering_id, payload.week_id)

    sb = get_supabase_client()
    requested = list(dict.fromkeys(payload.student_ids))
    known = {row["id"] for row in read_all_in(lambda: sb.table("students").select("id"), "id", requested)}
    registered = place.registered(sb, requested)

    results: List[ManualMarkResult] = []
    for sid in payload.student_ids:
        if sid not in known:
            results.append(ManualMarkResult(student_id=sid, outcome="student_not_found"))
        elif sid not in registered:
            results.append(ManualMarkResult(student_id=sid, outcome="not_registered"))
        else:
            row, made = place.mark(sid, recorded_by=user.user_id)
            results.append(
                ManualMarkResult(
                    student_id=sid,
                    outcome="marked" if made else "already_marked",
                    record=_attendance_response(row, method=row.get("method") or "manual"),
                )
            )
    record_event("attendance_manual_processed")
    return results


class _EventPlace:
    """Manual marks for an event: anyone may be marked, once per event."""

    def __init__(self, event_id: str):
        self.event_id = event_id

    def registered(self, _sb, student_ids: List[str]) -> set:
        return set(student_ids)

    def existing(self, student_id: str) -> Optional[Dict[str, Any]]:
        return _existing_event_record(student_id, self.event_id)

    def mark(self, student_id: str, *, recorded_by: str) -> Tuple[Dict[str, Any], bool]:
        return _insert_once(
            lambda: self.existing(student_id),
            {
                "student_id": student_id, "event_id": self.event_id, "course_id": None,
                "course_offering_id": None, "week_id": None, "run_id": None, "week_number": None,
                "recorded_by": recorded_by,
            },
        )


class _WeekPlace:
    """Manual marks for one Course Week of an offering: registered students, once per run-week."""

    def __init__(self, offering: Dict[str, Any], week: Dict[str, Any]):
        self.offering, self.week = offering, week
        self.run_id = offering.get("run_id")

    def registered(self, sb, student_ids: List[str]) -> set:
        if not self.run_id:
            return set()  # an offering outside any run has nobody registered in it
        rows = read_all_in(
            lambda: sb.table("course_enrollments").select("student_id").eq("run_id", self.run_id),
            "student_id", student_ids,
        )
        return {row["student_id"] for row in rows}

    def existing(self, student_id: str) -> Optional[Dict[str, Any]]:
        return _existing_run_week_record(student_id, self.run_id, self.week["week_number"])

    def mark(self, student_id: str, *, recorded_by: str) -> Tuple[Dict[str, Any], bool]:
        return _insert_once(
            lambda: self.existing(student_id),
            {
                "student_id": student_id, "course_id": self.offering.get("course_id"),
                "course_offering_id": self.offering["id"], "event_id": None, "week_id": self.week["id"],
                "run_id": self.run_id, "week_number": self.week["week_number"], "recorded_by": recorded_by,
            },
        )


def _week_place(offering_id: str, week_id: str) -> _WeekPlace:
    offering = _ensure_target_exists("offering", offering_id)
    sb = get_supabase_client()
    weeks = sb.table("course_weeks").select("id,offering_id,week_number").eq("id", week_id).limit(1).execute().data or []
    if not weeks or weeks[0].get("offering_id") != offering["id"]:
        raise HTTPException(status_code=400, detail="week_not_in_offering")
    _refuse_completed_run(offering.get("run_id"))
    return _WeekPlace(offering, weeks[0])


def _refuse_completed_run(run_id: Optional[str]) -> None:
    """A completed run's attendance is read-only history."""
    run = _load_run(run_id) if run_id else None
    if run and run.get("status") == "completed":
        raise HTTPException(status_code=409, detail="run_completed")


def _existing_event_record(student_id: str, event_id: str) -> Optional[Dict[str, Any]]:
    rows = (
        get_supabase_client().table("attendance").select("*").eq("student_id", student_id).eq("event_id", event_id)
        .is_("duplicate_of", "null").limit(1).execute().data or []
    )
    return rows[0] if rows else None



def _insert_once(
    find_existing,
    row: Dict[str, Any],
    method: str = "manual",
) -> Tuple[Dict[str, Any], bool]:
    """Insert an attendance record unless one already counts; returns (record, made)."""
    existing = find_existing()
    if existing:
        return existing, False

    try:
        return _insert_attendance({
            **row,
            "timestamp": clock.now().isoformat(),
            "method": method,
        }), True
    except APIError as exc:
        if getattr(exc, "code", None) != "23505":
            raise

        again = find_existing()  # A parallel mark or scan counted it first.
        if not again:
            raise

        return again, False



def delete_attendance(user: UserContext, record_id: str) -> None:
    """Undo one attendance record (QR or manual); staff roles as for marking its target.

    Removing an event record also removes repeats kept as history for it, since the
    student wasn't there. A completed run's records are read-only.
    """
    sb = get_supabase_client()
    rows = sb.table("attendance").select("*").eq("id", record_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=404, detail="attendance_not_found")
    row = rows[0]
    if row.get("event_id") and user.role not in EVENT_STAFF:
        raise HTTPException(status_code=403, detail="insufficient_role")
    run_id = row.get("run_id")
    if not run_id and row.get("course_offering_id"):
        offering = sb.table("course_offerings").select("run_id").eq("id", row["course_offering_id"]).limit(1).execute().data
        run_id = (offering or [{}])[0].get("run_id")
    _refuse_completed_run(run_id)

    sb.table("attendance").delete().eq("id", record_id).execute()
    if row.get("event_id") and not row.get("duplicate_of"):
        sb.table("attendance").delete().eq("duplicate_of", record_id).execute()
    record_event("attendance_deleted")


def list_attendance(
    *,
    run_id: Optional[str] = None,
    course_id: Optional[str] = None,
    course_offering_id: Optional[str] = None,
    event_id: Optional[str] = None,
    student_id: Optional[str] = None,
    week_id: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 50,
) -> AttendanceQueryResponse:
    provided = [bool(run_id), bool(course_id), bool(course_offering_id), bool(event_id)]
    if provided.count(True) != 1:
        raise HTTPException(status_code=400, detail="provide_exactly_one_of_run_course_offering_or_event")

    sb = get_supabase_client()
    query = sb.table("attendance").select(
        "id,student_id,course_id,course_offering_id,event_id,week_id,run_id,week_number,timestamp,method,recorded_by"
    )
    if run_id:
        query = query.eq("run_id", run_id)
    if course_id:
        query = query.eq("course_id", course_id)
    if course_offering_id:
        query = query.eq("course_offering_id", course_offering_id)
    if event_id:
        query = query.eq("event_id", event_id)
    if student_id:
        query = query.eq("student_id", student_id)
    if week_id:
        query = query.eq("week_id", week_id)
    if cursor:
        before, before_id = decode_timestamp_cursor(cursor)
        if before_id is None:  # a cursor from before ids were added: time only
            query = query.lt("timestamp", before)
        else:
            query = apply_cursor(query, "timestamp", "id", before, before_id)

    resp = query.order("timestamp", desc=True).order("id", desc=True).limit(limit + 1).execute()
    rows = resp.data or []
    has_more = len(rows) > limit
    rows = rows[:limit]
    # The next page starts after the last record returned, ties broken by id.
    next_cursor = encode_timestamp_cursor(rows[-1]["timestamp"], rows[-1]["id"]) if has_more else None

    students = {
        str(row["id"]): row
        for row in read_all_in(
            lambda: sb.table("students").select("id,first_name,last_name,member_id"),
            "id",
            [row["student_id"] for row in rows],
        )
    }
    records = []
    for row in rows:
        record = _attendance_response(row, method=row.get("method", "manual"))
        student = students.get(record.student_id, {})
        name = f"{student.get('first_name') or ''} {student.get('last_name') or ''}".strip()
        record.student_name, record.member_id = name or None, student.get("member_id")
        records.append(record)
    return AttendanceQueryResponse(records=records, next_cursor=next_cursor, has_more=has_more)


def _generate_qr_image(payload: str) -> str:
    return qr_png_base64(payload)


def generate_qr_code_for_course(course_id: str) -> QRCodeResponse:
    """Retired: a course QR registers students in a course run, it never takes attendance.

    Use GET /course-runs/{run_id}/registration-qr for registration and the offering QR for attendance.
    """
    raise HTTPException(status_code=410, detail="use_course_run_registration_qr")


def generate_qr_code_for_offering(offering_id: str) -> QRCodeResponse:
    _ensure_target_exists("offering", offering_id)
    payload, expires_at = attendance_qr.issue("offering", offering_id)
    image = _generate_qr_image(payload)
    record_event("qr_code_generated_offering")
    return QRCodeResponse(
        qr_code=image,
        payload=payload,
        target_type="offering",
        target_id=offering_id,
        expires_at=expires_at,
    )


def generate_qr_code_for_event(event_id: str) -> QRCodeResponse:
    _ensure_target_exists("event", event_id)
    payload, expires_at = attendance_qr.issue("event", event_id)
    image = _generate_qr_image(payload)
    record_event("qr_code_generated_event")
    return QRCodeResponse(
        qr_code=image,
        payload=payload,
        target_type="event",
        target_id=event_id,
        expires_at=expires_at,
    )
