"""Attendance analytics & student scorecard service (Q30).

Separate figures only: no combined score and no ranking.
Reuses held-week logic from `services.course_curriculum.reader` and `services.attendance_history`.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from schemas.attendance_analytics import (
    AttendanceOverviewResponse,
    OverviewCourseRunItem,
    OverviewCourseTotals,
    OverviewEventItem,
    OverviewEventTotals,
    RunAttendanceAnalyticsResponse,
    RunStudentAttendance,
    RunWeekTurnout,
    ScorecardCourseSummary,
    ScorecardEventItem,
    ScorecardEventSummary,
    ScorecardRunItem,
    StudentScorecardResponse,
)
from schemas.course_curriculum import CourseOfferingDetail, CourseWeekDetail
from services.attendance_history import _OFFERING_COLUMNS, _WEEK_COLUMNS, _events as _history_events, _runs as _history_runs
from services.attendance_start import add_held, counted_weeks, parse_dt, started_by
from services.course_curriculum.reader import held_weeks
from utils.ethiopian_calendar import ethiopian_year, student_batch_year, student_year_of_study


def _rate_pct(present: int, total: int) -> Optional[float]:
    if total <= 0:
        return None
    return round((present / total) * 100.0, 1)


def _full_name(student: Optional[Dict[str, Any]]) -> Optional[str]:
    if not student:
        return None
    full = f"{(student.get('first_name') or '').strip()} {(student.get('last_name') or '').strip()}".strip()
    return full or None


def _event_ec_year(row: Dict[str, Any], fallback_ec: int) -> int:
    dt = parse_dt(row.get("starts_at")) or parse_dt(row.get("timestamp"))
    return ethiopian_year(dt.date()) if dt else fallback_ec


def _build_scorecard_for_student(
    sb,
    student: Dict[str, Any],
    ec_year: Optional[int] = None,
) -> StudentScorecardResponse:
    student_id = str(student["id"])
    now = clock.now()
    current_ec = ethiopian_year(now.date())

    enrollments = read_all(
        lambda: sb.table("course_enrollments").select("id,run_id,course_id,completed_at,enrolled_at").eq("student_id", student_id)
    )
    registered_at = {str(e["run_id"]): e.get("enrolled_at") for e in enrollments if e.get("run_id")}
    run_ids = sorted(registered_at)
    completed_by_run = {
        str(e["run_id"]): e.get("completed_at")
        for e in enrollments
        if e.get("run_id")
    }

    records = read_all(lambda: sb.table("attendance").select("*").eq("student_id", student_id))
    run_histories = _history_runs(sb, registered_at, run_ids, [r for r in records if str(r.get("run_id")) in set(run_ids)])
    event_histories = _history_events(sb, [r for r in records if r.get("event_id")])

    all_events = read_all(lambda: sb.table("events").select("id,title,starts_at"))
    attended_event_ids = {str(ev.event_id) for ev in event_histories}
    held_events_by_year: Dict[int, int] = defaultdict(int)
    event_years: Set[int] = set()
    for ev in all_events:
        starts_dt = parse_dt(ev.get("starts_at"))
        if starts_dt is not None and starts_dt <= now:
            yr = ethiopian_year(starts_dt.date())
            if str(ev["id"]) in attended_event_ids or started_by(student.get("created_at"), starts_dt):
                held_events_by_year[yr] += 1
                event_years.add(yr)

    run_years = {r.ec_year for r in run_histories}
    attended_event_years = set()
    for ev in event_histories:
        dt = parse_dt(ev.starts_at) or parse_dt(ev.timestamp)
        if dt:
            attended_event_years.add(ethiopian_year(dt.date()))

    available_ec_years = sorted(run_years | event_years | attended_event_years, reverse=True)

    filtered_runs = [r for r in run_histories if ec_year is None or r.ec_year == ec_year]
    course_items = [
        ScorecardRunItem(
            run_id=r.run_id,
            course_id=r.course_id,
            course_title=r.course_title,
            ec_year=r.ec_year,
            batch_year=r.batch_year,
            status=r.status,
            completed_at=completed_by_run.get(str(r.run_id)),
            present_count=r.present_count,
            week_count=r.week_count,
            attendance_rate_pct=_rate_pct(r.present_count, r.week_count),
        )
        for r in filtered_runs
    ]
    total_present = sum(c.present_count for c in course_items)
    total_held = sum(c.week_count for c in course_items)
    course_summary = ScorecardCourseSummary(
        courses_registered=len(course_items),
        courses_completed=sum(1 for c in course_items if c.completed_at is not None),
        sessions_present=total_present,
        sessions_held=total_held,
        attendance_rate_pct=_rate_pct(total_present, total_held),
        runs=course_items,
    )

    filtered_events = []
    for ev in event_histories:
        dt = parse_dt(ev.starts_at) or parse_dt(ev.timestamp)
        ev_yr = ethiopian_year(dt.date()) if dt else current_ec
        if ec_year is None or ev_yr == ec_year:
            filtered_events.append(
                ScorecardEventItem(
                    event_id=ev.event_id,
                    title=ev.title,
                    starts_at=ev.starts_at,
                    timestamp=ev.timestamp,
                    method=ev.method,
                )
            )
    events_held_count = (
        held_events_by_year.get(ec_year, 0)
        if ec_year is not None
        else sum(held_events_by_year.values())
    )
    event_summary = ScorecardEventSummary(
        events_attended=len(filtered_events),
        events_held=events_held_count,
        attendance_rate_pct=_rate_pct(len(filtered_events), events_held_count),
        events=filtered_events,
    )

    return StudentScorecardResponse(
        student_id=student_id,
        member_id=student.get("member_id"),
        full_name=_full_name(student),
        batch_year=student_batch_year(student, current_ec),
        year_of_study=student_year_of_study(student, current_ec),
        account_status=student.get("account_verified") or "active",
        ec_year=ec_year,
        available_ec_years=available_ec_years,
        course_attendance=course_summary,
        event_attendance=event_summary,
    )


def get_my_scorecard(user_id: str, ec_year: Optional[int] = None) -> StudentScorecardResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,user_id,member_id,first_name,last_name,academic_year,batch_year,account_verified,created_at")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_profile_not_found")
    return _build_scorecard_for_student(sb, rows[0], ec_year=ec_year)


def get_student_scorecard_by_student_id(
    student_id: str,
    ec_year: Optional[int] = None,
) -> StudentScorecardResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,user_id,member_id,first_name,last_name,academic_year,batch_year,account_verified,created_at")
        .eq("id", student_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    return _build_scorecard_for_student(sb, rows[0], ec_year=ec_year)


def _compute_run_analytics(
    sb,
    run: Dict[str, Any],
    course_title: Optional[str],
    now: datetime,
    current_ec: int,
) -> RunAttendanceAnalyticsResponse:
    rid = str(run["id"])
    enrollments = read_all(lambda: sb.table("course_enrollments").select("id,student_id,enrolled_at").eq("run_id", rid))
    registered_at = {str(e["student_id"]): e.get("enrolled_at") for e in enrollments if e.get("student_id")}
    enrolled_ids = list(registered_at)
    enrolled_set = set(enrolled_ids)

    student_map: Dict[str, Dict[str, Any]] = {}
    for start in range(0, len(enrolled_ids), 100):
        chunk = enrolled_ids[start : start + 100]
        for s in (
            sb.table("students")
            .select("id,member_id,first_name,last_name,academic_year,batch_year")
            .in_("id", chunk)
            .execute()
            .data
            or []
        ):
            student_map[str(s["id"])] = s

    offerings = [
        CourseOfferingDetail(**row)
        for row in (
            sb.table("course_offerings")
            .select(_OFFERING_COLUMNS)
            .eq("run_id", rid)
            .order("created_at")
            .execute()
            .data
            or []
        )
    ]
    weeks_by_offering: Dict[str, List[CourseWeekDetail]] = defaultdict(list)
    if offerings:
        week_rows = (
            sb.table("course_weeks")
            .select(_WEEK_COLUMNS)
            .in_("offering_id", [o.id for o in offerings])
            .execute()
            .data
            or []
        )
        for row in week_rows:
            weeks_by_offering[row["offering_id"]].append(CourseWeekDetail(**row))

    held: Dict[int, datetime] = {}
    titles_by_week: Dict[int, Optional[str]] = {}
    for offering in offerings:
        weeks = weeks_by_offering.get(offering.id, [])
        add_held(held, held_weeks(offering, weeks, now))
        for week in weeks:
            if titles_by_week.get(week.week_number) is None:
                titles_by_week[week.week_number] = week.title

    att_rows = read_all(lambda: sb.table("attendance").select("id,student_id,week_number").eq("run_id", rid))
    present_pairs: Set[Tuple[str, int]] = set()
    for row in att_rows:
        sid = str(row.get("student_id") or "")
        wnum = row.get("week_number")
        if sid in enrolled_set and wnum is not None:
            present_pairs.add((sid, int(wnum)))
            held.setdefault(int(wnum), now)  # a class still going on

    week_numbers = sorted(held)
    present_by_week: Dict[int, int] = defaultdict(int)
    present_by_student: Dict[str, Set[int]] = defaultdict(set)
    for sid, wnum in present_pairs:
        present_by_week[wnum] += 1
        present_by_student[sid].add(wnum)

    # Who each week counts for: someone who registered in week 8 wasn't absent in week 1.
    counted = {sid: counted_weeks(held, registered_at[sid]) | present_by_student[sid] for sid in enrolled_ids}
    expected_by_week: Dict[int, int] = defaultdict(int)
    for numbers in counted.values():
        for wnum in numbers:
            expected_by_week[wnum] += 1

    registered_count = len(enrolled_ids)
    held_count = len(week_numbers)
    total_checkins = len(present_pairs)

    week_turnout = [
        RunWeekTurnout(
            week_number=wn,
            title=titles_by_week.get(wn),
            present_count=present_by_week.get(wn, 0),
            registered_count=expected_by_week[wn],
            attendance_rate_pct=_rate_pct(present_by_week.get(wn, 0), expected_by_week[wn]),
        )
        for wn in week_numbers
    ]

    student_items = [
        RunStudentAttendance(
            student_id=sid,
            member_id=(student_map.get(sid) or {}).get("member_id"),
            student_name=_full_name(student_map.get(sid)),
            batch_year=student_batch_year(student_map[sid], current_ec) if sid in student_map else None,
            present_count=len(present_by_student[sid]),
            held_count=len(counted[sid]),
            attendance_rate_pct=_rate_pct(len(present_by_student[sid]), len(counted[sid])),
        )
        for sid in enrolled_ids
    ]
    # Alphabetical order only — never ranked by attendance (Q30).
    student_items.sort(key=lambda s: ((s.student_name or "").lower(), s.student_id))

    return RunAttendanceAnalyticsResponse(
        run_id=rid,
        course_id=str(run["course_id"]),
        course_title=course_title,
        ec_year=int(run["ec_year"]),
        batch_year=run.get("batch_year"),
        status=run["status"],
        registered_count=registered_count,
        held_weeks=held_count,
        total_checkins=total_checkins,
        average_attendance_rate_pct=_rate_pct(total_checkins, sum(len(numbers) for numbers in counted.values())),
        weeks=week_turnout,
        students=student_items,
    )


def get_run_attendance_analytics(run_id: str) -> RunAttendanceAnalyticsResponse:
    sb = get_supabase_client()
    runs = (
        sb.table("course_runs")
        .select("id,course_id,ec_year,batch_year,status")
        .eq("id", run_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not runs:
        raise HTTPException(status_code=404, detail="run_not_found")
    run = runs[0]
    courses = sb.table("courses").select("id,title").eq("id", run["course_id"]).limit(1).execute().data or []
    title = courses[0].get("title") if courses else None
    now = clock.now()
    return _compute_run_analytics(sb, run, title, now, ethiopian_year(now.date()))


def get_attendance_overview(
    ec_year: Optional[int] = None,
    batch_year: Optional[int] = None,
) -> AttendanceOverviewResponse:
    sb = get_supabase_client()
    now = clock.now()
    target_ec = ec_year or ethiopian_year(now.date())

    # A past year counts the people who were students then, including those graduated since.
    statuses = ["active", "graduated"] if target_ec < ethiopian_year(now.date()) else ["active"]
    active_students = read_all(
        lambda: sb.table("students")
        .select("id,batch_year,academic_year,role,account_verified")
        .eq("role", "student")
        .in_("account_verified", statuses)
    )
    if batch_year is not None:
        batch_student_ids = {
            str(s["id"])
            for s in active_students
            if student_batch_year(s, target_ec) == batch_year
        }
        active_student_count = len(batch_student_ids)
    else:
        batch_student_ids = None
        active_student_count = len(active_students)

    run_rows = read_all(
        lambda: sb.table("course_runs").select("id,course_id,ec_year,batch_year,status").eq("ec_year", target_ec)
    )
    if batch_year is not None:
        run_rows = [r for r in run_rows if r.get("batch_year") == batch_year]

    course_ids = list({str(r["course_id"]) for r in run_rows if r.get("course_id")})
    course_titles: Dict[str, Optional[str]] = {}
    if course_ids:
        for c in read_all_in(lambda: sb.table("courses").select("id,title"), "id", course_ids):
            course_titles[str(c["id"])] = c.get("title")

    overview_runs: List[OverviewCourseRunItem] = []
    for r in run_rows:
        analytics = _compute_run_analytics(
            sb,
            r,
            course_titles.get(str(r["course_id"])),
            now,
            target_ec,
        )
        overview_runs.append(
            OverviewCourseRunItem(
                run_id=analytics.run_id,
                course_id=analytics.course_id,
                course_title=analytics.course_title,
                ec_year=analytics.ec_year,
                batch_year=analytics.batch_year,
                status=analytics.status,
                registered_count=analytics.registered_count,
                held_weeks=analytics.held_weeks,
                total_checkins=analytics.total_checkins,
                average_attendance_rate_pct=analytics.average_attendance_rate_pct,
            )
        )
    overview_runs.sort(key=lambda r: ((r.course_title or "").lower(), r.batch_year or 0, r.run_id))

    course_totals = OverviewCourseTotals(
        total_runs=len(overview_runs),
        total_registrations=sum(r.registered_count for r in overview_runs),
        total_held_weeks=sum(r.held_weeks for r in overview_runs),
        total_checkins=sum(r.total_checkins for r in overview_runs),
    )

    all_events = read_all(lambda: sb.table("events").select("id,title,event_type_id,starts_at"))
    year_events = [ev for ev in all_events if _event_ec_year(ev, target_ec) == target_ec]
    event_ids = [str(ev["id"]) for ev in year_events if ev.get("id")]
    type_ids = list({str(ev["event_type_id"]) for ev in year_events if ev.get("event_type_id")})
    event_type_names: Dict[str, Optional[str]] = {}
    if type_ids:
        try:
            for t in sb.table("event_types").select("id,name").in_("id", type_ids).execute().data or []:
                event_type_names[str(t["id"])] = t.get("name")
        except Exception:
            pass

    attendee_counts: Dict[str, int] = defaultdict(int)
    if event_ids:
        ev_att_rows = read_all_in(
            lambda: sb.table("attendance").select("id,event_id,student_id,duplicate_of"), "event_id", event_ids
        )
        seen_pairs: Set[Tuple[str, str]] = set()
        for row in ev_att_rows:
            if row.get("duplicate_of"):
                continue
            eid = str(row.get("event_id") or "")
            sid = str(row.get("student_id") or "")
            if not eid or not sid:
                continue
            if batch_student_ids is not None and sid not in batch_student_ids:
                continue
            if (eid, sid) not in seen_pairs:
                seen_pairs.add((eid, sid))
                attendee_counts[eid] += 1

    overview_events = [
        OverviewEventItem(
            event_id=str(ev["id"]),
            title=ev.get("title"),
            event_type_id=str(ev["event_type_id"]) if ev.get("event_type_id") else None,
            event_type_name=event_type_names.get(str(ev["event_type_id"])) if ev.get("event_type_id") else None,
            starts_at=ev.get("starts_at"),
            attendee_count=attendee_counts.get(str(ev["id"]), 0),
        )
        for ev in year_events
    ]
    overview_events.sort(key=lambda e: e.starts_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    event_totals = OverviewEventTotals(
        total_events=len(overview_events),
        total_checkins=sum(e.attendee_count for e in overview_events),
    )

    return AttendanceOverviewResponse(
        ec_year=target_ec,
        batch_year=batch_year,
        active_student_count=active_student_count,
        course_totals=course_totals,
        event_totals=event_totals,
        course_runs=overview_runs,
        events=overview_events,
    )
