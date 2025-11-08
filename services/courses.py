from datetime import date
from typing import List, Optional

from core.supabase.client import get_supabase_client
from .utils import get_student_id_by_userid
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


def list_course_recordings(course_id: str) -> CourseRecordingsListResponse:
    sb = get_supabase_client()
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
def list_course_resources(course_id: str) -> CourseResourcesListResponse:
    items = list_course_resources_for_course(course_id)
    return CourseResourcesListResponse(items=items)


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



def list_recording_comments(
    recording_id: str,
    parent_id: Optional[str] = None,
    cursor: Optional[str] = None,
    limit: int = 10
) -> RecordingCommentsListResponse:
    sb = get_supabase_client()
    # Build base query
    q = sb.table("recording_comments").select("id,recording_id,student_id,body,sentiment,created_at,parent_id").eq("recording_id", recording_id)
    if parent_id is None:
        q = q.is_('parent_id', None)
    else:
        q = q.eq('parent_id', parent_id)
    if cursor:
        q = q.lt("created_at", cursor)
    resp = q.order("created_at", desc=True).limit(limit + 1).execute()
    data = resp.data or []
    has_more = len(data) > limit
    if has_more:
        next_cursor = data[-1]["created_at"]
        data = data[:limit]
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
    # Compose response
    comments = []
    for c in data:
        comments.append(RecordingComment(
            id=c["id"],
            recording_id=c["recording_id"],
            student_id=c["student_id"],
            body=c["body"],
            sentiment=c["sentiment"],
            created_at=c["created_at"],
            parent_id=c.get("parent_id"),
            reply_count=reply_counts.get(c["id"], 0)
        ))
    comments = sorted(comments, key=lambda d: d.created_at)
    return RecordingCommentsListResponse(comments=comments, next_cursor=next_cursor, has_more=has_more)


def create_recording_comment(recording_id: str, user_id: str, payload: CreateRecordingCommentRequest) -> CreateRecordingCommentResponse:
    sb = get_supabase_client()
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
    return CreateRecordingCommentResponse(comment=rec)


def get_course_resource(resource_id: str) -> ResourceDetailResponse:
    resource = get_course_resource_by_id(resource_id)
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


def upsert_enrollments(course_id: str, payload: EnrollmentUpsertRequest, role: str) -> EnrollmentUpsertResponse:
    if not _has_course_admin_privileges(role):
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


def get_recording(recording_id: str) -> RecordingDetailResponse:
    sb = get_supabase_client()
    try:
        data = sb.table("course_recordings").select("id,course_id,title,session_date,audio_url,cover_image_url,duration_sec,created_at").eq("id", recording_id).single().execute().data
    except Exception:
        data = None
    if not data:
        raise HTTPException(status_code=404, detail=f"not_found, recording_id={recording_id}")
    return RecordingDetailResponse(recording=data)


def list_enrollments(course_id: str, role: str) -> EnrollmentListResponse:
    if not _has_course_admin_privileges(role):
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
            "student_id": r.get("student_id"),
            "completed_at": r.get("completed_at"),
            "student_name": full_name,
            "academic_year": year,
        })
    return EnrollmentListResponse(items=enriched)


def list_courses_admin(role: str) -> AdminCoursesListResponse:
    if role != "admin":
        raise HTTPException(status_code=403, detail="forbidden")
    sb = get_supabase_client()
    resp = sb.table("courses").select("id,code,title,description,status,cover_image_url,created_at").order("created_at", desc=True).execute()
    return AdminCoursesListResponse(items=resp.data or [])


def get_course_admin(course_id: str, role: str) -> CourseDetailResponse:
    if role != "admin":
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
