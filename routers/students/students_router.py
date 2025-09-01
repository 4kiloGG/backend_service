from fastapi import APIRouter, Depends, Query
from typing import Optional
from security.authz import require_role
from schemas.family import StudentsListResponse

router = APIRouter(prefix="/students", tags=["Students"])

@router.get("/", response_model=StudentsListResponse, dependencies=[Depends(require_role("admin"))])
def students_list_route(
    search: Optional[str] = Query(None, description="Case-insensitive search over name/email"),
    department: Optional[str] = None,
    academic_year: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    cursor: Optional[str] = None,
):
    # TODO: Implement real query joining profiles/students table.
    # Placeholder empty response to unblock mobile integration (D2).
    return StudentsListResponse(items=[], next_cursor=None)
# Students API router
