"""
Core family helpers and validation utilities.
"""
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.family import FamilyShuffleRun
from typing import Dict, Any, List
import uuid

def _validate_students_exist(ids):
    if not ids:
        return
    sb = get_supabase_client()
    resp = sb.table("students").select("id").in_("id", ids).execute()  # type: ignore
    found = {r["id"] for r in (resp.data or [])}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"unknown student ids: {missing}")


# --- Shuffle run and family utilities ---

def get_latest_shuffle_run() -> FamilyShuffleRun:
    sb = get_supabase_client()
    resp = sb.table("family_shuffle_runs").select(
        "id,executed_by,executed_at,seed,total_families,total_students_assigned,config,notes"
    ).order("executed_at", desc=True).limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="no shuffle runs")
    return FamilyShuffleRun(**rows[0])

def get_shuffle_run_detail(run_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    run_resp = sb.table("family_shuffle_runs").select(
        "id,executed_by,executed_at,seed,total_families,total_students_assigned,config,notes"
    ).eq("id", run_id).single().execute()
    if not run_resp.data:
        raise HTTPException(status_code=404, detail="shuffle run not found")
    fam_resp = sb.table("families").select("id,code,name,apostle_id,active").eq("shuffle_run_id", run_id).execute()
    fam_rows = fam_resp.data or []
    fam_ids = [f["id"] for f in fam_rows]
    mem_resp = sb.table("family_members").select("family_id,student_id,role").in_("family_id", fam_ids).execute() if fam_ids else type('obj',(object,),{'data': []})()
    members = mem_resp.data or []
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for m in members:
        grouped.setdefault(m["family_id"], []).append(m)
    for f in fam_rows:
        f["members"] = grouped.get(f["id"], [])
    return {"run": run_resp.data, "families": fam_rows}

def deactivate_run_families(run_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    found = sb.table("family_shuffle_runs").select("id").eq("id", run_id).limit(1).execute().data
    if not found:
        raise HTTPException(status_code=404, detail="shuffle_run_not_found")
    try:
        sb.table("families").update({"active": False}).eq("shuffle_run_id", run_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="failed to deactivate families")
    return {"run_id": run_id, "status": "deactivated"}

def get_family_for_user(user_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    stu_resp = sb.table("students").select("id").eq("user_id", user_id).single().execute()
    if not stu_resp.data:
        raise HTTPException(status_code=404, detail="student profile not found")
    student_id = stu_resp.data["id"]
    mem_resp = (
        sb.table("family_members")
        .select("family_id,role")
        .eq("student_id", student_id)
        .is_("left_at", None)
        .limit(1)
        .execute()
    )
    if not mem_resp.data:
        return {"family": None}
    family_id = mem_resp.data[0]["family_id"]
    fam_resp = sb.table("families").select("id,code,name,created_at,active,apostle_id").eq("id", family_id).single().execute()
    if not fam_resp.data:
        return {"family": None}
    members_resp = (
        sb.table("family_members")
        .select("id,family_id,student_id,role,joined_at,left_at,assignment_source")
        .eq("family_id", family_id)
        .is_("left_at", None)
        .execute()
    )
    members = members_resp.data or []
    # Enrich with student names
    ids = list({m["student_id"] for m in members})
    name_map: Dict[str, str] = {}
    if ids:
        sresp = sb.table("students").select("id,first_name,last_name").in_("id", ids).execute()  # type: ignore
        for s in (sresp.data or []):
            first = (s.get("first_name") or "").strip()
            last = (s.get("last_name") or "").strip()
            full = (first + " " + last).strip()
            if full:
                name_map[s["id"]] = full
    for m in members:
        m["student_full_name"] = name_map.get(m["student_id"])  # optional
    return {"family": fam_resp.data, "members": members}
