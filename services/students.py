from typing import Optional, List, Dict, Any
from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import PAGE_SIZE, read_all
from schemas.family import StudentsListResponse, StudentSummary
from utils.ethiopian_calendar import ethiopian_year, student_year_of_study
from utils.uuid_utils import ensure_uuid

MAX_STUDENTS_PAGE_SIZE = 1000

def list_students_service(
    search: Optional[str] = None,
    department: Optional[str] = None,
    academic_year: Optional[str] = None,
    batch_year: Optional[int] = None,
    account_status: Optional[str] = None,
    role: Optional[str] = None,
    limit: int = 50,
    unassigned_only: bool = False,
    cursor: Optional[str] = None,
) -> StudentsListResponse:
    sb = get_supabase_client()
    current_ec = ethiopian_year(clock.now().date())
    search_lc = (search or "").lower()
    assigned_ids: set[str] = set()
    if unassigned_only:
        # Only current memberships: a student who left their family (left_at set) is unassigned again.
        assigned_ids = {m["student_id"] for m in read_all(
            lambda: sb.table("family_members").select("student_id").is_("left_at", None)
        )}

    def page_after(last_id: Optional[str], size: int) -> List[Dict[str, Any]]:
        query = sb.table("students").select(
            "id,member_id,first_name,last_name,department,academic_year,batch_year,joined_on,account_verified,graduated_ec_year,role"
        ).order("id")
        if last_id:
            query = query.gt("id", last_id)
        if department:
            query = query.eq("department", department)
        if academic_year:
            query = query.eq("academic_year", academic_year)
        if batch_year is not None:
            query = query.eq("batch_year", batch_year)
        if account_status:
            query = query.eq("account_verified", account_status)
        if role:
            query = query.eq("role", role)
        return query.limit(size).execute().data or []

    # Search and "unassigned only" are applied here, after reading, so keep reading
    # until the page is full (plus one row, to know whether more follow) or none are left.
    page_size = PAGE_SIZE if search_lc or unassigned_only else min(limit + 1, PAGE_SIZE)
    last_id = ensure_uuid(cursor, "cursor") if cursor else None
    rows: List[Dict[str, Any]] = []
    while len(rows) <= limit:
        page = page_after(last_id, page_size)
        for r in page:
            first = r.get("first_name") or ""
            last = r.get("last_name") or ""
            full_name = (first + " " + last).strip()
            if search_lc and search_lc not in " ".join([first, last, full_name, str(r.get("member_id") or "")]).lower():
                continue
            if r.get("id") in assigned_ids:
                continue
            rows.append({
                "id": r.get("id"),
                "member_id": r.get("member_id"),
                "full_name": full_name or None,
                "department": r.get("department"),
                "academic_year": r.get("academic_year"),
                "batch_year": r.get("batch_year"),
                "joined_on": r.get("joined_on"),
                "year_of_study": student_year_of_study(r, current_ec),
                "account_status": r.get("account_verified"),
                "graduated_ec_year": r.get("graduated_ec_year"),
                "role": r.get("role"),
            })
        if len(page) < page_size:
            break
        last_id = page[-1]["id"]

    next_cursor_val: Optional[str] = None
    if len(rows) > limit:
        rows = rows[:limit]
        next_cursor_val = rows[-1]["id"]  # the next page starts after the last student shown
    summaries = [StudentSummary(**r) for r in rows]
    return StudentsListResponse(items=summaries, next_cursor=next_cursor_val)
