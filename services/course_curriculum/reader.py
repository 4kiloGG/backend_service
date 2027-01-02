from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone, timedelta, time
from typing import Dict, List
from zoneinfo import ZoneInfo

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from services.utils import get_student_id_by_userid
from schemas.course_curriculum import (
    CourseCurriculumResponse,
    CourseOfferingDetail,
    CourseWeekDetail,
    CourseWeekWithSessionsResponse,
    CurrentSessionWindowResponse,
    CourseChapterSummary,
    CourseChapterSessionSummary,
    SessionBlock,
    SessionResource,
    SessionWithChapter,
    CourseWeekQuizSummary,
    CourseWeekQuiz,
)


ADMIN_ROLES = {"admin", "course_manager"}

MEETING_DAY_INDEX = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def _normalize_dt(value: datetime | None) -> datetime | None:
    if not value:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _week_is_released(week: CourseWeekDetail) -> bool:
    if not week.is_published:
        return False
    released_at = _normalize_dt(week.released_at)
    if released_at is None:
        return True
    return released_at <= clock.now()


def _week_visible_for_role(week: CourseWeekDetail, user_role: str | None) -> bool:
    if user_role in ADMIN_ROLES:
        return True
    return _week_is_released(week)


def _fetch_sessions_by_week(week_ids: List[str]) -> Dict[str, List[SessionWithChapter]]:
    if not week_ids:
        return {}

    sb = get_supabase_client()

    sessions_resp = (
        sb.table("course_chapter_sessions")
        .select("id,chapter_id,week_id,sequence_in_week,continuation_of,session_title,session_overview,is_final_segment,created_at")
        .in_("week_id", week_ids)
        .order("week_id")
        .order("sequence_in_week")
        .execute()
    )
    session_rows = sessions_resp.data or []

    if not session_rows:
        return {week_id: [] for week_id in week_ids}

    chapter_ids = list({row["chapter_id"] for row in session_rows if row.get("chapter_id")})
    chapters_map: Dict[str, CourseChapterSummary] = {}
    if chapter_ids:
        chapters_resp = (
            sb.table("course_chapters")
            .select("id,course_id,sequence,title,description,learning_objectives,created_at")
            .in_("id", chapter_ids)
            .execute()
        )
        chapters_map = {row["id"]: CourseChapterSummary(**row) for row in chapters_resp.data or [] if row.get("id")}

    session_ids = [row["id"] for row in session_rows if row.get("id")]

    blocks_map: Dict[str, List[SessionBlock]] = defaultdict(list)
    if session_ids:
        blocks_resp = (
            sb.table("course_session_blocks")
            .select("id,session_id,block_type,heading,content,sequence,created_at")
            .in_("session_id", session_ids)
            .order("session_id")
            .order("sequence")
            .execute()
        )
        block_rows = blocks_resp.data or []
        block_ids = [row["id"] for row in block_rows if row.get("id")]

        resources_map: Dict[str, List[SessionResource]] = defaultdict(list)
        if block_ids:
            resources_resp = (
                sb.table("course_session_resources")
                .select("id,block_id,resource_type,title,description,url,storage_path,metadata,created_at")
                .in_("block_id", block_ids)
                .order("created_at")
                .execute()
            )
            for res in resources_resp.data or []:
                block_id = res.get("block_id")
                if not block_id:
                    continue
                resources_map[block_id].append(SessionResource(**res))

        for block in block_rows:
            block_id = block.get("id")
            session_id = block.get("session_id")
            if not block_id or not session_id:
                continue
            resources = resources_map.get(block_id, [])
            blocks_map[session_id].append(SessionBlock(**block, resources=resources))

    sessions_by_week: Dict[str, List[SessionWithChapter]] = defaultdict(list)
    for row in session_rows:
        week_id = row.get("week_id")
        chapter_id = row.get("chapter_id")
        session_id = row.get("id")
        if not week_id or not session_id:
            continue
        chapter = chapters_map.get(chapter_id)
        if not chapter:
            # Skip sessions whose chapter we cannot load (due to RLS or missing data)
            continue
        session_summary = CourseChapterSessionSummary(**row)
        blocks = blocks_map.get(session_id, [])
        sessions_by_week[week_id].append(
            SessionWithChapter(session=session_summary, chapter=chapter, blocks=blocks)
        )

    # Ensure every requested week has an entry
    for week_id in week_ids:
        sessions_by_week.setdefault(week_id, [])

    return sessions_by_week


def _fetch_quiz_summaries(sb, week_ids: List[str]) -> Dict[str, CourseWeekQuizSummary]:
    if not week_ids:
        return {}

    quiz_resp = (
        sb.table("course_week_quizzes")
        .select("id,week_id,title,description,passing_score,time_limit_minutes,max_attempts,published,created_by,updated_by,created_at,updated_at")
        .in_("week_id", week_ids)
        .execute()
    )
    quiz_rows = quiz_resp.data or []
    if not quiz_rows:
        return {}

    quiz_ids = [row.get("id") for row in quiz_rows if row.get("id")]
    question_counts: Dict[str, int] = defaultdict(int)
    question_points: Dict[str, int] = defaultdict(int)

    if quiz_ids:
        questions_resp = (
            sb.table("course_week_quiz_questions")
            .select("quiz_id,points")
            .in_("quiz_id", quiz_ids)
            .execute()
        )
        for row in questions_resp.data or []:
            quiz_id = row.get("quiz_id")
            if not quiz_id:
                continue
            question_counts[quiz_id] += 1
            points = row.get("points") or 0
            question_points[quiz_id] += points

    summaries: Dict[str, CourseWeekQuizSummary] = {}
    for row in quiz_rows:
        week_id = row.get("week_id")
        quiz_id = row.get("id")
        if not week_id or not quiz_id:
            continue
        quiz = CourseWeekQuiz(**row)
        summaries[week_id] = CourseWeekQuizSummary(
            quiz=quiz,
            question_count=question_counts.get(quiz_id, 0),
            max_score=question_points.get(quiz_id, 0),
        )

    return summaries


def _load_offering(offering_id: str) -> CourseOfferingDetail:
    sb = get_supabase_client()
    resp = (
        sb.table("course_offerings")
        .select("id,course_id,run_id,label,cohort,meeting_day,meeting_time,timezone,attendance_window_minutes,release_offset_minutes,created_at,updated_at")
        .eq("id", offering_id)
        .single()
        .execute()
    )
    data = resp.data
    if not data:
        raise HTTPException(status_code=404, detail="course_offering_not_found")
    return CourseOfferingDetail(**data)


def list_offerings_for_course(course_id: str, registered_user_id: str | None = None) -> list[CourseOfferingDetail]:
    """The course's offerings. With `registered_user_id`, only those of the runs that person is registered in."""
    sb = get_supabase_client()
    query = (
        sb.table("course_offerings")
        .select(
            "id,course_id,run_id,label,cohort,meeting_day,meeting_time,timezone,attendance_window_minutes,release_offset_minutes,created_at,updated_at"
        )
        .eq("course_id", course_id)
    )
    if registered_user_id is not None:
        student_id = get_student_id_by_userid(registered_user_id)
        if not student_id:
            return []
        enrollments = (
            sb.table("course_enrollments").select("run_id").eq("course_id", course_id).eq("student_id", student_id).execute().data
            or []
        )
        run_ids = [row["run_id"] for row in enrollments if row.get("run_id")]
        if not run_ids:
            return []
        query = query.in_("run_id", run_ids)
    rows = query.order("created_at").execute().data or []
    return [CourseOfferingDetail(**row) for row in rows]


def get_offering_detail(offering_id: str) -> CourseOfferingDetail:
    """Public wrapper for loading a single offering."""
    return _load_offering(offering_id)


def _safe_timezone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name)
    except Exception:
        return ZoneInfo("UTC")


def _meeting_schedule(offering: CourseOfferingDetail) -> tuple[ZoneInfo, int, time]:
    """The offering's timezone, meeting weekday (Monday = 0) and local meeting time."""
    tz = _safe_timezone(offering.timezone)
    meeting_day = MEETING_DAY_INDEX.get(str(offering.meeting_day).lower(), 0)
    meeting_time = offering.meeting_time
    if isinstance(meeting_time, str):
        meeting_time = time.fromisoformat(meeting_time)
    return tz, meeting_day, meeting_time


# Bounds the walk over past meetings: about ten years of weekly meetings.
_MAX_MEETINGS = 520


def held_weeks(
    offering: CourseOfferingDetail,
    weeks: List[CourseWeekDetail],
    now: datetime,
) -> dict[int, datetime]:
    """Weeks this offering has held, and when check-in last closed: meetings whose attendance window has closed.

    Each past meeting counts for the week check-in used for it (the latest published week
    released before the window closed, see get_current_session_window), so history and
    check-in agree. A week released after a later one, or never published, is never held.
    """
    released = sorted(
        (week for week in weeks if week.is_published and _normalize_dt(week.released_at) is not None),
        key=lambda week: _normalize_dt(week.released_at),
    )
    if not released:
        return {}

    tz, meeting_day, meeting_time = _meeting_schedule(offering)
    attendance_delta = timedelta(minutes=offering.attendance_window_minutes or 0)
    first_release_local = _normalize_dt(released[0].released_at).astimezone(tz)
    # The meeting day on or just before the first release; earlier meetings had no week.
    meeting_date = first_release_local.date() - timedelta(days=(first_release_local.weekday() - meeting_day) % 7)

    held: dict[int, datetime] = {}
    for _ in range(_MAX_MEETINGS):
        window_end = (datetime.combine(meeting_date, meeting_time, tzinfo=tz) + attendance_delta).astimezone(timezone.utc)
        if window_end > now:
            break
        current = [week for week in released if _normalize_dt(week.released_at) <= window_end]
        if current:
            held[max(week.week_number for week in current)] = window_end
        meeting_date += timedelta(days=7)
    return held


def _select_week_for_datetime(
    visible_weeks: List[CourseWeekDetail],
    all_weeks: List[CourseWeekDetail],
    target_dt: datetime,
) -> CourseWeekDetail | None:
    def _eligible(weeks: List[CourseWeekDetail]) -> List[CourseWeekDetail]:
        out: List[CourseWeekDetail] = []
        for week in weeks:
            released_at = _normalize_dt(week.released_at)
            if released_at is not None and released_at <= target_dt:
                out.append(week)
        return out

    visible_candidates = _eligible(visible_weeks)
    if visible_candidates:
        return max(visible_candidates, key=lambda w: w.week_number)

    all_candidates = _eligible(all_weeks)
    if all_candidates:
        chosen = max(all_candidates, key=lambda w: w.week_number)
        if chosen in visible_weeks:
            return chosen

    # No week released by this meeting: there is no current week (no fallback to week 1,
    # which used to put attendance on a week that hadn't started).
    return None


def _filter_weeks(
    weeks: List[CourseWeekDetail],
    user_role: str | None,
) -> List[CourseWeekDetail]:
    if user_role in ADMIN_ROLES:
        return weeks
    return [week for week in weeks if _week_visible_for_role(week, user_role)]


def _determine_upcoming_week(
    weeks: List[CourseWeekDetail],
    user_role: str | None,
) -> int | None:
    if not weeks:
        return None
    if user_role in ADMIN_ROLES:
        for week in weeks:
            if not _week_is_released(week):
                return week.week_number
        return None
    for week in weeks:
        if not _week_visible_for_role(week, user_role):
            return week.week_number
    return None


def _check_curriculum_access(sb, course_id: str, user_id: str | None, user_role: str | None) -> None:
    if not user_id or user_role in ADMIN_ROLES:
        return
    from services.courses import ensure_course_content_access

    ensure_course_content_access(sb, str(course_id), user_id, user_role)


def get_offering_curriculum(
    offering_id: str,
    *,
    user_role: str | None = None,
    user_id: str | None = None,
) -> CourseCurriculumResponse:
    sb = get_supabase_client()
    offering_resp = (
        sb.table("course_offerings")
        .select("id,course_id,run_id,label,cohort,meeting_day,meeting_time,timezone,attendance_window_minutes,release_offset_minutes,created_at,updated_at")
        .eq("id", offering_id)
        .single()
        .execute()
    )
    offering_data = offering_resp.data
    if not offering_data:
        raise HTTPException(status_code=404, detail="course_offering_not_found")

    offering = CourseOfferingDetail(**offering_data)
    _check_curriculum_access(sb, offering.course_id, user_id, user_role)

    weeks_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,week_number,title,notes,is_published,released_at,created_at")
        .eq("offering_id", offering_id)
        .order("week_number")
        .execute()
    )
    week_rows = weeks_resp.data or []
    week_models = [CourseWeekDetail(**row) for row in week_rows if row.get("id")]

    visible_weeks = _filter_weeks(week_models, user_role)
    week_ids = [week.id for week in visible_weeks]
    sessions_by_week = _fetch_sessions_by_week(week_ids)
    quiz_summaries = _fetch_quiz_summaries(sb, week_ids)

    weeks_payload = [
        CourseWeekWithSessionsResponse(
            week=week,
            sessions=sessions_by_week.get(week.id, []),
            quiz_summary=quiz_summaries.get(week.id),
        )
        for week in visible_weeks
    ]

    upcoming = _determine_upcoming_week(week_models, user_role)
    offering = offering.model_copy(update={
        "total_weeks": len(week_models),
        "upcoming_week_number": upcoming,
    })

    return CourseCurriculumResponse(
        offering=offering,
        weeks=weeks_payload,
    )


def get_current_session_window(
    offering_id: str,
    *,
    user_role: str | None = None,
    user_id: str | None = None,
    reference_time: datetime | None = None,
) -> CurrentSessionWindowResponse:
    now = reference_time or clock.now()
    offering = _load_offering(offering_id)
    sb = get_supabase_client()
    _check_curriculum_access(sb, offering.course_id, user_id, user_role)

    tz, meeting_day, meeting_time = _meeting_schedule(offering)
    local_now = now.astimezone(tz)

    next_delta_days = (meeting_day - local_now.weekday()) % 7
    next_date = local_now.date() + timedelta(days=next_delta_days)
    next_meeting_start = datetime.combine(next_date, meeting_time, tzinfo=tz)
    if next_delta_days == 0 and local_now > next_meeting_start:
        next_meeting_start = next_meeting_start + timedelta(days=7)

    previous_meeting_start = next_meeting_start - timedelta(days=7)

    release_delta = timedelta(minutes=offering.release_offset_minutes or 0)
    attendance_delta = timedelta(minutes=offering.attendance_window_minutes or 0)

    prev_window_start = previous_meeting_start - release_delta
    prev_window_end = previous_meeting_start + attendance_delta

    if prev_window_start <= local_now <= prev_window_end:
        window_start_local = prev_window_start
        window_end_local = prev_window_end
    else:
        window_start_local = next_meeting_start - release_delta
        window_end_local = next_meeting_start + attendance_delta

    window_open = window_start_local <= local_now <= window_end_local

    sb = get_supabase_client()
    weeks_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,week_number,title,notes,is_published,released_at,created_at")
        .eq("offering_id", offering_id)
        .order("week_number")
        .execute()
    )
    week_rows = weeks_resp.data or []
    week_models = [CourseWeekDetail(**row) for row in week_rows if row.get("id")]
    visible_weeks = _filter_weeks(week_models, user_role)

    # A week counts for this meeting if it was released before the attendance window
    # closes, so a week published late in the meeting still counts for it.
    target_week = _select_week_for_datetime(
        visible_weeks,
        week_models,
        window_end_local.astimezone(timezone.utc),
    )

    week_payload: CourseWeekWithSessionsResponse | None = None
    if target_week and (target_week in visible_weeks or user_role in ADMIN_ROLES):
        sessions_by_week = _fetch_sessions_by_week([target_week.id])
        quiz_summary = _fetch_quiz_summaries(sb, [target_week.id]).get(target_week.id)
        week_payload = CourseWeekWithSessionsResponse(
            week=target_week,
            sessions=sessions_by_week.get(target_week.id, []),
            quiz_summary=quiz_summary,
        )

    return CurrentSessionWindowResponse(
        offering_id=offering.id,
        window_open=window_open,
        window_starts_at=window_start_local.astimezone(timezone.utc),
        window_ends_at=window_end_local.astimezone(timezone.utc),
        timezone=offering.timezone,
        week=week_payload,
    )


def get_week_with_sessions(
    week_id: str,
    *,
    user_role: str | None = None,
    user_id: str | None = None,
) -> CourseWeekWithSessionsResponse:
    sb = get_supabase_client()
    week_resp = (
        sb.table("course_weeks")
        .select("id,offering_id,week_number,title,notes,is_published,released_at,created_at")
        .eq("id", week_id)
        .single()
        .execute()
    )
    week_data = week_resp.data
    if not week_data:
        raise HTTPException(status_code=404, detail="course_week_not_found")

    week = CourseWeekDetail(**week_data)
    offering = _load_offering(week.offering_id)
    _check_curriculum_access(sb, offering.course_id, user_id, user_role)

    if not _week_visible_for_role(week, user_role):
        raise HTTPException(status_code=403, detail="week_not_released")

    sessions_by_week = _fetch_sessions_by_week([week.id])
    quiz_summary = _fetch_quiz_summaries(sb, [week.id]).get(week.id)

    return CourseWeekWithSessionsResponse(
        week=week,
        sessions=sessions_by_week.get(week.id, []),
        quiz_summary=quiz_summary,
    )
