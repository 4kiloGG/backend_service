from fastapi import APIRouter, Depends, Query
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
from services.courses import (
    list_my_courses,
    list_course_recordings,
    create_recording,
    list_recording_comments,
    create_recording_comment,
    create_course,
    update_course,
    upsert_enrollments,
    get_recording,
    list_enrollments,
    list_courses_admin,
    get_course_admin,
    delete_enrollment,
)
from security.authz import get_current_user, UserContext, require_role
from services.reactions import set_reaction as svc_set_reaction, remove_reaction as svc_remove_reaction, get_reaction_summary as svc_get_summary
from schemas.reactions import ReactionRequest, ReactionSummaryResponse
from fastapi import HTTPException

router = APIRouter(prefix="/courses", tags=["Courses"])


@router.get("/my", response_model=MyCoursesResponse, dependencies=[Depends(require_role("student", "admin"))])
def my_courses_route(user: UserContext = Depends(get_current_user)):
    return list_my_courses(user.user_id)


@router.get("/{course_id}/recordings", response_model=CourseRecordingsListResponse, dependencies=[Depends(require_role("student", "admin"))])
def course_recordings_route(course_id: str):
    return list_course_recordings(course_id)


@router.post("/{course_id}/recordings", response_model=CreateRecordingResponse, dependencies=[Depends(require_role("admin"))])
def create_recording_route(course_id: str, payload: CreateRecordingRequest, user: UserContext = Depends(get_current_user)):
    return create_recording(course_id, payload, user.role)



@router.get("/recordings/{recording_id}/comments", response_model=RecordingCommentsListResponse, dependencies=[Depends(require_role("student", "admin"))])
def list_recording_comments_route(
    recording_id: str,
    parent_id: str | None = Query(None),
    cursor: str | None = Query(None),
    limit: int = Query(50, le=100)
):
    return list_recording_comments(recording_id, parent_id=parent_id, cursor=cursor, limit=limit)


@router.post("/recordings/{recording_id}/comments", response_model=CreateRecordingCommentResponse, dependencies=[Depends(require_role("student", "admin"))])
def create_recording_comment_route(recording_id: str, payload: CreateRecordingCommentRequest, user: UserContext = Depends(get_current_user)):
    return create_recording_comment(recording_id, user.user_id, payload)


@router.patch("/{course_id}", response_model=UpdateCourseResponse, dependencies=[Depends(require_role("admin"))])
def update_course_route(course_id: str, payload: UpdateCourseRequest, user: UserContext = Depends(get_current_user)):
    return update_course(course_id, payload, user.role)


@router.post("/{course_id}/enrollments", response_model=EnrollmentUpsertResponse, dependencies=[Depends(require_role("admin"))])
def upsert_enrollments_route(course_id: str, payload: EnrollmentUpsertRequest, user: UserContext = Depends(get_current_user)):
    return upsert_enrollments(course_id, payload, user.role)


@router.get("/recordings/{recording_id}", response_model=RecordingDetailResponse, dependencies=[Depends(require_role("student", "admin"))])
def recording_detail_route(recording_id: str):
    return get_recording(recording_id)


@router.get("/{course_id}/enrollments", response_model=EnrollmentListResponse, dependencies=[Depends(require_role("admin"))])
def list_enrollments_route(course_id: str, user: UserContext = Depends(get_current_user)):
    return list_enrollments(course_id, user.role)


@router.delete("/{course_id}/enrollments/{enrollment_id}", response_model=DeleteEnrollmentResponse, dependencies=[Depends(require_role("admin"))])
def delete_enrollment_route(course_id: str, enrollment_id: str, user: UserContext = Depends(get_current_user)):
    return delete_enrollment(course_id, enrollment_id, user.role)



# Support both /courses and /courses/ for GET
@router.get("", response_model=AdminCoursesListResponse, dependencies=[Depends(require_role("admin"))])
@router.get("/", response_model=AdminCoursesListResponse, dependencies=[Depends(require_role("admin"))])
def admin_list_courses(user: UserContext = Depends(get_current_user)):
    return list_courses_admin(user.role)

# Support both /courses and /courses/ for POST
@router.post("", response_model=CreateCourseResponse, dependencies=[Depends(require_role("admin"))])
@router.post("/", response_model=CreateCourseResponse, dependencies=[Depends(require_role("admin"))])
def create_course_route(payload: CreateCourseRequest, user: UserContext = Depends(get_current_user)):
    """Create a new course (code auto-generated server-side)."""
    return create_course(payload, user.role)

@router.get("/{course_id}", response_model=CourseDetailResponse, dependencies=[Depends(require_role("admin"))])
def admin_get_course(course_id: str, user: UserContext = Depends(get_current_user)):
    return get_course_admin(course_id, user.role)


# Reactions for recording comments --------------------------------------------
@router.put("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "admin"))])
def put_recording_comment_reaction(comment_id: str, payload: ReactionRequest, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("recording_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="recording_comment_not_found")
    summary = svc_set_reaction(user.user_id, "recording_comment", comment_id, payload.reaction)
    return ReactionSummaryResponse(**summary)


@router.delete("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "admin"))])
def delete_recording_comment_reaction(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("recording_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="recording_comment_not_found")
    summary = svc_remove_reaction(user.user_id, "recording_comment", comment_id)
    return ReactionSummaryResponse(**summary)


@router.get("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "admin"))])
def get_recording_comment_reaction_summary(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    row = sb.table("recording_comments").select("id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="recording_comment_not_found")
    summary = svc_get_summary(user.user_id, "recording_comment", comment_id)
    return ReactionSummaryResponse(**summary)
