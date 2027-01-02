"""The students a staff member can choose from when marking attendance by hand."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from schemas.attendance import MarkingRosterResponse, RosterStudent, RosterWeek
from security.authz import UserContext
from services.attendance import EVENT_STAFF, _ensure_target_exists
from utils.ethiopian_calendar import ethiopian_year, student_year_of_study

_STUDENT_COLUMNS = "id,first_name,last_name,member_id,batch_year,academic_year"


def marking_roster(
    user: UserContext,
    *,
    course_offering_id: Optional[str] = None,
    week_id: Optional[str] = None,
    event_id: Optional[str] = None,
) -> MarkingRosterResponse:
    """An offering's roster is its run's registered students; an event's is every active student.

    Only names, member IDs and batches: course managers and QR moderators cannot read the full
    student list. ``already_marked`` needs a ``week_id`` for an offering.
    """
    if bool(course_offering_id) == bool(event_id) or (event_id and week_id):
        raise HTTPException(status_code=422, detail="give course_offering_id (and week_id), or event_id")
    sb = get_supabase_client()

    if event_id:
        if user.role not in EVENT_STAFF:
            raise HTTPException(status_code=403, detail="insufficient_role")
        _ensure_target_exists("event", event_id)
        rows = read_all(lambda: sb.table("students").select(_STUDENT_COLUMNS).eq("account_verified", "active"))
        marked = read_all(lambda: sb.table("attendance").select("student_id").eq("event_id", event_id))
        return _roster(rows, {r["student_id"] for r in marked}, weeks=[])

    offering = _ensure_target_exists("offering", course_offering_id)
    weeks = (
        sb.table("course_weeks").select("id,week_number,title").eq("offering_id", offering["id"])
        .order("week_number").execute().data or []
    )
    week = next((w for w in weeks if w["id"] == week_id), None)
    if week_id and not week:
        raise HTTPException(status_code=400, detail="week_not_in_offering")
    run_id = offering.get("run_id")
    if not run_id:
        return _roster([], set(), weeks)  # an offering outside any run has nobody registered in it

    registered = read_all(lambda: sb.table("course_enrollments").select("student_id").eq("run_id", run_id))
    rows = read_all_in(lambda: sb.table("students").select(_STUDENT_COLUMNS), "id", [r["student_id"] for r in registered])
    marked = read_all(
        lambda: sb.table("attendance").select("student_id").eq("run_id", run_id).eq("week_number", week["week_number"])
    ) if week else []
    return _roster(rows, {r["student_id"] for r in marked}, weeks)


def _roster(rows: List[Dict[str, Any]], marked: Set[str], weeks: List[Dict[str, Any]]) -> MarkingRosterResponse:
    current_ec = ethiopian_year(clock.now().date())
    students = [
        RosterStudent(
            id=r["id"],
            full_name=f"{r.get('first_name') or ''} {r.get('last_name') or ''}".strip() or None,
            member_id=r.get("member_id"),
            batch_year=r.get("batch_year"),
            year_of_study=student_year_of_study(r, current_ec),
            already_marked=r["id"] in marked,
        )
        for r in rows
    ]
    students.sort(key=lambda s: ((s.full_name or "~").lower(), s.id))
    return MarkingRosterResponse(students=students, weeks=[RosterWeek(**w) for w in weeks])
