"""A student's own attendance history: week by week for each run, plus events attended."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from schemas.attendance import AttendanceWeek, EventAttendance, MyAttendanceResponse, RunAttendance
from schemas.course_curriculum import CourseOfferingDetail, CourseWeekDetail
from services.attendance_start import add_held, counted_weeks
from services.course_curriculum.reader import held_weeks
from services.utils import get_student_id_by_userid

_OFFERING_COLUMNS = (
    "id,course_id,run_id,label,cohort,meeting_day,meeting_time,timezone,"
    "attendance_window_minutes,release_offset_minutes,created_at,updated_at"
)
_WEEK_COLUMNS = "id,offering_id,week_number,title,notes,is_published,released_at,created_at"


def my_attendance(user_id: str, run_id: Optional[str] = None) -> MyAttendanceResponse:
    """The caller's attendance in every run they're registered in (or one run), plus events.

    A week appears once it is held (see held_weeks), if the student was registered by then,
    or once the student has a record for it; it counts once per run-week whichever offering the student attended.
    """
    student_id = get_student_id_by_userid(user_id)
    if not student_id:
        raise HTTPException(status_code=404, detail="student_profile_not_found")

    sb = get_supabase_client()
    enrollments = sb.table("course_enrollments").select("run_id,enrolled_at").eq("student_id", student_id).execute().data or []
    registered_at = {row["run_id"]: row.get("enrolled_at") for row in enrollments if row.get("run_id")}
    run_ids = sorted(registered_at)
    if run_id is not None:
        if run_id not in run_ids:
            raise HTTPException(status_code=404, detail="not_registered")
        run_ids = [run_id]

    records = sb.table("attendance").select("*").eq("student_id", student_id).execute().data or []
    runs = _runs(sb, registered_at, run_ids, [row for row in records if row.get("run_id") in run_ids])
    events = [] if run_id is not None else _events(sb, [row for row in records if row.get("event_id")])
    return MyAttendanceResponse(runs=runs, events=events)


def _runs(
    sb, registered_at: Dict[str, Any], run_ids: List[str], records: List[Dict[str, Any]]
) -> List[RunAttendance]:
    if not run_ids:
        return []
    runs = sb.table("course_runs").select("id,course_id,ec_year,batch_year,status").in_("id", run_ids).execute().data or []
    course_ids = sorted({run["course_id"] for run in runs})
    titles = {
        row["id"]: row.get("title")
        for row in (sb.table("courses").select("id,title").in_("id", course_ids).execute().data or [])
    }
    offerings = [
        CourseOfferingDetail(**row)
        for row in (
            sb.table("course_offerings").select(_OFFERING_COLUMNS).in_("run_id", run_ids).order("created_at").execute().data
            or []
        )
    ]
    weeks_by_offering: Dict[str, List[CourseWeekDetail]] = defaultdict(list)
    if offerings:
        week_rows = (
            sb.table("course_weeks").select(_WEEK_COLUMNS).in_("offering_id", [o.id for o in offerings]).execute().data
            or []
        )
        for row in week_rows:
            weeks_by_offering[row["offering_id"]].append(CourseWeekDetail(**row))

    now = clock.now()
    held: Dict[str, Dict[int, datetime]] = defaultdict(dict)
    titles_by_week: Dict[tuple[str, int], Optional[str]] = {}
    for offering in offerings:
        weeks = weeks_by_offering.get(offering.id, [])
        add_held(held[offering.run_id], held_weeks(offering, weeks, now))
        for week in weeks:
            # The first offering (by creation) with a title names the week.
            if titles_by_week.get((offering.run_id, week.week_number)) is None:
                titles_by_week[(offering.run_id, week.week_number)] = week.title

    present: Dict[tuple[str, int], Dict[str, Any]] = {}
    for row in records:
        if row.get("week_number") is not None:
            present[(row["run_id"], row["week_number"])] = row

    result: List[RunAttendance] = []
    for run in runs:
        rid = run["id"]
        numbers = counted_weeks(held[rid], registered_at.get(rid)) | {number for (r, number) in present if r == rid}
        weeks_out: List[AttendanceWeek] = []
        for number in sorted(numbers):
            row = present.get((rid, number))
            weeks_out.append(
                AttendanceWeek(
                    week_number=number,
                    title=titles_by_week.get((rid, number)),
                    present=row is not None,
                    timestamp=row.get("timestamp") if row else None,
                    method=row.get("method") if row else None,
                    course_offering_id=row.get("course_offering_id") if row else None,
                )
            )
        result.append(
            RunAttendance(
                run_id=rid,
                course_id=run["course_id"],
                course_title=titles.get(run["course_id"]),
                ec_year=run["ec_year"],
                batch_year=run.get("batch_year"),
                status=run["status"],
                weeks=weeks_out,
                week_count=len(weeks_out),
                present_count=sum(1 for week in weeks_out if week.present),
            )
        )
    result.sort(key=lambda r: (-r.ec_year, r.course_title or "", r.run_id))
    return result


def _events(sb, records: List[Dict[str, Any]]) -> List[EventAttendance]:
    # A later record for the same event is a duplicate kept as history (duplicate_of set).
    counted = [row for row in records if not row.get("duplicate_of")]
    if not counted:
        return []
    events = {
        row["id"]: row
        for row in (
            sb.table("events").select("id,title,starts_at").in_("id", sorted({r["event_id"] for r in counted})).execute().data
            or []
        )
    }
    out = [
        EventAttendance(
            event_id=row["event_id"],
            title=events.get(row["event_id"], {}).get("title"),
            starts_at=events.get(row["event_id"], {}).get("starts_at"),
            timestamp=row["timestamp"],
            method=row.get("method") or "manual",
        )
        for row in counted
    ]
    out.sort(key=lambda e: e.starts_at or e.timestamp, reverse=True)
    return out
