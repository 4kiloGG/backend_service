"""Graduation lifecycle and student yearly wrap (Q27, Q28).

Program length defaults to 5 years for every student and is stored in
`fellowship_settings` under `program_length_years`. Graduating a student sets
`account_verified = 'graduated'`, records `graduated_at` and `graduated_ec_year`,
and immediately clears the authz cache so read-only access applies on the next request.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from schemas.batch import BatchHistoryEntry
from schemas.graduation import (
    GraduationCandidate,
    GraduationEligibleResponse,
    GraduationRunRequest,
    GraduationRunResponse,
    GraduationSettingsResponse,
    GraduationSettingsUpdateRequest,
    StudentGraduationResponse,
    YearlyWrapCourse,
    YearlyWrapEvent,
    YearlyWrapFamily,
    YearlyWrapResponse,
    YearlyWrapTotals,
    YearlyWrapYear,
)
from security.authz import invalidate_user_cache
from services.attendance_history import my_attendance
from utils.ethiopian_calendar import (
    ethiopian_to_gregorian,
    ethiopian_year,
    student_batch_year,
    student_year_of_study,
)

DEFAULT_PROGRAM_LENGTH_YEARS = 5
_PROGRAM_LENGTH_KEY = "program_length_years"
_LAST_AUTO_GRADUATION_KEY = "last_auto_graduation_ec_year"
# Automatic graduation runs from the last day of Sene (month 10, day 30), the end of the year.
AUTO_GRADUATION_MONTH, AUTO_GRADUATION_DAY = 10, 30


def _full_name(student: Dict[str, Any]) -> Optional[str]:
    first = (student.get("first_name") or "").strip()
    last = (student.get("last_name") or "").strip()
    full = f"{first} {last}".strip()
    return full or None


def _parse_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        try:
            return date.fromisoformat(text[:10])
        except ValueError:
            return None


def get_program_length_years(sb=None) -> int:
    client = sb or get_supabase_client()
    try:
        rows = (
            client.table("fellowship_settings")
            .select("key,value")
            .eq("key", _PROGRAM_LENGTH_KEY)
            .limit(1)
            .execute()
            .data
            or []
        )
    except Exception:
        return DEFAULT_PROGRAM_LENGTH_YEARS
    if not rows:
        return DEFAULT_PROGRAM_LENGTH_YEARS
    raw = rows[0].get("value")
    try:
        val = int(raw)
        if 1 <= val <= 10:
            return val
    except (TypeError, ValueError):
        pass
    return DEFAULT_PROGRAM_LENGTH_YEARS


def get_graduation_settings() -> GraduationSettingsResponse:
    sb = get_supabase_client()
    return GraduationSettingsResponse(program_length_years=get_program_length_years(sb))


def update_graduation_settings(
    admin_user_id: str,
    payload: GraduationSettingsUpdateRequest,
) -> GraduationSettingsResponse:
    sb = get_supabase_client()
    now_iso = clock.now().isoformat()
    sb.table("fellowship_settings").upsert(
        {
            "key": _PROGRAM_LENGTH_KEY,
            "value": payload.program_length_years,
            "updated_at": now_iso,
            "updated_by": admin_user_id,
        },
        on_conflict="key",
    ).execute()
    return GraduationSettingsResponse(program_length_years=payload.program_length_years)


def list_eligible_for_graduation(
    ec_year: Optional[int] = None,
    batch_year: Optional[int] = None,
) -> GraduationEligibleResponse:
    sb = get_supabase_client()
    target_ec = ec_year or ethiopian_year(clock.now().date())
    program_length = get_program_length_years(sb)
    rows: List[Dict[str, Any]] = []
    page_size = 1000
    while True:
        page = (
            sb.table("students")
            .select("id,member_id,user_id,first_name,last_name,email,department,academic_year,batch_year,role,account_verified")
            .eq("role", "student")
            .eq("account_verified", "active")
            .order("id")
            .range(len(rows), len(rows) + page_size - 1)
            .execute()
            .data
            or []
        )
        rows.extend(page)
        if len(page) < page_size:
            break

    items: List[GraduationCandidate] = []
    for row in rows:
        b_year = student_batch_year(row, target_ec)
        yos = student_year_of_study(row, target_ec)
        if batch_year is not None:
            if b_year != batch_year:
                continue
        else:
            if yos is None or yos < program_length:
                continue
        items.append(
            GraduationCandidate(
                student_id=str(row["id"]),
                member_id=row.get("member_id"),
                user_id=row.get("user_id"),
                full_name=_full_name(row),
                email=row.get("email"),
                department=row.get("department"),
                batch_year=b_year,
                year_of_study=yos,
                account_status=row.get("account_verified") or "active",
            )
        )

    items.sort(key=lambda c: (c.batch_year if c.batch_year is not None else 9999, c.full_name or "", c.student_id))
    return GraduationEligibleResponse(
        ec_year=target_ec,
        program_length_years=program_length,
        items=items,
    )


def _mark_student_graduated(sb, student: Dict[str, Any], target_ec: int, now_iso: str) -> None:
    sb.table("students").update(
        {
            "account_verified": "graduated",
            "graduated_at": now_iso,
            "graduated_ec_year": target_ec,
        }
    ).eq("id", student["id"]).execute()
    if student.get("user_id"):
        invalidate_user_cache(str(student["user_id"]))


def run_graduation(admin_user_id: str, payload: GraduationRunRequest) -> GraduationRunResponse:
    del admin_user_id
    sb = get_supabase_client()
    now_iso = clock.now().isoformat()
    target_ec = payload.ec_year or ethiopian_year(clock.now().date())

    graduated_ids: List[str] = []
    skipped_ids: List[str] = []

    if payload.student_ids is not None:
        unique_ids = list(dict.fromkeys(payload.student_ids))
        by_id: Dict[str, Dict[str, Any]] = {}
        for start in range(0, len(unique_ids), 100):
            chunk = unique_ids[start : start + 100]
            rows = (
                sb.table("students")
                .select("id,user_id,account_verified")
                .in_("id", chunk)
                .execute()
                .data
                or []
            )
            for row in rows:
                by_id[str(row["id"])] = row
        for sid in unique_ids:
            row = by_id.get(str(sid))
            if not row or row.get("account_verified") != "active":
                skipped_ids.append(str(sid))
                continue
            _mark_student_graduated(sb, row, target_ec, now_iso)
            graduated_ids.append(str(row["id"]))
    else:
        eligible = list_eligible_for_graduation(ec_year=target_ec, batch_year=payload.batch_year)
        for cand in eligible.items:
            _mark_student_graduated(
                sb,
                {"id": cand.student_id, "user_id": cand.user_id},
                target_ec,
                now_iso,
            )
            graduated_ids.append(cand.student_id)

    return GraduationRunResponse(
        ec_year=target_ec,
        graduated_count=len(graduated_ids),
        graduated_student_ids=graduated_ids,
        skipped_student_ids=skipped_ids,
    )


def graduate_if_due() -> Dict[str, Any]:
    """Yearly automatic graduation, called by the GitHub Actions cron.

    Runs once per E.C. year, on or after Sene 30. Later calls that year do nothing,
    so the cron can retry on several days in case one run is missed.
    """
    sb = get_supabase_client()
    today = clock.now().date()
    ec_year = ethiopian_year(today)
    due_on = ethiopian_to_gregorian(ec_year, AUTO_GRADUATION_MONTH, AUTO_GRADUATION_DAY)
    if today < due_on:
        return {"status": "not_due", "ec_year": ec_year, "due_on": due_on.isoformat()}
    done = (
        sb.table("fellowship_settings").select("value").eq("key", _LAST_AUTO_GRADUATION_KEY)
        .limit(1).execute().data
        or []
    )
    if done and str(done[0].get("value")) == str(ec_year):
        return {"status": "already_done", "ec_year": ec_year}
    result = run_graduation("", GraduationRunRequest(ec_year=ec_year))
    sb.table("fellowship_settings").upsert(
        {"key": _LAST_AUTO_GRADUATION_KEY, "value": ec_year, "updated_at": clock.now().isoformat()},
        on_conflict="key",
    ).execute()
    return {"status": "graduated", "ec_year": ec_year, "graduated_count": result.graduated_count}


def graduate_student(student_id: str, ec_year: Optional[int] = None) -> StudentGraduationResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,user_id,account_verified")
        .eq("id", student_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    student = rows[0]
    status = student.get("account_verified")
    if status == "graduated":
        raise HTTPException(status_code=409, detail="already_graduated")
    if status != "active":
        raise HTTPException(status_code=409, detail="student_not_active")

    now = clock.now()
    now_iso = now.isoformat()
    target_ec = ec_year or ethiopian_year(now.date())
    _mark_student_graduated(sb, student, target_ec, now_iso)
    return StudentGraduationResponse(
        student_id=str(student["id"]),
        account_status="graduated",
        graduated_at=now,
        graduated_ec_year=target_ec,
    )


def reinstate_student(student_id: str) -> StudentGraduationResponse:
    sb = get_supabase_client()
    rows = (
        sb.table("students")
        .select("id,user_id,account_verified")
        .eq("id", student_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    student = rows[0]
    if student.get("account_verified") != "graduated":
        raise HTTPException(status_code=409, detail="student_not_graduated")

    sb.table("students").update(
        {
            "account_verified": "active",
            "graduated_at": None,
            "graduated_ec_year": None,
        }
    ).eq("id", student_id).execute()
    if student.get("user_id"):
        invalidate_user_cache(str(student["user_id"]))
    return StudentGraduationResponse(
        student_id=str(student["id"]),
        account_status="active",
        graduated_at=None,
        graduated_ec_year=None,
    )


def get_my_yearly_wrap(user_id: str, ec_year: Optional[int] = None) -> YearlyWrapResponse:
    sb = get_supabase_client()
    student_rows = (
        sb.table("students")
        .select("id,member_id,user_id,first_name,last_name,academic_year,batch_year,joined_on,account_verified,graduated_at,graduated_ec_year")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not student_rows:
        raise HTTPException(status_code=404, detail="student_profile_not_found")
    student = student_rows[0]
    student_id = str(student["id"])
    current_ec = ethiopian_year(clock.now().date())

    # Attendance history across all runs and events (separate figures, no combined score).
    attendance = my_attendance(user_id)

    enrollments = (
        sb.table("course_enrollments")
        .select("run_id,course_id,completed_at,enrolled_at")
        .eq("student_id", student_id)
        .execute()
        .data
        or []
    )
    completed_by_run: Dict[str, Any] = {}
    for e in enrollments:
        if e.get("run_id"):
            completed_by_run[str(e["run_id"])] = e.get("completed_at")

    courses_by_year: Dict[int, List[YearlyWrapCourse]] = defaultdict(list)
    for run in attendance.runs:
        courses_by_year[run.ec_year].append(
            YearlyWrapCourse(
                course_id=str(run.course_id),
                run_id=str(run.run_id),
                title=run.course_title,
                completed_at=completed_by_run.get(str(run.run_id)),
                sessions_present=run.present_count,
                sessions_held=run.week_count,
            )
        )

    events_by_year: Dict[int, List[YearlyWrapEvent]] = defaultdict(list)
    for ev in attendance.events:
        ev_date = _parse_date(ev.starts_at) or _parse_date(ev.timestamp) or clock.now().date()
        ev_ec = ethiopian_year(ev_date)
        events_by_year[ev_ec].append(
            YearlyWrapEvent(
                event_id=str(ev.event_id),
                title=ev.title,
                starts_at=ev.starts_at,
                timestamp=ev.timestamp,
            )
        )

    available_years = sorted(set(courses_by_year.keys()) | set(events_by_year.keys()), reverse=True)
    all_year_summaries: List[YearlyWrapYear] = []
    for yr in available_years:
        yr_courses = courses_by_year.get(yr, [])
        yr_events = events_by_year.get(yr, [])
        all_year_summaries.append(
            YearlyWrapYear(
                ec_year=yr,
                courses_taken=len(yr_courses),
                courses_completed=sum(1 for c in yr_courses if c.completed_at is not None),
                course_sessions_present=sum(c.sessions_present for c in yr_courses),
                course_sessions_held=sum(c.sessions_held for c in yr_courses),
                events_attended=len(yr_events),
                courses=yr_courses,
                events=yr_events,
            )
        )

    totals = YearlyWrapTotals(
        courses_taken=sum(y.courses_taken for y in all_year_summaries),
        courses_completed=sum(y.courses_completed for y in all_year_summaries),
        course_sessions_present=sum(y.course_sessions_present for y in all_year_summaries),
        events_attended=sum(y.events_attended for y in all_year_summaries),
    )
    filtered_years = [y for y in all_year_summaries if y.ec_year == ec_year] if ec_year is not None else all_year_summaries

    # Family history (active + past)
    mem_rows = (
        sb.table("family_members")
        .select("family_id,role,joined_at,left_at")
        .eq("student_id", student_id)
        .order("joined_at", desc=True)
        .execute()
        .data
        or []
    )
    family_ids = list({str(m["family_id"]) for m in mem_rows if m.get("family_id")})
    fam_map: Dict[str, Dict[str, Any]] = {}
    if family_ids:
        fam_rows = sb.table("families").select("id,code,name").in_("id", family_ids).execute().data or []
        fam_map = {str(f["id"]): f for f in fam_rows}
    families = [
        YearlyWrapFamily(
            family_id=str(m["family_id"]),
            code=fam_map.get(str(m["family_id"]), {}).get("code"),
            name=fam_map.get(str(m["family_id"]), {}).get("name"),
            role=m.get("role") or "member",
            joined_at=m.get("joined_at"),
            left_at=m.get("left_at"),
        )
        for m in mem_rows
        if m.get("family_id")
    ]

    # Batch history
    bh_rows = (
        sb.table("student_batch_history")
        .select("id,student_id,from_batch_year,to_batch_year,joined_on,reason,changed_by,note,created_at")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    batch_history = [BatchHistoryEntry(**row) for row in bh_rows]

    return YearlyWrapResponse(
        student_id=student_id,
        member_id=student.get("member_id"),
        full_name=_full_name(student),
        batch_year=student_batch_year(student, current_ec),
        joined_on=_parse_date(student.get("joined_on")),
        year_of_study=student_year_of_study(student, current_ec),
        account_status=student.get("account_verified") or "active",
        graduated_at=student.get("graduated_at"),
        graduated_ec_year=student.get("graduated_ec_year"),
        available_ec_years=available_years,
        totals=totals,
        years=filtered_years,
        families=families,
        batch_history=batch_history,
    )
