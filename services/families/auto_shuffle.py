"""
Auto-shuffle logic for annual assignment of new families and freshmen.
"""
from typing import List, Dict, Any
from datetime import datetime
import random, hashlib
from fastapi import HTTPException, Request
from core import clock
from core.supabase.client import get_supabase_client
from schemas.family import (
    ShufflePreviewResponse, ShuffleFamilyPreview
)
from utils.ethiopian_calendar import ethiopian_year, student_batch_year, student_year_of_study
import uuid


_INACTIVE_STATUSES = {"graduated", "pending", "rejected", "disabled"}


def _is_eligible_student_status(row: Dict[str, Any]) -> bool:
    return row.get("account_verified") not in _INACTIVE_STATUSES


def auto_shuffle_preview(seed: str = None) -> ShufflePreviewResponse:
    sb = get_supabase_client()
    current_ec = ethiopian_year(clock.now().date())
    # 1. Fetch all unassigned eligible Year-1 students (by batch_year or legacy academic_year)
    students_resp = sb.table("students").select("id,department,academic_year,batch_year,gender,account_verified").execute()
    all_students = students_resp.data or []
    student_by_id = {str(s["id"]): s for s in all_students if s.get("id")}
    all_freshmen = [
        s for s in all_students
        if _is_eligible_student_status(s) and student_year_of_study(s, current_ec) == 1
    ]
    assigned_resp = (
        sb.table("family_members")
        .select("student_id")
        .in_("student_id", [f["id"] for f in all_freshmen])
        .is_("left_at", None)
        .execute()
        if all_freshmen
        else type('obj', (object,), {'data': []})()
    )
    assigned_ids = {r["student_id"] for r in (assigned_resp.data or [])}
    unassigned_freshmen = [f for f in all_freshmen if f["id"] not in assigned_ids]
    # Split by gender
    male_freshmen = [f for f in unassigned_freshmen if (f.get("gender") or '').lower() == 'male']
    female_freshmen = [f for f in unassigned_freshmen if (f.get("gender") or '').lower() == 'female']
    # 2. Fetch all unassigned mothers and fathers from leader_candidate_submissions
    mother_cand_resp = sb.table("leader_candidate_submissions").select("student_id").eq("type", "mother").execute()
    father_cand_resp = sb.table("leader_candidate_submissions").select("student_id").eq("type", "father").execute()
    all_mother_ids = [
        r["student_id"] for r in (mother_cand_resp.data or [])
        if _is_eligible_student_status(student_by_id.get(str(r["student_id"]), {}))
    ]
    all_father_ids = [
        r["student_id"] for r in (father_cand_resp.data or [])
        if _is_eligible_student_status(student_by_id.get(str(r["student_id"]), {}))
    ]
    # Exclude those currently assigned as family leaders
    leader_resp = (
        sb.table("family_members")
        .select("student_id,role")
        .in_("role", ["mother", "father"])
        .is_("left_at", None)
        .execute()
    )
    leader_ids = {r["student_id"] for r in (leader_resp.data or [])}
    unassigned_mothers = [sid for sid in all_mother_ids if sid not in leader_ids]
    unassigned_fathers = [sid for sid in all_father_ids if sid not in leader_ids]
    # 3. Pair mothers and fathers to form new families
    n = min(len(unassigned_mothers), len(unassigned_fathers))
    if n == 0:
        raise HTTPException(status_code=400, detail="No available mother/father pairs to form families.")
    shells = []
    for i in range(n):
        shells.append({
            "temp_code": f"F{str(i+1).zfill(2)}",
            "mother_id": unassigned_mothers[i],
            "father_id": unassigned_fathers[i],
            "members": []
        })
    # 4. Assign freshmen to new families (gender-balanced round-robin)
    seed = seed or datetime.utcnow().strftime("%Y%m%d%H%M%S")
    rng = random.Random(seed)
    rng.shuffle(male_freshmen)
    rng.shuffle(female_freshmen)
    # Alternate assignment: try to keep gender balance per family
    idx = 0
    for group in (male_freshmen, female_freshmen):
        for stu in group:
            batch = student_batch_year(stu, current_ec)
            label = f"Batch {batch}" if batch is not None else (stu.get("academic_year") or "unknown")
            shells[idx % n]["members"].append({
                "id": stu["id"],
                "department": stu.get("department"),
                "academic_year": label,
                "gender": stu.get("gender")
            })
            idx += 1
    # 5. Build preview response
    previews: List[ShuffleFamilyPreview] = []
    for shell in shells:
        dept_mix: Dict[str, int] = {}
        year_mix: Dict[str, int] = {}
        gender_mix: Dict[str, int] = {}
        for m in shell["members"]:
            dept_mix[m.get("department") or "unknown"] = dept_mix.get(m.get("department") or "unknown", 0) + 1
            year_mix[m.get("academic_year") or "unknown"] = year_mix.get(m.get("academic_year") or "unknown", 0) + 1
            gender_mix[m.get("gender") or "unknown"] = gender_mix.get(m.get("gender") or "unknown", 0) + 1
        projected_size = len(shell["members"]) + 2  # mother + father
        previews.append(ShuffleFamilyPreview(
            temp_code=shell["temp_code"],
            father_id=shell["father_id"],
            mother_id=shell["mother_id"],
            member_ids=[m["id"] for m in shell["members"]],
            projected_size=projected_size,
            dept_mix=dept_mix,
            academic_year_mix=year_mix,
            gender_mix=gender_mix,
        ))
    # Hash for preview (sort lists for determinism)
    m = hashlib.sha256()
    sorted_mothers = sorted(unassigned_mothers)
    sorted_fathers = sorted(unassigned_fathers)
    all_freshmen_ids = [f["id"] for f in male_freshmen + female_freshmen]
    sorted_freshmen = sorted(all_freshmen_ids)
    m.update(",".join(sorted_mothers).encode())
    m.update(",".join(sorted_fathers).encode())
    m.update(",".join(sorted_freshmen).encode())
    m.update(seed.encode())
    preview_hash = m.hexdigest()
    return ShufflePreviewResponse(families_preview=previews, warnings=[], seed=seed, hash=preview_hash)


def auto_shuffle_commit(accepted_preview_hash: str, executed_by_user_id: str, notes: str = None, seed: str = None):
    # Always require a seed for commit
    if not seed:
        raise HTTPException(status_code=400, detail="seed required for commit")
    preview = auto_shuffle_preview(seed)
    if preview.hash != accepted_preview_hash:
        import logging 
        logging.info(f"The preview.hash is {preview.hash} and the accepted_preview_has is {accepted_preview_hash}")
        raise HTTPException(status_code=400, detail="preview hash mismatch; refresh preview")
    sb = get_supabase_client()
    run_row = {
        "executed_by": executed_by_user_id,
        "seed": preview.seed,
        "total_families": len(preview.families_preview),
        "total_students_assigned": sum(f.projected_size for f in preview.families_preview),
        "config": {},
        "notes": notes,
    }
    run_resp = sb.table("family_shuffle_runs").insert(run_row).execute()
    run_id = None
    if isinstance(run_resp.data, list) and run_resp.data:
        run_id = run_resp.data[0]["id"]
    if not run_id:
        raise HTTPException(status_code=500, detail="failed to create shuffle run")
    family_rows = []
    member_rows = []
    for fam in preview.families_preview:
        family_rows.append({
            "code": fam.temp_code,
            "name": None,
            "shuffle_run_id": run_id,
            "apostle_id": None,
        })
    fam_resp = sb.table("families").insert(family_rows).execute()
    created_families = fam_resp.data or []
    code_to_id = {row["code"]: row["id"] for row in created_families}
    for fam in preview.families_preview:
        fam_id = code_to_id[fam.temp_code]
        if fam.father_id:
            member_rows.append({"family_id": fam_id, "student_id": fam.father_id, "role": "father"})
        if fam.mother_id:
            member_rows.append({"family_id": fam_id, "student_id": fam.mother_id, "role": "mother"})
        for sid in fam.member_ids:
            member_rows.append({"family_id": fam_id, "student_id": sid, "role": "member"})
    if member_rows:
        sb.table("family_members").insert(member_rows).execute()
    return {"run_id": run_id, "families_created": len(created_families)}
