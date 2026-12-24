"""
Family member and CRUD operations.
"""
from typing import List, Dict, Any, Optional
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.family import (
    Family,
    FamilyMember,
    FamiliesListResponse,
    FamilyMembersResponse,
    AssignNewStudentRequest,
    AssignNewStudentResponse,
    FamilyResponse,
    FamilyShuffleRun,
)
import uuid

def _like_literal(text: str) -> str:
    """Escape LIKE's pattern characters so the text matches as typed."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _quoted(value: str) -> str:
    """A value quoted for a PostgREST filter list: backslashes and double quotes escaped."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def list_families(apostle_id: Optional[str] = None, search: Optional[str] = None) -> FamiliesListResponse:
    sb = get_supabase_client()
    q = sb.table("families").select("id,code,name,created_at,active,apostle_id")
    if apostle_id:
        q = q.eq("apostle_id", apostle_id)
    if search and search.strip():
        # Case-insensitive search over code or name. The text is double-quoted (PostgREST's
        # quoting inside a filter list) so commas, dots and parentheses stay text;
        # LIKE's own pattern characters are escaped first.
        pattern = _quoted(f"%{_like_literal(search.strip())}%")
        q = q.or_(f"code.ilike.{pattern},name.ilike.{pattern}")  # type: ignore[attr-defined]
    resp = q.order("code").execute()
    rows = resp.data or []
    return FamiliesListResponse(items=[Family(**r) for r in rows])

def get_family(family_id: str) -> FamilyResponse:
    sb = get_supabase_client()
    resp = sb.table("families").select("id,code,name,created_at,active,apostle_id").eq("id", family_id).single().execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="family not found")
    return FamilyResponse(family=Family(**resp.data))

def get_family_members(family_id: str) -> FamilyMembersResponse:
    sb = get_supabase_client()
    resp = sb.table("family_members").select("id,family_id,student_id,role,joined_at,left_at,assignment_source").eq("family_id", family_id).execute()
    rows = resp.data or []
    # Enrich with student names
    ids = list({r["student_id"] for r in rows})
    name_map: Dict[str, str] = {}
    if ids:
        sresp = sb.table("students").select("id,first_name,last_name").in_("id", ids).execute()  # type: ignore
        for s in (sresp.data or []):
            first = (s.get("first_name") or "").strip()
            last = (s.get("last_name") or "").strip()
            full = (first + " " + last).strip()
            if full:
                name_map[s["id"]] = full
    for r in rows:
        r["student_full_name"] = name_map.get(r["student_id"])  # optional
    return FamilyMembersResponse(items=[FamilyMember(**r) for r in rows])

def assign_new_student(req: AssignNewStudentRequest) -> AssignNewStudentResponse:
    """Put a student who has no family into the smallest active family.

    Sizes count current members only (``left_at`` empty); retired families are skipped.
    Ties go to the family with fewest members from the student's department.
    """
    sb = get_supabase_client()
    stu_rows = sb.table("students").select("id,department,account_verified").eq("id", req.student_id).limit(1).execute().data or []
    if not stu_rows:
        raise HTTPException(status_code=404, detail="student not found")
    if stu_rows[0].get("account_verified") == "graduated":
        raise HTTPException(status_code=409, detail="student_graduated")
    current = sb.table("family_members").select("id").eq("student_id", req.student_id).is_("left_at", None).limit(1).execute().data
    if current:
        raise HTTPException(status_code=409, detail="already_in_family")
    fam_resp = sb.table("families").select("id,code").eq("active", True).execute()
    families = fam_resp.data or []
    if not families:
        raise HTTPException(status_code=400, detail="no families exist")
    dept = (stu_rows[0].get("department") or "unknown").lower()
    active_ids = [f["id"] for f in families]
    mem_resp = sb.table("family_members").select("family_id,student_id").in_("family_id", active_ids).is_("left_at", None).execute()
    members = mem_resp.data or []
    size_map: Dict[str, int] = {f["id"]: 0 for f in families}
    fam_member_ids: Dict[str, List[str]] = {f["id"]: [] for f in families}
    for row in members:
        fid = row["family_id"]
        size_map[fid] = size_map.get(fid, 0) + 1
        fam_member_ids.setdefault(fid, []).append(row["student_id"])
    all_member_ids = {sid for lst in fam_member_ids.values() for sid in lst}
    dept_map: Dict[str, str] = {}
    if all_member_ids:
        dep_resp = sb.table("students").select("id,department").in_("id", list(all_member_ids)).execute()  # type: ignore
        for r in (dep_resp.data or []):
            dept_map[r["id"]] = (r.get("department") or "unknown").lower()
    best = None
    for f in families:
        fid = f["id"]
        size = size_map.get(fid, 0)
        same_dept_count = sum(1 for sid in fam_member_ids.get(fid, []) if dept_map.get(sid, "unknown") == dept)
        score = (size, same_dept_count)
        if best is None or score < best[0]:
            best = (score, fid)
    chosen_id = best[1]
    sb.table("family_members").insert({
        "family_id": chosen_id,
        "student_id": req.student_id,
        "role": "member",
        "assignment_source": "post_shuffle"
    }).execute()
    fam = next(f for f in families if f["id"] == chosen_id)
    return AssignNewStudentResponse(family_id=fam["id"], family_code=fam["code"])
