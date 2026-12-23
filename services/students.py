from typing import Optional, List, Dict, Any
from core import clock
from core.supabase.client import get_supabase_client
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
    limit: int = 50,
    unassigned_only: bool = False,
    cursor: Optional[str] = None,
) -> StudentsListResponse:
    sb = get_supabase_client()
    query = sb.table("students").select("id,member_id,first_name,last_name,department,academic_year,batch_year,joined_on,account_verified,graduated_ec_year").order("id")
    if cursor:
        query = query.gt("id", ensure_uuid(cursor, "cursor"))  # type: ignore
    if department:
        query = query.eq("department", department)
    if academic_year:
        query = query.eq("academic_year", academic_year)
    if batch_year is not None:
        query = query.eq("batch_year", batch_year)
    if account_status:
        query = query.eq("account_verified", account_status)
    query = query.limit(limit + 1)
    resp = query.execute()
    raw_rows: List[Dict[str, Any]] = resp.data or []
    assigned_ids: set[str] = set()
    if unassigned_only and raw_rows:
        # Only current memberships: a student who left their family (left_at set) is unassigned again.
        mem_resp = sb.table("family_members").select("student_id").is_("left_at", None).execute()
        assigned_ids = {m["student_id"] for m in (mem_resp.data or [])}
    current_ec = ethiopian_year(clock.now().date())
    rows: List[Dict[str, Any]] = []
    search_lc = (search or "").lower()
    for r in raw_rows:
        first = r.get("first_name") or ""
        last = r.get("last_name") or ""
        full_name = (first + " " + last).strip()
        if search_lc:
            haystack = " ".join([first, last, full_name, str(r.get("member_id") or "")]).lower()
            if search_lc not in haystack:
                continue
        if unassigned_only and r.get("id") in assigned_ids:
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
        })
    next_cursor_val: Optional[str] = None
    if len(rows) > limit:
        next_cursor_val = rows[-1]["id"]
        rows = rows[:limit]
    summaries = [StudentSummary(**r) for r in rows]
    return StudentsListResponse(items=summaries, next_cursor=next_cursor_val)
