from fastapi import APIRouter, Depends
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
from security.authz import require_role, get_current_user, UserContext


router = APIRouter(prefix="/families", tags=["Families"])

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

@router.get("/", response_model=FamiliesListResponse)
def families_list_route():
    return list_families()

"""Ordering note: define static subpaths (shuffle_runs, leader_candidates, etc.) *before* the dynamic '/{family_id}' route.
Some FastAPI versions have exhibited matching the path parameter first when registration order is unlucky,
leading to '/families/leader_candidates' being interpreted as a family_id. Keeping static routes earlier avoids that.
"""

@router.post("/leader_candidates", response_model=LeaderCandidatesResponse, dependencies=[Depends(require_role("admin"))])
def upsert_leader_candidates_route(payload: LeaderCandidatesUpsertRequest, user: UserContext = Depends(get_current_user)):
    return upsert_leader_candidates(payload, submitted_by=user.user_id)

@router.get("/leader_candidates", response_model=LeaderCandidatesResponse, dependencies=[Depends(require_role("admin"))])
def get_leader_candidates_route():
    return get_leader_candidates()

@router.get("/{family_id}/members", response_model=FamilyMembersResponse)
def family_members_route(family_id: str):
    return get_family_members(family_id)

@router.get("/{family_id}", response_model=FamilyResponse)
def get_family_route(family_id: str):
    return get_family(family_id)

@router.get("/shuffle_runs/latest", response_model=FamilyShuffleRun, dependencies=[Depends(require_role("admin"))])
def latest_shuffle_run_route():
    return get_latest_shuffle_run()

@router.get("/shuffle_runs/{run_id}", dependencies=[Depends(require_role("admin"))])
def shuffle_run_detail_route(run_id: str):
    return get_shuffle_run_detail(run_id)

@router.post("/shuffle_runs/{run_id}/deactivate", dependencies=[Depends(require_role("admin"))])
def deactivate_run_route(run_id: str):
    return deactivate_run_families(run_id)

@router.post("/assign_new_student", response_model=AssignNewStudentResponse, dependencies=[Depends(require_role("admin"))])
def assign_new_student_route(payload: AssignNewStudentRequest):
    return assign_new_student(payload)

@router.get("/me", dependencies=[Depends(require_role("student"))])
def my_family_route(user: UserContext = Depends(get_current_user)):
    from services.families import get_family_for_user
    return get_family_for_user(user.user_id)

