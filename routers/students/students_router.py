from fastapi import APIRouter, Depends, Query
from typing import Optional
from schemas.admin_account import Role
from security.authz import require_role
from schemas.family import StudentsListResponse, StudentSummary
from services.students import list_students_service

router = APIRouter(prefix="/students", tags=["Students"])



@router.get("/", response_model=StudentsListResponse, dependencies=[Depends(require_role("admin"))])
def students_list_route(
    search: Optional[str] = Query(None, description="Case-insensitive search over first/last/full name"),
    department: Optional[str] = None,
    academic_year: Optional[str] = None,
    batch_year: Optional[int] = Query(None, ge=1990, le=2200),
    account_status: Optional[str] = Query(None, description="Filter by account status (e.g. active, graduated)"),
    role: Optional[Role] = Query(None, description="Filter by role"),
    limit: int = Query(50, ge=1, le=1000, description="Max page size 1000"),
    unassigned_only: bool = Query(False, description="Exclude students already assigned to a family"),
    cursor: Optional[str] = None,
):
    return list_students_service(
        search=search,
        department=department,
        academic_year=academic_year,
        batch_year=batch_year,
        account_status=account_status,
        role=role,
        limit=limit,
        unassigned_only=unassigned_only,
        cursor=cursor,
    )
