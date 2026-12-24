from fastapi import APIRouter, Depends, Query
from fastapi import APIRouter, Depends, Query, Response
from schemas.courses import (
    MyCoursesResponse,
    CourseRecordingsListResponse,
    CourseResourcesListResponse,
    CreateRecordingRequest,
    CreateRecordingResponse,
    RecordingCommentsListResponse,
    CreateRecordingCommentRequest,
    CreateRecordingCommentResponse,
    CreateCourseResourceRequest,
    CreateCourseResourceResponse,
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
    ResourceDetailResponse,
)
from schemas.course_curriculum import (
    CourseCurriculumResponse,
    CourseOfferingCreateRequest,
    CourseOfferingDetail,
    CourseOfferingUpdateRequest,
    CourseWeekCreateRequest,
    CourseWeekDetail,
    CourseWeekPublishRequest,
    ChapterCreateRequest,
    CourseChapterSessionSummary,
    CourseChapterSummary,
    ChapterSessionCreateRequest,
        ChapterSessionUpdateRequest,
    SessionBlockCreateRequest,
        SessionBlockUpdateRequest,
    SessionBlock,
    SessionResourceCreateRequest,
        SessionResourceUpdateRequest,
    SessionResource,
    CourseWeekWithSessionsResponse,
    CurrentSessionWindowResponse,
    WeekQuizCreateRequest,
    WeekQuizUpdateRequest,
    QuizQuestionAdminResponse,
    QuizQuestion,
    QuizQuestionCreateRequest,
    QuizQuestionUpdateRequest,
    WeekQuizLearnerResponse,
    QuizAttemptSubmitRequest,
    QuizAttemptSummary,
    QuizAttemptListResponse,
)
from services.courses import (
    ensure_course_content_access,
    list_my_courses,
    list_course_recordings,
    list_course_resources,
    create_recording,
    create_course_resource,
    list_recording_comments,
    create_recording_comment,
    create_course,
    update_course,
    upsert_enrollments,
    get_recording,
    get_course_resource,
    list_enrollments,
    list_enrollment_candidates,
    list_courses_admin,
    get_course_admin,
    delete_enrollment,
)
from services.course_curriculum import (
    attach_resource_to_block,
    create_chapter,
    create_chapter_session,
    create_offering,
    create_session_block,
    create_week,
    get_offering_curriculum,
    list_offerings_for_course,
    get_offering_detail,
    get_week_with_sessions,
    get_current_session_window,
    list_chapters,
    list_sessions_for_week,
    toggle_week_publish,
    update_offering,
        update_chapter_session,
        delete_chapter_session,
        update_session_block,
        delete_session_block,
        update_session_resource,
        delete_session_resource,
)
from services.course_curriculum.quizzes import (
    get_week_quiz_admin,
    create_week_quiz,
    update_week_quiz,
    delete_week_quiz,
    create_quiz_question,
    update_quiz_question,
    delete_quiz_question,
    get_week_quiz_for_student,
    submit_quiz_attempt,
    list_quiz_attempts,
    list_my_quiz_attempts,
)
from security.authz import get_current_user, UserContext, require_role
from services.reactions import set_reaction as svc_set_reaction, remove_reaction as svc_remove_reaction, get_reaction_summary as svc_get_summary
from schemas.reactions import ReactionRequest, ReactionSummaryResponse
from fastapi import HTTPException

router = APIRouter(prefix="/courses", tags=["Courses"])

# Staff who need to find a course: managers run it, moderators show its offerings' QR.
COURSE_FINDERS = ("admin", "course_manager", "qr-moderator")


@router.get("/my", response_model=MyCoursesResponse, dependencies=[Depends(require_role("student", "admin"))])
def my_courses_route(user: UserContext = Depends(get_current_user)):
    return list_my_courses(user.user_id)


@router.get("/{course_id}/recordings", response_model=CourseRecordingsListResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def course_recordings_route(course_id: str, user: UserContext = Depends(get_current_user)):
    return list_course_recordings(course_id, user_id=user.user_id, user_role=user.role)


@router.post("/{course_id}/recordings", response_model=CreateRecordingResponse, dependencies=[Depends(require_role("admin"))])
def create_recording_route(course_id: str, payload: CreateRecordingRequest, user: UserContext = Depends(get_current_user)):
    return create_recording(course_id, payload, user.role)



@router.get("/{course_id}/resources", response_model=CourseResourcesListResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def course_resources_route(course_id: str, user: UserContext = Depends(get_current_user)):
    return list_course_resources(course_id, user_id=user.user_id, user_role=user.role)


@router.post("/{course_id}/resources", response_model=CreateCourseResourceResponse, dependencies=[Depends(require_role("admin", "course_manager"))])
def create_course_resource_route(course_id: str, payload: CreateCourseResourceRequest, user: UserContext = Depends(get_current_user)):
    return create_course_resource(course_id, payload, user.role)


@router.get("/resources/{resource_id}", response_model=ResourceDetailResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def course_resource_detail_route(resource_id: str, user: UserContext = Depends(get_current_user)):
    return get_course_resource(resource_id, user_id=user.user_id, user_role=user.role)


@router.get("/recordings/{recording_id}/comments", response_model=RecordingCommentsListResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def list_recording_comments_route(
    recording_id: str,
    parent_id: str | None = Query(None),
    cursor: str | None = Query(None),
    limit: int = Query(50, le=100),
    user: UserContext = Depends(get_current_user),
):
    return list_recording_comments(
        recording_id,
        parent_id=parent_id,
        cursor=cursor,
        limit=limit,
        user_id=user.user_id,
        user_role=user.role,
    )


@router.post("/recordings/{recording_id}/comments", response_model=CreateRecordingCommentResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def create_recording_comment_route(recording_id: str, payload: CreateRecordingCommentRequest, user: UserContext = Depends(get_current_user)):
    return create_recording_comment(recording_id, user.user_id, payload, user_role=user.role)


@router.patch("/{course_id}", response_model=UpdateCourseResponse, dependencies=[Depends(require_role("admin"))])
def update_course_route(course_id: str, payload: UpdateCourseRequest, user: UserContext = Depends(get_current_user)):
    return update_course(course_id, payload, user.role)


@router.post("/{course_id}/enrollments", response_model=EnrollmentUpsertResponse, dependencies=[Depends(require_role("admin"))])
def upsert_enrollments_route(course_id: str, payload: EnrollmentUpsertRequest, user: UserContext = Depends(get_current_user)):
    return upsert_enrollments(course_id, payload, user.role)


@router.get("/recordings/{recording_id}", response_model=RecordingDetailResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def recording_detail_route(recording_id: str, user: UserContext = Depends(get_current_user)):
    return get_recording(recording_id, user_id=user.user_id, user_role=user.role)


@router.get("/{course_id}/enrollments", response_model=EnrollmentListResponse, dependencies=[Depends(require_role("admin"))])
def list_enrollments_route(
    course_id: str,
    search: str | None = Query(None, description="Partial student name or ID"),
    department: str | None = Query(None, description="Department code"),
    batch: str | None = Query(None, description="Academic year / batch"),
    gender: str | None = Query(None, description="Gender filter"),
    user: UserContext = Depends(get_current_user)
):
    return list_enrollments(course_id, user.role, search=search, department=department, batch=batch, gender=gender)


@router.get(
    "/{course_id}/enrollment-candidates",
    response_model=EnrollmentCandidatesResponse,
    dependencies=[Depends(require_role("admin"))],
)
def list_enrollment_candidates_route(
    course_id: str,
    search: str | None = Query(None, description="Partial student name or ID"),
    department: str | None = Query(None, description="Department code"),
    batch: str | None = Query(None, description="Academic year / batch"),
    gender: str | None = Query(None, description="Gender filter"),
    limit: int = Query(50, ge=1, le=200),
    user: UserContext = Depends(get_current_user),
):
    return list_enrollment_candidates(
        course_id,
        user.role,
        search=search,
        department=department,
        batch=batch,
        gender=gender,
        limit=limit,
    )


@router.delete("/{course_id}/enrollments/{enrollment_id}", response_model=DeleteEnrollmentResponse, dependencies=[Depends(require_role("admin"))])
def delete_enrollment_route(course_id: str, enrollment_id: str, user: UserContext = Depends(get_current_user)):
    return delete_enrollment(course_id, enrollment_id, user.role)


@router.get(
    "/weeks/{week_id}/quiz",
    response_model=QuizQuestionAdminResponse,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def get_week_quiz_admin_route(week_id: str, user: UserContext = Depends(get_current_user)):
    return get_week_quiz_admin(week_id, user.role)


@router.post(
    "/weeks/{week_id}/quiz",
    response_model=QuizQuestionAdminResponse,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_week_quiz_route(
    week_id: str,
    payload: WeekQuizCreateRequest,
    user: UserContext = Depends(get_current_user),
):
    return create_week_quiz(week_id, payload, user.role, user.user_id)


@router.patch(
    "/quizzes/{quiz_id}",
    response_model=QuizQuestionAdminResponse,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_week_quiz_route(
    quiz_id: str,
    payload: WeekQuizUpdateRequest,
    user: UserContext = Depends(get_current_user),
):
    return update_week_quiz(quiz_id, payload, user.role, user.user_id)


@router.delete(
    "/weeks/{week_id}/quiz",
    status_code=204,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def delete_week_quiz_route(week_id: str, user: UserContext = Depends(get_current_user)):
    delete_week_quiz(week_id, user.role)
    return Response(status_code=204)


@router.post(
    "/quizzes/{quiz_id}/questions",
    response_model=QuizQuestion,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_quiz_question_route(
    quiz_id: str,
    payload: QuizQuestionCreateRequest,
    user: UserContext = Depends(get_current_user),
):
    return create_quiz_question(quiz_id, payload, user.role)


@router.patch(
    "/quizzes/questions/{question_id}",
    response_model=QuizQuestion,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_quiz_question_route(
    question_id: str,
    payload: QuizQuestionUpdateRequest,
    user: UserContext = Depends(get_current_user),
):
    return update_quiz_question(question_id, payload, user.role)


@router.delete(
    "/quizzes/questions/{question_id}",
    status_code=204,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def delete_quiz_question_route(question_id: str, user: UserContext = Depends(get_current_user)):
    delete_quiz_question(question_id, user.role)
    return Response(status_code=204)


@router.get(
    "/weeks/{week_id}/quiz/learner",
    response_model=WeekQuizLearnerResponse,
    dependencies=[Depends(require_role("student", "admin", "course_manager"))],
)
def get_week_quiz_learner_route(week_id: str, user: UserContext = Depends(get_current_user)):
    return get_week_quiz_for_student(week_id, user.user_id, user.role)


@router.post(
    "/quizzes/{quiz_id}/attempts",
    response_model=QuizAttemptSummary,
    dependencies=[Depends(require_role("student", "admin", "course_manager"))],
)
def submit_week_quiz_attempt_route(
    quiz_id: str,
    payload: QuizAttemptSubmitRequest,
    user: UserContext = Depends(get_current_user),
):
    return submit_quiz_attempt(quiz_id, payload, user.user_id)


@router.get("/quizzes/{quiz_id}/attempts/me", response_model=QuizAttemptListResponse)
def list_my_quiz_attempts_route(quiz_id: str, user: UserContext = Depends(get_current_user)):
    """The caller's own attempts at this quiz, newest first."""
    return list_my_quiz_attempts(quiz_id, user.user_id)


@router.get(
    "/quizzes/{quiz_id}/attempts",
    response_model=QuizAttemptListResponse,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def list_quiz_attempts_route(quiz_id: str, user: UserContext = Depends(get_current_user)):
    return list_quiz_attempts(quiz_id, user.role)



# Support both /courses and /courses/ for GET
@router.get("", response_model=AdminCoursesListResponse, dependencies=[Depends(require_role(*COURSE_FINDERS))])
@router.get("/", response_model=AdminCoursesListResponse, dependencies=[Depends(require_role(*COURSE_FINDERS))])
def admin_list_courses(user: UserContext = Depends(get_current_user)):
    return list_courses_admin(user.role)

# Support both /courses and /courses/ for POST
@router.post("", response_model=CreateCourseResponse, dependencies=[Depends(require_role("admin"))])
@router.post("/", response_model=CreateCourseResponse, dependencies=[Depends(require_role("admin"))])
def create_course_route(payload: CreateCourseRequest, user: UserContext = Depends(get_current_user)):
    """Create a new course (code auto-generated server-side)."""
    return create_course(payload, user.role)

@router.get("/{course_id}", response_model=CourseDetailResponse, dependencies=[Depends(require_role(*COURSE_FINDERS))])
def admin_get_course(course_id: str, user: UserContext = Depends(get_current_user)):
    return get_course_admin(course_id, user.role)


# Reactions for recording comments --------------------------------------------
def _ensure_comment_course_access(sb, comment_id: str, user: UserContext) -> None:
    row = sb.table("recording_comments").select("id,recording_id").eq("id", comment_id).limit(1).execute().data
    if not row:
        raise HTTPException(status_code=404, detail="recording_comment_not_found")
    rec_rows = (
        sb.table("course_recordings")
        .select("id,course_id")
        .eq("id", row[0]["recording_id"])
        .limit(1)
        .execute()
        .data
    )
    if not rec_rows:
        raise HTTPException(status_code=404, detail="recording_not_found")
    ensure_course_content_access(sb, str(rec_rows[0]["course_id"]), user.user_id, user.role)


@router.put("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def put_recording_comment_reaction(comment_id: str, payload: ReactionRequest, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    _ensure_comment_course_access(sb, comment_id, user)
    summary = svc_set_reaction(user.user_id, "recording_comment", comment_id, payload.reaction)
    return ReactionSummaryResponse(**summary)


@router.delete("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def delete_recording_comment_reaction(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    _ensure_comment_course_access(sb, comment_id, user)
    summary = svc_remove_reaction(user.user_id, "recording_comment", comment_id)
    return ReactionSummaryResponse(**summary)


@router.get("/recordings/comments/{comment_id}/reactions", response_model=ReactionSummaryResponse, dependencies=[Depends(require_role("student", "course_manager", "admin"))])
def get_recording_comment_reaction_summary(comment_id: str, user: UserContext = Depends(get_current_user)):
    from core.supabase.client import get_supabase_client
    sb = get_supabase_client()
    _ensure_comment_course_access(sb, comment_id, user)
    summary = svc_get_summary(user.user_id, "recording_comment", comment_id)
    return ReactionSummaryResponse(**summary)


# Curriculum management -------------------------------------------------------

@router.post(
    "/{course_id}/offerings",
    response_model=CourseOfferingDetail,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_offering_route(course_id: str, payload: CourseOfferingCreateRequest):
    return create_offering(course_id, payload)


@router.patch(
    "/offerings/{offering_id}",
    response_model=CourseOfferingDetail,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_offering_route(offering_id: str, payload: CourseOfferingUpdateRequest):
    return update_offering(offering_id, payload)


@router.get(
    "/{course_id}/offerings",
    response_model=list[CourseOfferingDetail],
    dependencies=[Depends(require_role("student", "course_manager", "admin", "qr-moderator"))],
)
def list_offerings_route(course_id: str, user: UserContext = Depends(get_current_user)):
    return list_offerings_for_course(course_id)


@router.get(
    "/offerings/{offering_id}",
    response_model=CourseOfferingDetail,
    dependencies=[Depends(require_role("student", "course_manager", "admin", "qr-moderator"))],
)
def get_offering_route(offering_id: str, user: UserContext = Depends(get_current_user)):
    return get_offering_detail(offering_id)


@router.post(
    "/offerings/{offering_id}/weeks",
    response_model=CourseWeekDetail,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_week_route(offering_id: str, payload: CourseWeekCreateRequest):
    return create_week(offering_id, payload)


@router.post(
    "/weeks/{week_id}/publish",
    response_model=CourseWeekDetail,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def publish_week_route(week_id: str, payload: CourseWeekPublishRequest):
    return toggle_week_publish(week_id, payload)


@router.get(
    "/{course_id}/chapters",
    response_model=list[CourseChapterSummary],
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def list_chapters_route(course_id: str):
    return list_chapters(course_id)


@router.post(
    "/{course_id}/chapters",
    response_model=CourseChapterSummary,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_chapter_route(course_id: str, payload: ChapterCreateRequest):
    return create_chapter(course_id, payload)


@router.post(
    "/weeks/{week_id}/sessions",
    response_model=CourseChapterSessionSummary,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_session_route(week_id: str, payload: ChapterSessionCreateRequest):
    effective_payload = payload.model_copy(update={"week_id": week_id})
    return create_chapter_session(effective_payload)


@router.get(
    "/weeks/{week_id}/sessions",
    response_model=list[CourseChapterSessionSummary],
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def list_sessions_route(week_id: str):
    return list_sessions_for_week(week_id)


@router.post(
    "/sessions/{session_id}/blocks",
    response_model=SessionBlock,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def create_block_route(session_id: str, payload: SessionBlockCreateRequest):
    return create_session_block(session_id, payload)


@router.post(
    "/blocks/{block_id}/resources",
    response_model=SessionResource,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def attach_resource_route(block_id: str, payload: SessionResourceCreateRequest):
    return attach_resource_to_block(block_id, payload)


@router.patch(
    "/sessions/{session_id}",
    response_model=CourseChapterSessionSummary,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_session_route(session_id: str, payload: ChapterSessionUpdateRequest):
    return update_chapter_session(session_id, payload)


@router.delete(
    "/sessions/{session_id}",
    status_code=204,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def delete_session_route(session_id: str):
    delete_chapter_session(session_id)
    return Response(status_code=204)


@router.patch(
    "/blocks/{block_id}",
    response_model=SessionBlock,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_block_route(block_id: str, payload: SessionBlockUpdateRequest):
    return update_session_block(block_id, payload)


@router.delete(
    "/blocks/{block_id}",
    status_code=204,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def delete_block_route(block_id: str):
    delete_session_block(block_id)
    return Response(status_code=204)


@router.patch(
    "/resources/{resource_id}",
    response_model=SessionResource,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def update_resource_route(resource_id: str, payload: SessionResourceUpdateRequest):
    return update_session_resource(resource_id, payload)


@router.delete(
    "/resources/{resource_id}",
    status_code=204,
    dependencies=[Depends(require_role("admin", "course_manager"))],
)
def delete_resource_route(resource_id: str):
    delete_session_resource(resource_id)
    return Response(status_code=204)


@router.get(
    "/offerings/{offering_id}/curriculum",
    response_model=CourseCurriculumResponse,
    dependencies=[Depends(require_role("student", "course_manager", "admin"))],
)
def get_curriculum_route(offering_id: str, user: UserContext = Depends(get_current_user)):
    return get_offering_curriculum(offering_id, user_role=user.role, user_id=user.user_id)


@router.get(
    "/offerings/{offering_id}/sessions/current",
    response_model=CurrentSessionWindowResponse,
    dependencies=[Depends(require_role("student", "course_manager", "admin"))],
)
def get_current_session_route(offering_id: str, user: UserContext = Depends(get_current_user)):
    return get_current_session_window(offering_id, user_role=user.role, user_id=user.user_id)


@router.get(
    "/weeks/{week_id}/curriculum",
    response_model=CourseWeekWithSessionsResponse,
    dependencies=[Depends(require_role("student", "course_manager", "admin"))],
)
def get_week_curriculum_route(week_id: str, user: UserContext = Depends(get_current_user)):
    return get_week_with_sessions(week_id, user_role=user.role, user_id=user.user_id)
