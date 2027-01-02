from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response

from schemas.course_runs import (
    CourseRegistrationRequestListResponse,
    CourseRun,
    CourseRunCreateRequest,
    CourseRunDispatchRequest,
    CourseRunDispatchResponse,
    CourseRunListResponse,
    CourseRunStatusUpdate,
    OpenRunListResponse,
    RegistrationQRResponse,
    RegistrationRequest,
    RegistrationResponse,
    RespondRegistrationRequestPayload,
    RespondRegistrationRequestResponse,
)
from security.authz import UserContext, get_current_user, require_role, require_min_role
from services import course_registration_requests as reg_requests_service
from services import course_runs as service

router = APIRouter(tags=["Course runs"])

STAFF = ("admin", "course_manager")


@router.post(
    "/courses/{course_id}/runs",
    response_model=CourseRun,
    status_code=201,
    dependencies=[Depends(require_role(*STAFF))],
)
def create_run(course_id: str, payload: CourseRunCreateRequest):
    """Start a new run of a course: the E.C. year it is taught (default: the current one) and, optionally, the batch it is for."""
    return service.create_run(course_id, payload)


@router.get(
    "/courses/{course_id}/runs",
    response_model=CourseRunListResponse,
    dependencies=[Depends(require_role(*STAFF))],
)
def list_runs(course_id: str):
    """All runs of a course, newest Ethiopian year first."""
    return service.list_runs(course_id)


@router.get(
    "/course-runs/open",
    response_model=OpenRunListResponse,
    dependencies=[Depends(require_min_role("student"))],
)
def list_open_runs(user: UserContext = Depends(get_current_user)):
    """Runs open for registration, with whether the current student can register and already has."""
    return service.list_open_runs(user.user_id)


@router.patch(
    "/course-runs/{run_id}",
    response_model=CourseRun,
    dependencies=[Depends(require_role(*STAFF))],
)
def update_run(run_id: str, payload: CourseRunStatusUpdate):
    """Open or close registration, extend dates, or complete the run (final)."""
    return service.update_run(run_id, payload)


@router.get(
    "/course-runs/{run_id}/registration-qr",
    response_model=RegistrationQRResponse,
    dependencies=[Depends(require_role(*STAFF))],
)
def registration_qr(run_id: str):
    """The run's registration QR. It doesn't expire; it only works while the run is open."""
    return service.registration_qr(run_id)


@router.post(
    "/course-runs/registrations",
    response_model=RegistrationResponse,
    status_code=201,
    dependencies=[Depends(require_min_role("student"))],
)
def register(payload: RegistrationRequest, response: Response, user: UserContext = Depends(get_current_user)):
    """Register the current student by run id or scanned registration QR. 200 if already registered."""
    registration, created = service.register(user.user_id, payload)
    if not created:
        response.status_code = 200
    return registration


# Q29: Per-run dispatch & student registration requests

@router.post(
    "/course-runs/{run_id}/dispatch",
    response_model=CourseRunDispatchResponse,
    dependencies=[Depends(require_role(*STAFF))],
)
def dispatch_run_registration(
    run_id: str,
    payload: CourseRunDispatchRequest,
    background_tasks: BackgroundTasks,
    user: UserContext = Depends(require_role(*STAFF)),
):
    return reg_requests_service.dispatch_run_registration(
        run_id, user.user_id, payload, run_later=background_tasks.add_task
    )


@router.get(
    "/course-runs/{run_id}/registration-requests",
    response_model=CourseRegistrationRequestListResponse,
    dependencies=[Depends(require_role(*STAFF))],
)
def list_run_registration_requests(
    run_id: str,
    status: Optional[str] = Query(None),
):
    return reg_requests_service.list_run_registration_requests(run_id, status=status)


@router.get(
    "/course-runs/registration-requests/me",
    response_model=CourseRegistrationRequestListResponse,
)
def list_my_registration_requests(
    status: Optional[str] = Query(None),
    user: UserContext = Depends(get_current_user),
):
    return reg_requests_service.list_my_registration_requests(user.user_id, status=status)


@router.post(
    "/course-runs/registration-requests/{request_id}/respond",
    response_model=RespondRegistrationRequestResponse,
)
def respond_registration_request(
    request_id: str,
    payload: RespondRegistrationRequestPayload,
    user: UserContext = Depends(get_current_user),
):
    return reg_requests_service.respond_to_registration_request(user.user_id, request_id, payload.decision)
