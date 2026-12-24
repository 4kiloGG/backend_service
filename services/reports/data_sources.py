"""Fixed report data sources and query builders (Q36).

Attendance reports strictly preserve Q30 invariants: separate course and event
figures only, no combined score, no ranking, sorted alphabetically by student name.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from fastapi import HTTPException

from core import clock
from schemas.reports import ReportColumnMeta, ReportDataSourceMeta, ReportDataSourceName
from schemas.course_curriculum import CourseOfferingDetail, CourseWeekDetail
from services.attendance_history import _OFFERING_COLUMNS, _WEEK_COLUMNS
from services.course_curriculum.reader import held_week_numbers
from utils.ethiopian_calendar import ethiopian_year, student_batch_year, student_year_of_study

DATA_SOURCES: Dict[ReportDataSourceName, ReportDataSourceMeta] = {
    "attendance": ReportDataSourceMeta(
        key="attendance",
        label="Attendance",
        description=(
            "Separate course and event attendance figures per student (no combined score or ranking). "
            "Graduates are included for past years; set include_graduated to choose."
        ),
        columns=[
            ReportColumnMeta(key="member_id", label="Member ID"),
            ReportColumnMeta(key="full_name", label="Full Name"),
            ReportColumnMeta(key="batch_year", label="Batch (E.C.)"),
            ReportColumnMeta(key="year_of_study", label="Year of Study"),
            ReportColumnMeta(key="course_runs_enrolled", label="Course Runs"),
            ReportColumnMeta(key="course_meetings_held", label="Course Meetings Held"),
            ReportColumnMeta(key="course_meetings_attended", label="Course Meetings Attended"),
            ReportColumnMeta(key="course_attendance_rate_pct", label="Course Rate (%)"),
            ReportColumnMeta(key="events_held", label="Events Held"),
            ReportColumnMeta(key="events_attended", label="Events Attended"),
            ReportColumnMeta(key="event_attendance_rate_pct", label="Event Rate (%)"),
        ],
        filters=["ec_year", "batch_year", "include_graduated"],
    ),
    "students": ReportDataSourceMeta(
        key="students",
        label="Students & Batches",
        description="Fellowship students with member ID, batch, year of study, status, and graduation info.",
        columns=[
            ReportColumnMeta(key="member_id", label="Member ID"),
            ReportColumnMeta(key="full_name", label="Full Name"),
            ReportColumnMeta(key="department", label="Department"),
            ReportColumnMeta(key="batch_year", label="Batch (E.C.)"),
            ReportColumnMeta(key="year_of_study", label="Year of Study"),
            ReportColumnMeta(key="joined_on", label="Joined On"),
            ReportColumnMeta(key="account_status", label="Status"),
            ReportColumnMeta(key="graduated_ec_year", label="Graduated (E.C.)"),
            ReportColumnMeta(key="telegram_username", label="Telegram"),
        ],
        filters=["batch_year", "account_status", "department"],
    ),
    "courses": ReportDataSourceMeta(
        key="courses",
        label="Courses & Runs",
        description="Course runs with dates, extensions, status, registration counts, and completion counts.",
        columns=[
            ReportColumnMeta(key="course_code", label="Code"),
            ReportColumnMeta(key="course_title", label="Course"),
            ReportColumnMeta(key="ec_year", label="E.C. Year"),
            ReportColumnMeta(key="batch_year", label="Batch (E.C.)"),
            ReportColumnMeta(key="starts_on", label="Starts On"),
            ReportColumnMeta(key="ends_on", label="Ends On"),
            ReportColumnMeta(key="extended_until", label="Extended Until"),
            ReportColumnMeta(key="status", label="Status"),
            ReportColumnMeta(key="registered_count", label="Registered"),
            ReportColumnMeta(key="completed_count", label="Completed"),
        ],
        filters=["ec_year", "batch_year", "status"],
    ),
    "families": ReportDataSourceMeta(
        key="families",
        label="Families",
        description="Fellowship families with active member counts and current father/mother leaders.",
        columns=[
            ReportColumnMeta(key="code", label="Code"),
            ReportColumnMeta(key="name", label="Family Name"),
            ReportColumnMeta(key="active", label="Active"),
            ReportColumnMeta(key="member_count", label="Active Members"),
            ReportColumnMeta(key="father_name", label="Father"),
            ReportColumnMeta(key="mother_name", label="Mother"),
        ],
        filters=["active"],
    ),
    "events": ReportDataSourceMeta(
        key="events",
        label="Events",
        description="Fellowship events with event type, schedule, location, and attendee counts.",
        columns=[
            ReportColumnMeta(key="title", label="Title"),
            ReportColumnMeta(key="event_type_name", label="Event Type"),
            ReportColumnMeta(key="starts_at", label="Starts At"),
            ReportColumnMeta(key="ends_at", label="Ends At"),
            ReportColumnMeta(key="location", label="Location"),
            ReportColumnMeta(key="attendee_count", label="Attendees"),
        ],
        filters=["ec_year", "event_type_id"],
    ),
}


def resolve_columns(
    data_source: ReportDataSourceName,
    requested: Optional[List[str]],
) -> List[ReportColumnMeta]:
    meta = DATA_SOURCES[data_source]
    allowed_map = {c.key: c for c in meta.columns}
    if not requested:
        return list(meta.columns)
    unknown = [key for key in requested if key not in allowed_map]
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown column(s) for {data_source}: {', '.join(unknown)}",
        )
    # Preserve order and deduplicate
    seen: set[str] = set()
    selected: List[ReportColumnMeta] = []
    for key in requested:
        if key not in seen:
            seen.add(key)
            selected.append(allowed_map[key])
    return selected


def _full_name(student: Optional[Dict[str, Any]]) -> str:
    if not student:
        return ""
    return f"{(student.get('first_name') or '').strip()} {(student.get('last_name') or '').strip()}".strip()


def _as_optional_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail=f"Invalid integer filter value: {value}")


def _as_optional_bool(value: Any) -> Optional[bool]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "1", "yes"):
        return True
    if text in ("false", "0", "no"):
        return False
    raise HTTPException(status_code=422, detail=f"Invalid boolean filter value: {value}")


def _parse_dt(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _rate_pct(present: int, total: int) -> Optional[float]:
    return round(present / total * 100.0, 1) if total > 0 else None


PAGE_SIZE = 1000  # PostgREST returns at most 1,000 rows per request


def _read_all(make_query: Callable[[], Any]) -> List[Dict[str, Any]]:
    """Every row of a query, page by page. ``make_query`` builds a fresh query for each page."""
    rows: List[Dict[str, Any]] = []
    while True:
        page = make_query().order("id").range(len(rows), len(rows) + PAGE_SIZE - 1).execute().data or []
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows


def _fetch_attendance(sb, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Same figures as each student's scorecard, computed for everyone from a fixed set of queries."""
    ec_year = _as_optional_int(filters.get("ec_year"))
    batch_filter = _as_optional_int(filters.get("batch_year"))
    now = clock.now()
    current_ec = ethiopian_year(now.date())
    include_graduated = _as_optional_bool(filters.get("include_graduated"))
    if include_graduated is None:
        # A past year counts the people who were students then, including those graduated since.
        include_graduated = ec_year is not None and ec_year < current_ec
    statuses = ["active", "graduated"] if include_graduated else ["active"]

    students = _read_all(lambda: sb.table("students").select("*").in_("account_verified", statuses))
    enrollments = _read_all(lambda: sb.table("course_enrollments").select("id,student_id,run_id"))
    run_year = {
        str(r["id"]): _as_optional_int(r.get("ec_year"))
        for r in _read_all(lambda: sb.table("course_runs").select("id,ec_year"))
    }
    offerings = [
        CourseOfferingDetail(**row)
        for row in _read_all(lambda: sb.table("course_offerings").select(_OFFERING_COLUMNS))
        if row.get("run_id")
    ]
    weeks_by_offering: Dict[str, List[CourseWeekDetail]] = defaultdict(list)
    for row in _read_all(lambda: sb.table("course_weeks").select(_WEEK_COLUMNS)):
        weeks_by_offering[str(row["offering_id"])].append(CourseWeekDetail(**row))
    held: Dict[str, set] = defaultdict(set)
    for offering in offerings:
        held[str(offering.run_id)] |= held_week_numbers(offering, weeks_by_offering.get(str(offering.id), []), now)

    records = _read_all(
        lambda: sb.table("attendance").select("id,student_id,run_id,week_number,event_id,duplicate_of,timestamp")
    )
    events = {str(e["id"]): e for e in _read_all(lambda: sb.table("events").select("id,starts_at"))}
    events_held_by_year: Dict[int, int] = defaultdict(int)
    for ev in events.values():
        starts = _parse_dt(ev.get("starts_at"))
        if starts is not None and starts <= now:
            events_held_by_year[ethiopian_year(starts.date())] += 1
    events_held = events_held_by_year.get(ec_year, 0) if ec_year is not None else sum(events_held_by_year.values())

    runs_of: Dict[str, set] = defaultdict(set)
    for enr in enrollments:
        if enr.get("run_id") and str(enr["run_id"]) in run_year:
            runs_of[str(enr["student_id"])].add(str(enr["run_id"]))
    present: Dict[Tuple[str, str], set] = defaultdict(set)
    events_attended: Dict[str, int] = defaultdict(int)
    for rec in records:
        sid = str(rec.get("student_id"))
        if rec.get("run_id") and rec.get("week_number") is not None:
            present[(sid, str(rec["run_id"]))].add(rec["week_number"])
        elif rec.get("event_id") and not rec.get("duplicate_of"):
            ev = events.get(str(rec["event_id"])) or {}
            when = _parse_dt(ev.get("starts_at")) or _parse_dt(rec.get("timestamp"))
            if ec_year is None or (ethiopian_year(when.date()) if when else current_ec) == ec_year:
                events_attended[sid] += 1

    rows: List[Dict[str, Any]] = []
    for student in students:
        sid = str(student["id"])
        b_year = student_batch_year(student, current_ec)
        if batch_filter is not None and b_year != batch_filter:
            continue
        runs = [rid for rid in runs_of.get(sid, ()) if ec_year is None or run_year[rid] == ec_year]
        attended = sum(len(present.get((sid, rid), ())) for rid in runs)
        held_count = sum(len(held.get(rid, set()) | present.get((sid, rid), set())) for rid in runs)
        graduated = student.get("account_verified") == "graduated"
        rows.append(
            {
                "member_id": student.get("member_id"),
                "full_name": _full_name(student),
                "batch_year": b_year,
                "year_of_study": None if graduated else student_year_of_study(student, current_ec),
                "course_runs_enrolled": len(runs),
                "course_meetings_held": held_count,
                "course_meetings_attended": attended,
                "course_attendance_rate_pct": _rate_pct(attended, held_count),
                "events_held": events_held,
                "events_attended": events_attended.get(sid, 0),
                "event_attendance_rate_pct": _rate_pct(events_attended.get(sid, 0), events_held),
            }
        )
    # Alphabetical only — never rank students (Q30).
    rows.sort(key=lambda r: ((r.get("full_name") or "").lower(), r.get("member_id") or ""))
    return rows


def _fetch_students(sb, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    batch_filter = _as_optional_int(filters.get("batch_year"))
    status_filter = filters.get("account_status")
    department_filter = filters.get("department")
    current_ec = ethiopian_year(clock.now().date())

    students = _read_all(lambda: sb.table("students").select("*"))
    rows: List[Dict[str, Any]] = []
    for student in students:
        status = student.get("account_verified") or ""
        if status_filter and str(status) != str(status_filter):
            continue
        if department_filter and str(student.get("department") or "").lower() != str(department_filter).lower():
            continue
        b_year = student_batch_year(student, current_ec)
        if batch_filter is not None and b_year != batch_filter:
            continue
        graduated_ec = student.get("graduated_ec_year")
        year_of_study = None if status == "graduated" else student_year_of_study(student, current_ec)
        rows.append(
            {
                "member_id": student.get("member_id"),
                "full_name": _full_name(student),
                "department": student.get("department"),
                "batch_year": b_year,
                "year_of_study": year_of_study,
                "joined_on": student.get("joined_on"),
                "account_status": status,
                "graduated_ec_year": graduated_ec,
                "telegram_username": student.get("telegram_username"),
            }
        )
    rows.sort(key=lambda r: ((r.get("full_name") or "").lower(), r.get("member_id") or ""))
    return rows


def _fetch_courses(sb, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    ec_year = _as_optional_int(filters.get("ec_year"))
    batch_filter = _as_optional_int(filters.get("batch_year"))
    status_filter = filters.get("status")

    courses = _read_all(lambda: sb.table("courses").select("id,code,title"))
    course_map = {str(c["id"]): c for c in courses if c.get("id")}

    runs = _read_all(lambda: sb.table("course_runs").select("*"))
    enrollments = _read_all(lambda: sb.table("course_enrollments").select("id,run_id,completed_at"))
    reg_counts: Dict[str, int] = defaultdict(int)
    comp_counts: Dict[str, int] = defaultdict(int)
    for enr in enrollments:
        rid = enr.get("run_id")
        if not rid:
            continue
        key = str(rid)
        reg_counts[key] += 1
        if enr.get("completed_at"):
            comp_counts[key] += 1

    rows: List[Dict[str, Any]] = []
    for run in runs:
        if ec_year is not None and _as_optional_int(run.get("ec_year")) != ec_year:
            continue
        run_batch = _as_optional_int(run.get("batch_year"))
        if batch_filter is not None and run_batch != batch_filter:
            continue
        if status_filter and str(run.get("status") or "") != str(status_filter):
            continue
        course = course_map.get(str(run.get("course_id") or "")) or {}
        run_id = str(run.get("id") or "")
        rows.append(
            {
                "course_code": course.get("code"),
                "course_title": course.get("title"),
                "ec_year": run.get("ec_year"),
                "batch_year": run.get("batch_year"),
                "starts_on": run.get("starts_on"),
                "ends_on": run.get("ends_on"),
                "extended_until": run.get("extended_until"),
                "status": run.get("status"),
                "registered_count": reg_counts.get(run_id, 0),
                "completed_count": comp_counts.get(run_id, 0),
            }
        )
    rows.sort(key=lambda r: (-(r.get("ec_year") or 0), str(r.get("course_code") or "").lower()))
    return rows


def _fetch_families(sb, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    active_filter = _as_optional_bool(filters.get("active"))

    families = _read_all(lambda: sb.table("families").select("id,code,name,active"))
    members = _read_all(
        lambda: sb.table("family_members").select("id,family_id,student_id,role,left_at").is_("left_at", None)
    )
    students = _read_all(lambda: sb.table("students").select("id,first_name,last_name"))
    student_names = {str(s["id"]): _full_name(s) for s in students if s.get("id")}

    member_counts: Dict[str, int] = defaultdict(int)
    fathers: Dict[str, str] = {}
    mothers: Dict[str, str] = {}
    for mem in members:
        if mem.get("left_at") is not None:
            continue
        fid = str(mem.get("family_id") or "")
        sid = str(mem.get("student_id") or "")
        member_counts[fid] += 1
        role = str(mem.get("role") or "").lower()
        if role == "father" and sid in student_names:
            fathers[fid] = student_names[sid]
        elif role == "mother" and sid in student_names:
            mothers[fid] = student_names[sid]

    rows: List[Dict[str, Any]] = []
    for fam in families:
        is_active = bool(fam.get("active", True))
        if active_filter is not None and is_active != active_filter:
            continue
        fid = str(fam.get("id") or "")
        rows.append(
            {
                "code": fam.get("code"),
                "name": fam.get("name"),
                "active": is_active,
                "member_count": member_counts.get(fid, 0),
                "father_name": fathers.get(fid),
                "mother_name": mothers.get(fid),
            }
        )
    rows.sort(key=lambda r: str(r.get("code") or "").lower())
    return rows


def _fetch_events(sb, filters: Dict[str, Any]) -> List[Dict[str, Any]]:
    ec_year = _as_optional_int(filters.get("ec_year"))
    event_type_filter = filters.get("event_type_id")

    events = _read_all(lambda: sb.table("events").select("*"))
    event_types = _read_all(lambda: sb.table("event_types").select("id,name"))
    type_names = {str(t["id"]): t.get("name") for t in event_types if t.get("id")}

    attendance = _read_all(lambda: sb.table("attendance").select("id,event_id,duplicate_of"))
    attendee_counts: Dict[str, int] = defaultdict(int)
    for rec in attendance:
        eid = rec.get("event_id")
        if eid and not rec.get("duplicate_of"):  # repeat check-ins are kept as history only
            attendee_counts[str(eid)] += 1

    rows: List[Dict[str, Any]] = []
    for ev in events:
        if event_type_filter and str(ev.get("event_type_id") or "") != str(event_type_filter):
            continue
        starts_dt = _parse_dt(ev.get("starts_at"))
        if ec_year is not None:
            if starts_dt is None or ethiopian_year(starts_dt.date()) != ec_year:
                continue
        eid = str(ev.get("id") or "")
        et_id = ev.get("event_type_id")
        rows.append(
            {
                "title": ev.get("title"),
                "event_type_name": type_names.get(str(et_id)) if et_id else None,
                "starts_at": ev.get("starts_at"),
                "ends_at": ev.get("ends_at"),
                "location": ev.get("location"),
                "attendee_count": attendee_counts.get(eid, 0),
            }
        )
    rows.sort(key=lambda r: str(r.get("starts_at") or ""), reverse=True)
    return rows


_FETCHERS = {
    "attendance": _fetch_attendance,
    "students": _fetch_students,
    "courses": _fetch_courses,
    "families": _fetch_families,
    "events": _fetch_events,
}


def fetch_report_rows(
    sb,
    data_source: ReportDataSourceName,
    columns: Optional[List[str]] = None,
    filters: Optional[Dict[str, Any]] = None,
) -> Tuple[List[ReportColumnMeta], List[Dict[str, Any]]]:
    resolved_cols = resolve_columns(data_source, columns)
    rows = _FETCHERS[data_source](sb, filters or {})
    return resolved_cols, rows
