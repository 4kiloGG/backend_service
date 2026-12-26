from fastapi import APIRouter, Depends, Query
from schemas.family import (
    ShufflePreviewRequest,
    ShufflePreviewResponse,
    ShuffleCommitRequest,
    AllocationPreviewRequest,
    AllocationPreviewResponse,
    AllocationCommitRequest,
    FamiliesListResponse,
    FamilyMembersResponse,
    AssignNewStudentRequest,
    AssignNewStudentResponse,
    FamilyResponse,
    FamilyShuffleRun,
    LeaderCandidatesUpsertRequest,
    LeaderCandidatesResponse,
    ApostlesListResponse,
    CreateLeaveRequestRequest,
    CreateLeaveRequestResponse,
    LeaveRequestsListResponse,
    AdminDecideLeaveRequestRequest,
    AdminDecideLeaveRequestResponse,
    LeaderApproveLeaveRequestRequest,
    LeaderApproveLeaveRequestResponse,
)
from services.families import (
    preview_shuffle,
    commit_shuffle,
    preview_allocation,
    commit_allocation,
    list_families,
    get_family_members,
    assign_new_student,
    get_family,
    get_latest_shuffle_run,
    get_shuffle_run_detail,
    deactivate_run_families,
    upsert_leader_candidates,
    get_leader_candidates,
    auto_shuffle_preview,
    auto_shuffle_commit,
)
from services.families.change_requests import (
    cancel_family_change_request,
    create_family_change_request,
    decide_family_change_request,
    list_admin_family_change_requests,
    list_my_family_change_requests,
)
from schemas.family_change_requests import (
    CreateFamilyChangeRequestPayload,
    DecideFamilyChangeRequestPayload,
    FamilyChangeRequestItem,
    FamilyChangeRequestListResponse,
)
from services.families.leave import (
    create_leave_request,
    list_leave_requests,
    admin_decide_leave_request,
    cancel_leave_request,
    leader_decide_leave_request,
)
from security.authz import require_role, get_current_user, UserContext
from core.supabase.client import get_supabase_client


router = APIRouter(prefix="/families", tags=["Families"])

# --- Static subpaths FIRST (avoid capture by '/{family_id}') ---

@router.get("/", response_model=FamiliesListResponse, dependencies=[Depends(get_current_user)])
def families_list_route(
    apostle_id: str | None = Query(None, description="Filter by apostle id"),
    search: str | None = Query(None, description="Case-insensitive search over code/name"),
):
    return list_families(apostle_id=apostle_id, search=search)

@router.get("/me", dependencies=[Depends(require_role("student", "admin"))])
def my_family_route(user: UserContext = Depends(get_current_user)):
    from services.families import get_family_for_user
    return get_family_for_user(user.user_id)

@router.post("/leader_candidates", response_model=LeaderCandidatesResponse, dependencies=[Depends(require_role("admin"))])
def upsert_leader_candidates_route(payload: LeaderCandidatesUpsertRequest, user: UserContext = Depends(get_current_user)):
    return upsert_leader_candidates(payload, submitted_by=user.user_id)

@router.get("/leader_candidates", response_model=LeaderCandidatesResponse, dependencies=[Depends(require_role("admin"))])
def get_leader_candidates_route():
    return get_leader_candidates()

@router.get("/shuffle_runs/latest", response_model=FamilyShuffleRun, dependencies=[Depends(require_role("admin"))])
def latest_shuffle_run_route():
    return get_latest_shuffle_run()

@router.get("/shuffle_runs/{run_id}", dependencies=[Depends(require_role("admin"))])
def shuffle_run_detail_route(run_id: str):
    return get_shuffle_run_detail(run_id)

@router.post("/shuffle_runs/{run_id}/deactivate", dependencies=[Depends(require_role("admin"))])
def deactivate_run_route(run_id: str):
    return deactivate_run_families(run_id)

@router.get("/apostles", response_model=ApostlesListResponse, dependencies=[Depends(require_role("admin"))])
def list_apostles_route():
    sb = get_supabase_client()
    resp = sb.table("apostles").select("id,label,student_id,created_at,shuffle_run_id").order("created_at", desc=True).execute()
    return {"items": resp.data or []}

# --- Leave request endpoints ---
@router.post("/leave_requests", response_model=CreateLeaveRequestResponse, dependencies=[Depends(require_role("student","admin"))])
def create_leave_request_route(payload: CreateLeaveRequestRequest, user: UserContext = Depends(get_current_user)):
    return create_leave_request(user.user_id, payload.description)

@router.get("/leave_requests", response_model=LeaveRequestsListResponse, dependencies=[Depends(require_role("student","admin"))])
def list_leave_requests_route(user: UserContext = Depends(get_current_user)):
    # Admin sees all, student sees own
    is_admin = user.role == "admin"
    return list_leave_requests(admin=is_admin, user_id=user.user_id)

@router.post("/leave_requests/{request_id}/admin_decide", response_model=AdminDecideLeaveRequestResponse, dependencies=[Depends(require_role("admin"))])
def admin_decide_leave_request_route(request_id: str, payload: AdminDecideLeaveRequestRequest):
    return admin_decide_leave_request(request_id, payload)

@router.post("/leave_requests/{request_id}/cancel", response_model=LeaveRequestsListResponse, dependencies=[Depends(require_role("student","admin"))])
def cancel_leave_request_route(request_id: str, user: UserContext = Depends(get_current_user)):
    return cancel_leave_request(user.user_id, request_id)

@router.post("/leave_requests/{request_id}/leader_decide", response_model=LeaderApproveLeaveRequestResponse, dependencies=[Depends(require_role("student","admin"))])
def leader_decide_leave_request_route(request_id: str, payload: LeaderApproveLeaveRequestRequest, user: UserContext = Depends(get_current_user)):
    # Use leader path to set father_approved/mother_approved based on leader role
    return leader_decide_leave_request(user.user_id, request_id, payload)

# --- Family change request endpoints (Q33) ---
@router.post("/change-requests", response_model=FamilyChangeRequestItem)
def create_family_change_request_route(
    payload: CreateFamilyChangeRequestPayload,
    user: UserContext = Depends(get_current_user),
):
    return create_family_change_request(user.user_id, payload)

@router.get("/change-requests/me", response_model=FamilyChangeRequestListResponse)
def list_my_family_change_requests_route(user: UserContext = Depends(get_current_user)):
    return list_my_family_change_requests(user.user_id)

@router.post("/change-requests/{request_id}/cancel", response_model=FamilyChangeRequestItem)
def cancel_family_change_request_route(
    request_id: str,
    user: UserContext = Depends(get_current_user),
):
    return cancel_family_change_request(user.user_id, request_id)

@router.get("/change-requests", response_model=FamilyChangeRequestListResponse, dependencies=[Depends(require_role("admin"))])
def list_admin_family_change_requests_route(status: str | None = Query(None)):
    return list_admin_family_change_requests(status=status)

@router.post("/change-requests/{request_id}/decide", response_model=FamilyChangeRequestItem, dependencies=[Depends(require_role("admin"))])
def decide_family_change_request_route(
    request_id: str,
    payload: DecideFamilyChangeRequestPayload,
    user: UserContext = Depends(require_role("admin")),
):
    return decide_family_change_request(user.user_id, request_id, payload)

# --- Auto-shuffle endpoints ---
@router.post("/auto-shuffle/preview", response_model=ShufflePreviewResponse, dependencies=[Depends(require_role("admin"))])
def auto_shuffle_preview_route(payload: dict = {}):
    # Accepts optional {"seed": str}
    seed = payload.get("seed") if payload else None
    return auto_shuffle_preview(seed)

@router.post("/auto-shuffle/commit", dependencies=[Depends(require_role("admin"))])
def auto_shuffle_commit_route(payload: dict, user: UserContext = Depends(get_current_user)):
    # expects: {"accepted_preview_hash": str, "notes": str (optional)}
    return auto_shuffle_commit(
        accepted_preview_hash=payload["accepted_preview_hash"],
        executed_by_user_id=user.user_id,
        notes=payload.get("notes"),
        seed=payload.get("seed")
    )

@router.post("/shuffle/preview", response_model=ShufflePreviewResponse, dependencies=[Depends(require_role("admin"))])
def shuffle_preview_route(payload: ShufflePreviewRequest):
    return preview_shuffle(payload)

@router.post("/shuffle/commit", dependencies=[Depends(require_role("admin"))])
def shuffle_commit_route(payload: ShuffleCommitRequest, user: UserContext = Depends(get_current_user)):
    return commit_shuffle(payload, executed_by_user_id=user.user_id)

# Allocation Phase 3 endpoints
@router.post("/allocation/preview", response_model=AllocationPreviewResponse, dependencies=[Depends(require_role("admin"))])
def allocation_preview_route(payload: AllocationPreviewRequest):
    return preview_allocation(payload)

@router.post("/allocation/commit", dependencies=[Depends(require_role("admin"))])
def allocation_commit_route(payload: AllocationCommitRequest, user: UserContext = Depends(get_current_user)):
    return commit_allocation(payload, executed_by_user_id=user.user_id)

@router.post("/assign_new_student", response_model=AssignNewStudentResponse, dependencies=[Depends(require_role("admin"))])
def assign_new_student_route(payload: AssignNewStudentRequest):
    return assign_new_student(payload)

"""Ordering note: keep all static paths defined above. Dynamic family routes below."""

@router.get("/{family_id}/members", response_model=FamilyMembersResponse, dependencies=[Depends(get_current_user)])
def family_members_route(family_id: str):
    return get_family_members(family_id)

@router.get("/{family_id}", response_model=FamilyResponse, dependencies=[Depends(get_current_user)])
def get_family_route(family_id: str):
    return get_family(family_id)

