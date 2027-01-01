from datetime import date
from typing import List, Optional, Dict

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all, read_all_in
from services.course_runs import resolve_run_for_course
from utils.cursor import apply_cursor, decode_timestamp_cursor, encode_timestamp_cursor
from utils.ethiopian_calendar import ethiopian_year, student_batch_year, student_year_of_study
from .utils import get_student_id_by_userid
from postgrest.exceptions import APIError
from schemas.courses import (
    MyCoursesResponse,
    CourseRecordingsListResponse,
    CreateRecordingRequest,
    CreateRecordingResponse,
    RecordingCommentsListResponse,
    CreateRecordingCommentRequest,
    CreateRecordingCommentResponse,
    CreateCourseRequest,
    CreateCourseResponse,
    UpdateCourseRequest,
    UpdateCourseResponse,
    EnrollmentUpsertRequest,
    EnrollmentUpsertResponse,
    RecordingDetailResponse,
    EnrollmentListResponse,
    EnrollmentCandidatesResponse,
    AdminCoursesListResponse,
    CourseDetailResponse,
    DeleteEnrollmentResponse,
    RecordingComment,
    CourseResourcesListResponse,
    CreateCourseResourceRequest,
    CreateCourseResourceResponse,
    ResourceDetailResponse,
)
from .course_curriculum import (
    list_course_resources_for_course,
    create_course_resource_for_course,
    get_course_resource_by_id,
)
import uuid
from fastapi import HTTPException

def list_my_courses(user_id: str) -> MyCoursesResponse:
    student_id = get_student_id_by_userid(user_id)
    sb = get_supabase_client()
    # Using the view v_user_courses for simplified listing
    resp = (
        sb.table("v_user_courses")
        .select("course_id,code,title,status,completed_at")
        .eq("student_id", student_id)
        .order("created_at", desc=True)
        .execute()
    )
    return MyCoursesResponse(items=resp.data or [])


def ensure_course_content_access(sb, course_id: str, user_id: str, user_role: str | None) -> None:
    """Q-c: Restrict course content (recordings, resources, curriculum) to enrolled students and staff."""
    if user_role in {"admin", "course_manager"}:
        return
    student_rows = (
        sb.table("students")
        .select("id")
        .eq("user_id", user_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not student_rows:
        raise HTTPException(status_code=403, detail="not_registered")
    student_id = student_rows[0]["id"]
    enroll_rows = (
        sb.table("course_enrollments")
        .select("student_id")
        .eq("course_id", str(course_id))
        .eq("student_id", str(student_id))
        .limit(1)
        .execute()
        .data
        or []
    )
    if not enroll_rows:
        raise HTTPException(status_code=403, detail="not_registered")


def _course_id_for_recording(sb, recording_id: str) -> str:
    rows = (
        sb.table("course_recordings")
        .select("id,course_id")
        .eq("id", recording_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"not_found, recording_id={recording_id}")
    return str(rows[0]["course_id"])


def list_course_recordings(
    course_id: str,
    *,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None,
) -> CourseRecordingsListResponse:
    sb = get_supabase_client()
    if user_id is not None:
        ensure_course_content_access(sb, course_id, user_id, user_role)
    try:
        resp = (
            sb.table("course_recordings")
            .select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at")
            .eq("course_id", course_id)
            .order("session_date", desc=True)
            .order("created_at", desc=True)
            .execute()
        )
    except Exception:
        resp = None
    if not resp:
        raise HTTPException(status_code=404, detail=f"not_found, course_id={course_id}")
    return CourseRecordingsListResponse(items=resp.data or [])


def list_course_resources(
    course_id: str,
    *,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None,
) -> CourseResourcesListResponse:
    if user_id is not None:
        sb = get_supabase_client()
        ensure_course_content_access(sb, course_id, user_id, user_role)
    items = list_course_resources_for_course(course_id)
    return CourseResourcesListResponse(items=items)


COURSE_FINDER_ROLES = {"admin", "course_manager", "qr-moderator"}


def _has_course_admin_privileges(role: str) -> bool:
    return role in {"admin", "course_manager"}


def create_recording(course_id: str, payload: CreateRecordingRequest, user_role: str) -> CreateRecordingResponse:
    if not _has_course_admin_privileges(user_role):
        raise HTTPException(status_code=403, detail="insufficient_role")
    sb = get_supabase_client()
    insert_payload = {
        "course_id": str(course_id),
        "title": payload.title,
        "session_date": str(payload.session_date) if payload.session_date else None,
        "audio_url": payload.audio_url,
        "cover_image_url": payload.cover_image_url,
        "duration_sec": payload.duration_sec,
    }
    rec = sb.table("course_recordings").insert(insert_payload).execute().data[0]
    return CreateRecordingResponse(recording=rec)


def create_course_resource(course_id: str, payload: CreateCourseResourceRequest, user_role: str) -> CreateCourseResourceResponse:
    if not _has_course_admin_privileges(user_role):
        raise HTTPException(status_code=403, detail="insufficient_role")
    resource = create_course_resource_for_course(course_id, payload)
    return CreateCourseResourceResponse(resource=resource)



def _student_names_by_id(sb, student_ids: list[str]) -> Dict[str, str | None]:
    unique_ids = list(dict.fromkeys(sid for sid in student_ids if sid))
    if not unique_ids:
        return {}
    rows = read_all_in(
        lambda: sb.table("students").select("id,first_name,last_name"),
        "id",
        unique_ids,
    )
    names: Dict[str, str | None] = {}
    for row in rows:
        sid = row.get("id")
        if not sid:
            continue
        first = (row.get("first_name") or "").strip()
        last = (row.get("last_name") or "").strip()
        names[sid] = f"{first} {last}".strip() or None
    return names


def list_recording_comments(
    recording_id: str,
    parent_id: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 10,
    *,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None,
) -> RecordingCommentsListResponse:
    sb = get_supabase_client()
    if user_id is not None:
        course_id = _course_id_for_recording(sb, recording_id)
        ensure_course_content_access(sb, course_id, user_id, user_role)
    # Build base query
    q = sb.table("recording_comments").select("id,recording_id,student_id,body,sentiment,created_at,parent_id").eq("recording_id", recording_id)
    if parent_id is None:
        q = q.is_('parent_id', None)
    else:
        q = q.eq('parent_id', parent_id)
    if cursor:
        before, before_id = decode_timestamp_cursor(cursor)
        if before_id is None:  # a cursor from before ids were added: time only
            q = q.lt("created_at", before)
        else:
            q = apply_cursor(q, "created_at", "id", before, before_id)
    resp = q.order("created_at", desc=True).order("id", desc=True).limit(limit + 1).execute()
    data = resp.data or []
    has_more = len(data) > limit
    if has_more:
        data = data[:limit]
        next_cursor = encode_timestamp_cursor(data[-1]["created_at"], data[-1]["id"])
    else:
        next_cursor = None
    # For each comment, fetch reply_count
    comment_ids = [c["id"] for c in data]
    reply_counts = {cid: 0 for cid in comment_ids}
    if comment_ids:
        # Supabase/PostgREST doesn't support .group(), so fetch all replies and count in Python
        reply_resp = sb.table("recording_comments").select("parent_id").in_("parent_id", comment_ids).execute()
        for row in reply_resp.data or []:
            pid = row.get("parent_id")
            if pid in reply_counts:
                reply_counts[pid] += 1
    # Fetch author names for the returned page
    author_names = _student_names_by_id(sb, [c.get("student_id") for c in data])
    # Compose response
    comments = []
    for c in data:
        comments.append(RecordingComment(
            id=c["id"],
            recording_id=c["recording_id"],
            student_id=c["student_id"],
            author_name=author_names.get(c["student_id"]),
            body=c["body"],
            sentiment=c["sentiment"],
            created_at=c["created_at"],
            parent_id=c.get("parent_id"),
            reply_count=reply_counts.get(c["id"], 0)
        ))
    comments = sorted(comments, key=lambda d: d.created_at)
    return RecordingCommentsListResponse(comments=comments, next_cursor=next_cursor, has_more=has_more)


def create_recording_comment(
    recording_id: str,
    user_id: str,
    payload: CreateRecordingCommentRequest,
    *,
    user_role: Optional[str] = None,
) -> CreateRecordingCommentResponse:
    sb = get_supabase_client()
    course_id = _course_id_for_recording(sb, recording_id)
    ensure_course_content_access(sb, course_id, user_id, user_role)
    student_id = get_student_id_by_userid(user_id)
    insert_payload = {
        "recording_id": recording_id,
        "student_id": student_id,
        "body": payload.body,
        "sentiment": payload.sentiment,
    }
    if payload.parent_id:
        parent_resp = (
            sb.table("recording_comments")
            .select("id,recording_id")
            .eq("id", payload.parent_id)
            .limit(1)
            .execute()
        )
        parent_row = parent_resp.data[0] if parent_resp.data else None
        if not parent_row or parent_row.get("recording_id") != recording_id:
            raise HTTPException(status_code=400, detail="invalid_parent_id")
        insert_payload["parent_id"] = payload.parent_id
    rec = sb.table("recording_comments").insert(insert_payload).execute().data[0]
    author_names = _student_names_by_id(sb, [student_id] if student_id else [])
    return CreateRecordingCommentResponse(comment={**rec, "author_name": author_names.get(student_id)})


def get_course_resource(
    resource_id: str,
    *,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None,
) -> ResourceDetailResponse:
    resource = get_course_resource_by_id(resource_id)
    if user_id is not None:
        sb = get_supabase_client()
        ensure_course_content_access(sb, str(resource.course_id), user_id, user_role)
    return ResourceDetailResponse(resource=resource)


def create_course(payload: CreateCourseRequest, role: str) -> CreateCourseResponse:
    if role != "admin":
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    # Auto-generate unique course code (6 hex chars from UUID) until insert succeeds (rare collision loop)
    attempt = 0
    while True:
        attempt += 1
        code = f"CRS-{uuid.uuid4().hex[:6].upper()}"
        try:
            data = sb.table("courses").insert({
                "code": code,
                "title": payload.title,
                "description": payload.description,
                "cover_image_url": payload.cover_image_url,
            }).execute().data[0]
            return CreateCourseResponse(course=data)
        except Exception as e:  # pragma: no cover - Supabase Python client raises generic errors
            # If unique violation, retry a few times; else re-raise
            msg = str(e).lower()
            if "duplicate" in msg and attempt < 5:
                continue
            raise


def update_course(course_id: str, payload: UpdateCourseRequest, role: str) -> UpdateCourseResponse:
    if not _has_course_admin_privileges(role):
        raise HTTPException(status_code=403, detail="forbidden")

    sb = get_supabase_client()
    update_payload = {k: v for k, v in payload.dict(exclude_unset=True).items() if v is not None}
    if not update_payload:
        data = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").eq("id", course_id).single().execute().data
        return UpdateCourseResponse(course=data)
    data = sb.table("courses").update(update_payload).eq("id", course_id).execute().data[0]
    return UpdateCourseResponse(course=data)


def _student_ids_from_member_ids(sb, ids: list[str]) -> list[str]:
    """Staff only ever see GG-... member IDs, so those are accepted next to the database ids."""
    wanted = {sid: sid.strip().upper() for sid in ids if sid.strip().upper().startswith("GG-")}
    if not wanted:
        return ids
    rows = read_all_in(
        lambda: sb.table("students").select("id,member_id"),
        "member_id",
        list(wanted.values()),
    )
    by_member_id = {row["member_id"]: row["id"] for row in rows}
    unknown = [member_id for member_id in dict.fromkeys(wanted.values()) if member_id not in by_member_id]
    if unknown:
        raise HTTPException(status_code=404, detail=f"No student with the ID {', '.join(unknown)}")
    return [by_member_id[wanted[sid]] if sid in wanted else sid for sid in ids]


def upsert_enrollments(course_id: str, payload: EnrollmentUpsertRequest, role: str) -> EnrollmentUpsertResponse:
    if not _has_course_admin_privileges(role):
        raise HTTPException(status_code=403, detail="forbidden")

    sb = get_supabase_client()
    run_id = resolve_run_for_course(sb, course_id, payload.run_id)["id"]

    # Duplicate ids in the request count as "already", as they did before.
    # Some batches can be large, so read existing rows in chunks the same way
    # other enrollment queries do. Duplicate ids in one chunk are collapsed by
    # the dict.fromkeys above.
    student_ids = list(dict.fromkeys(_student_ids_from_member_ids(sb, payload.student_ids)))
    existing_rows = []
    for start in range(0, len(student_ids), 100):
        chunk = student_ids[start:start + 100]
        existing_rows.extend(
            sb.table("course_enrollments")
            .select("id,student_id,completed_at")
            .eq("run_id", run_id)
            .in_("student_id", chunk)
            .execute()
            .data
            or []
        )
    existing_by_student = {row["student_id"]: row for row in existing_rows}
    new_ids = [sid for sid in student_ids if sid not in existing_by_student]

    if new_ids:
        rows = []
        for sid in new_ids:
            row = {"course_id": course_id, "run_id": run_id, "student_id": sid}
            if payload.completed:
                row["completed_at"] = "now()"
            rows.append(row)
        sb.table("course_enrollments").insert(rows).execute()

    completed = 0
    if payload.completed:
        ids_to_mark = [
            row["id"] for row in existing_rows if not row.get("completed_at")
        ]
        for start in range(0, len(ids_to_mark), 100):
            sb.table("course_enrollments").update({"completed_at": "now()"}).in_(
                "id", ids_to_mark[start:start + 100]
            ).execute()
        completed = len(new_ids) + len(ids_to_mark)

    return EnrollmentUpsertResponse(
        added=len(new_ids),
        already=len(payload.student_ids) - len(new_ids),
        marked_completed=completed,
    )


def get_recording(
    recording_id: str,
    *,
    user_id: Optional[str] = None,
    user_role: Optional[str] = None,
) -> RecordingDetailResponse:
    sb = get_supabase_client()
    try:
        data = sb.table("course_recordings").select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at").eq("id", recording_id).single().execute().data
    except Exception:
        data = None
    if not data:
        raise HTTPException(status_code=404, detail=f"not_found, recording_id={recording_id}")
    if user_id is not None:
        ensure_course_content_access(sb, str(data["course_id"]), user_id, user_role)
    return RecordingDetailResponse(recording=data)


def list_enrollments(
    course_id: str,
    role: str,
    *,
    search: str | None = None,
    department: str | None = None,
    batch: str | None = None,
    gender: str | None = None,
) -> EnrollmentListResponse:
    if not _has_course_admin_privileges(role):
        raise HTTPException(status_code=403, detail="forbidden")

    sb = get_supabase_client()
    # Need student metadata; do manual join since Supabase python client lacks ORM joins. Assuming students table holds profile fields.
    include_ids = True
    try:
        enroll_rows = read_all(
            lambda: sb.table("course_enrollments")
            .select("id,student_id,completed_at,enrolled_at")
            .eq("course_id", course_id)
            .order("enrolled_at", desc=True)
        )
    except APIError as exc:
        if "course_enrollments.id" not in str(exc):
            raise
        include_ids = False
        enroll_rows = (
            sb.table("course_enrollments")
            .select("student_id,completed_at,enrolled_at")
            .eq("course_id", course_id)
            .order("enrolled_at", desc=True)
            .execute()
            .data
            or []
        )
    if not enroll_rows:
        return EnrollmentListResponse(items=[])
    # Collect student ids
    student_ids = list({r["student_id"] for r in enroll_rows if r.get("student_id")})
    # Fetch in batches of 100 just in case
    current_ec = ethiopian_year(clock.now().date())
    student_meta: Dict[str, Dict[str, object]] = {}
    if student_ids:
        # Supabase limitation: use 'in_' filter
        for chunk_start in range(0, len(student_ids), 100):
            chunk = student_ids[chunk_start: chunk_start + 100]
            resp = (
                sb.table("students")
                .select("id,member_id,first_name,last_name,academic_year,batch_year,department,gender")
                .in_("id", chunk)
                .execute()
            )
            for s in (resp.data or []):
                first = s.get("first_name") or ""
                last = s.get("last_name") or ""
                full = (first + " " + last).strip() or s.get("id")
                student_meta[s.get("id")] = {
                    "member_id": s.get("member_id"),
                    "student_name": full,
                    "academic_year": s.get("academic_year"),
                    "batch_year": student_batch_year(s, current_ec),
                    "year_of_study": student_year_of_study(s, current_ec),
                    "department": s.get("department"),
                    "gender": s.get("gender"),
                }

    def _normalize_filter_value(value: str | None) -> str | None:
        if not value:
            return None
        val = value.strip().lower()
        if not val or val in {"all", "any"}:
            return None
        return val

    search_lc = (search or "").strip().lower()
    department_filter = _normalize_filter_value(department)
    batch_filter = _normalize_filter_value(batch)
    batch_year_filter = int(batch_filter) if batch_filter and batch_filter.isdigit() else None
    gender_filter = _normalize_filter_value(gender)
    enriched = []
    for r in enroll_rows:
        meta = student_meta.get(r.get("student_id"), {})
        haystack = " ".join(
            filter(None, [str(meta.get("student_name") or ""), str(meta.get("member_id") or ""), r.get("student_id")])
        ).strip().lower()
        if search_lc and search_lc not in haystack:
            continue
        if department_filter:
            dept_val = (str(meta.get("department") or "")).strip().lower()
            if not dept_val or dept_val != department_filter:
                continue
        if batch_filter:
            if batch_year_filter is not None:
                if meta.get("batch_year") != batch_year_filter:
                    continue
            else:
                year_val = (str(meta.get("academic_year") or "")).strip().lower()
                if not year_val or year_val != batch_filter:
                    continue
        if gender_filter:
            gender_val = (str(meta.get("gender") or "")).strip().lower()
            if not gender_val or gender_val != gender_filter:
                continue
        enriched.append({
            "id": r.get("id") if include_ids else None,
            "student_id": r.get("student_id"),
            "member_id": meta.get("member_id"),
            "student_name": meta.get("student_name"),
            "department": meta.get("department"),
            "academic_year": meta.get("academic_year"),
            "batch_year": meta.get("batch_year"),
            "year_of_study": meta.get("year_of_study"),
            "gender": meta.get("gender"),
            "enrolled_at": r.get("enrolled_at"),
            "completed_at": r.get("completed_at"),
        })
    return EnrollmentListResponse(items=enriched)


def list_enrollment_candidates(
    course_id: str,
    role: str,
    *,
    search: str | None = None,
    department: str | None = None,
    batch: str | None = None,
    gender: str | None = None,
    limit: int = 50,
) -> EnrollmentCandidatesResponse:
    if not _has_course_admin_privileges(role):
        raise HTTPException(status_code=403, detail="forbidden")

    sb = get_supabase_client()
    enrolled = read_all(lambda: sb.table("course_enrollments").select("student_id").eq("course_id", course_id))
    enrolled_ids = {row.get("student_id") for row in enrolled if row.get("student_id")}

    current_ec = ethiopian_year(clock.now().date())
    batch_raw = (batch or "").strip()
    batch_year_filter = int(batch_raw) if batch_raw.isdigit() else None

    def students_query():
        query = (
            sb.table("students")
            .select("id,member_id,first_name,last_name,department,academic_year,batch_year,gender,account_verified")
            .order("first_name")
        )
        if department:
            query = query.eq("department", department)
        if batch and batch_year_filter is None:
            query = query.eq("academic_year", batch)
        if gender:
            query = query.eq("gender", gender)
        return query

    rows = read_all(students_query)

    search_lc = (search or "").strip().lower()
    items = []
    for r in rows:
        student_id = r.get("id")
        if not student_id or student_id in enrolled_ids:
            continue
        if r.get("account_verified") in {"graduated", "pending", "rejected", "disabled"}:
            continue
        derived_batch = student_batch_year(r, current_ec)
        if batch_year_filter is not None and derived_batch != batch_year_filter:
            continue
        first = r.get("first_name") or ""
        last = r.get("last_name") or ""
        full_name = (first + " " + last).strip() or student_id
        if search_lc:
            haystack = " ".join([first, last, full_name, str(r.get("member_id") or ""), student_id]).lower()
            if search_lc not in haystack:
                continue
        items.append({
            "student_id": student_id,
            "member_id": r.get("member_id"),
            "student_name": full_name,
            "department": r.get("department"),
            "academic_year": r.get("academic_year"),
            "batch_year": derived_batch,
            "year_of_study": student_year_of_study(r, current_ec),
            "gender": r.get("gender"),
        })
        if len(items) >= limit:
            break

    return EnrollmentCandidatesResponse(items=items)


def list_courses_admin(role: str) -> AdminCoursesListResponse:
    if role not in COURSE_FINDER_ROLES:
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    resp = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").order("created_at", desc=True).execute()
    return AdminCoursesListResponse(items=resp.data or [])


def get_course_admin(course_id: str, role: str) -> CourseDetailResponse:
    if role not in COURSE_FINDER_ROLES:
        raise HTTPException(status_code=403, detail="forbidden")

    sb = get_supabase_client()
    data = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").eq("id", course_id).single().execute().data
    if not data:
        raise HTTPException(status_code=404, detail="not_found")
    return CourseDetailResponse(course=data)


def delete_enrollment(course_id: str, enrollment_id: str, role: str) -> DeleteEnrollmentResponse:
    if not _has_course_admin_privileges(role):
        raise HTTPException(status_code=403, detail="forbidden")


    sb = get_supabase_client()
    # Ensure enrollment belongs to course
    existing = sb.table("course_enrollments").select("id").eq("id", enrollment_id).eq("course_id", course_id).single().execute().data
    if not existing:
        raise HTTPException(status_code=404, detail="not_found")
    sb.table("course_enrollments").delete().eq("id", enrollment_id).execute()
    return DeleteEnrollmentResponse(deleted=True, enrollment_id=str(enrollment_id))
