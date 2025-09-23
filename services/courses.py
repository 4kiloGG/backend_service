# ...existing imports...
from core.supabase.client import get_supabase_client
from utils.uuid_utils import ensure_uuid
# from utils import get_student_id_by_userid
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
    AdminCoursesListResponse,
    CourseDetailResponse,
    DeleteEnrollmentResponse,
)
from fastapi import HTTPException
from typing import Optional
import uuid

def get_student_id_by_userid(user_id):
    """
    Fetches the student id for a given user_id from the students table using Supabase.

    Args:
        user_id (str): UUID of the user.

    Returns:
        str: Student id (UUID) if found, else None.
    """
    sb = get_supabase_client()
    response = sb.table("students").select("id").eq("user_id", user_id).single().execute()
    data = response.data
    return data["id"] if data else None

def list_my_courses(user_id: str) -> MyCoursesResponse:
    user_id = ensure_uuid(user_id, "user_id")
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
    print("list_my_courses response:", resp)
    return MyCoursesResponse(items=resp.data or [])


def list_course_recordings(course_id: str) -> CourseRecordingsListResponse:
    course_id = ensure_uuid(course_id, "course_id")
    sb = get_supabase_client()
    resp = (
        sb.table("course_recordings")
        .select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at")
        .eq("course_id", course_id)
        .order("session_date", desc=True)
        .order("created_at", desc=True)
        .execute()
    )
    return CourseRecordingsListResponse(items=resp.data or [])


def create_recording(course_id: str, payload: CreateRecordingRequest, user_role: str) -> CreateRecordingResponse:
    course_id = ensure_uuid(course_id, "course_id")
    if user_role != "admin":
        raise HTTPException(status_code=403, detail="Only admin can create recordings")
    sb = get_supabase_client()
    insert_payload = {
        "course_id": course_id,
        "title": payload.title,
        "session_date": str(payload.session_date) if payload.session_date else None,
        "audio_url": payload.audio_url,
        "cover_image_url": payload.cover_image_url,
        "duration_sec": payload.duration_sec,
    }
    rec = sb.table("course_recordings").insert(insert_payload).execute().data[0]
    return CreateRecordingResponse(recording=rec)


def list_recording_comments(recording_id: str, cursor: Optional[str] = None, limit: int = 50) -> RecordingCommentsListResponse:
    recording_id = ensure_uuid(recording_id, "recording_id")
    sb = get_supabase_client()
    q = sb.table("recording_comments").select("id,recording_id,student_id,body,sentiment,created_at").eq("recording_id", recording_id)
    # Simple cursor: created_at < cursor_timestamp (ISO string)
    if cursor:
        q = q.lt("created_at", cursor)
    resp = q.order("created_at", desc=True).limit(limit + 1).execute()
    data = resp.data or []
    next_cursor = None
    if len(data) > limit:
        next_cursor = data[-1]["created_at"]
        data = data[:limit]
    # Return chronological asc for UI readability
    data_sorted = sorted(data, key=lambda d: d["created_at"])
    return RecordingCommentsListResponse(items=data_sorted, next_cursor=next_cursor)


def create_recording_comment(recording_id: str, student_id: str, payload: CreateRecordingCommentRequest) -> CreateRecordingCommentResponse:
    recording_id = ensure_uuid(recording_id, "recording_id")
    student_id = ensure_uuid(student_id, "student_id")
    sb = get_supabase_client()
    insert_payload = {
        "recording_id": recording_id,
        "student_id": student_id,
        "body": payload.body,
        "sentiment": payload.sentiment,
    }
    rec = sb.table("recording_comments").insert(insert_payload).execute().data[0]
    return CreateRecordingCommentResponse(comment=rec)


def create_course(payload: CreateCourseRequest, role: str) -> CreateCourseResponse:
    if role != "admin":
        from fastapi import HTTPException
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


def update_course(course_id: uuid.UUID, payload: UpdateCourseRequest, role: str) -> UpdateCourseResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    update_payload = {k: v for k, v in payload.dict(exclude_unset=True).items() if v is not None}
    if not update_payload:
        data = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").eq("id", course_id).single().execute().data
        return UpdateCourseResponse(course=data)
    data = sb.table("courses").update(update_payload).eq("id", course_id).execute().data[0]
    return UpdateCourseResponse(course=data)


def upsert_enrollments(course_id: uuid.UUID, payload: EnrollmentUpsertRequest, role: str) -> EnrollmentUpsertResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    added = 0
    already = 0
    completed = 0
    for sid in payload.student_ids:
        # Check existing
        existing = sb.table("course_enrollments").select("completed_at").eq("course_id", course_id).eq("student_id", sid).execute().data
        if not existing:
            row = {"course_id": course_id, "student_id": sid}
            if payload.completed:
                row["completed_at"] = "now()"
            sb.table("course_enrollments").insert(row).execute()
            added += 1
            if payload.completed:
                completed += 1
        else:
            already += 1
            if payload.completed and not existing[0].get("completed_at"):
                sb.table("course_enrollments").update({"completed_at": "now()"}).eq("id", existing[0]["id"]).execute()
                completed += 1
    return EnrollmentUpsertResponse(added=added, already=already, marked_completed=completed)


def get_recording(recording_id: uuid.UUID) -> RecordingDetailResponse:
    sb = get_supabase_client()
    data = sb.table("course_recordings").select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at").eq("id", recording_id).single().execute().data
    if not data:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="not_found")
    return RecordingDetailResponse(recording=data)


def list_enrollments(course_id: uuid.UUID, role: str) -> EnrollmentListResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    # Need student names; do manual join since Supabase python client lacks ORM joins. Assuming students table holds first_name,last_name.
    enroll_resp = sb.table("course_enrollments").select("student_id,completed_at").eq("course_id", course_id).order("enrolled_at", desc=True).execute()
    enroll_rows = enroll_resp.data or []
    if not enroll_rows:
        return EnrollmentListResponse(items=[])
    # Collect student ids
    student_ids = list({r["student_id"] for r in enroll_rows if r.get("student_id")})
    # Fetch in batches of 1000 just in case
    names: dict[str, str] = {}
    if student_ids:
        # Supabase limitation: use 'in_' filter
        for chunk_start in range(0, len(student_ids), 100):
            chunk = student_ids[chunk_start: chunk_start + 100]
            resp = sb.table("students").select("id,first_name,last_name,academic_year").in_("id", chunk).execute()
            for s in (resp.data or []):
                first = s.get("first_name") or ""
                last = s.get("last_name") or ""
                full = (first + " " + last).strip() or s.get("id")
                names[s.get("id")] = (full, s.get("academic_year"))
    enriched = []
    for r in enroll_rows:
        name_tuple = names.get(r.get("student_id"))
        if isinstance(name_tuple, tuple):
            full_name, year = name_tuple
        else:
            full_name, year = name_tuple, None
        enriched.append({
            "id": r.get("id"),
            "student_id": r.get("student_id"),
            "completed_at": r.get("completed_at"),
            "student_name": full_name,
            "academic_year": year,
        })
    return EnrollmentListResponse(items=enriched)


def list_courses_admin(role: str) -> AdminCoursesListResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    resp = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").order("created_at", desc=True).execute()
    return AdminCoursesListResponse(items=resp.data or [])


def get_course_admin(course_id: uuid.UUID, role: str) -> CourseDetailResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    data = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").eq("id", course_id).single().execute().data
    if not data:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="not_found")
    return CourseDetailResponse(course=data)


def delete_enrollment(course_id: uuid.UUID, enrollment_id: uuid.UUID, role: str) -> DeleteEnrollmentResponse:
    if role != "admin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    # Ensure enrollment belongs to course
    existing = sb.table("course_enrollments").select("id").eq("id", enrollment_id).eq("course_id", course_id).single().execute().data
    if not existing:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="not_found")
    sb.table("course_enrollments").delete().eq("id", enrollment_id).execute()
    return DeleteEnrollmentResponse(deleted=True, enrollment_id=enrollment_id)
