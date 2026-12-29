"""
Shuffle logic for families: preview and commit shuffling of all students into families.
"""
from typing import List, Dict, Any
from datetime import datetime
import random, hashlib
from fastapi import HTTPException
from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all
from utils.ethiopian_calendar import ethiopian_year, student_batch_year
from schemas.family import (
    ShufflePreviewRequest,
    ShufflePreviewResponse,
    ShuffleFamilyPreview,
    ShuffleCommitRequest,
)
from .core import _validate_students_exist
import uuid

def _hash_preview_input(req: ShufflePreviewRequest, existing_count: int) -> str:
    m = hashlib.sha256()
    for label, arr in [
        ("mothers", sorted(req.mother_ids)),
        ("fathers", sorted(req.father_ids)),
        ("apostles", sorted(req.apostle_ids)),
    ]:
        m.update(label.encode()); m.update("|".encode()); m.update(",".join(arr).encode())
    m.update((req.seed or "").encode())
    m.update(f"existing:{existing_count}".encode())
    return m.hexdigest()

def preview_shuffle(req: ShufflePreviewRequest) -> ShufflePreviewResponse:
    seed = req.seed or datetime.utcnow().strftime("%Y%m%d%H%M%S")
    overlaps = set(req.mother_ids) & set(req.father_ids) | set(req.mother_ids) & set(req.apostle_ids) | set(req.father_ids) & set(req.apostle_ids)
    if overlaps:
        raise HTTPException(status_code=400, detail=f"overlapping ids in leader/apostle lists: {sorted(list(overlaps))}")
    _validate_students_exist(req.mother_ids + req.father_ids + req.apostle_ids)
    sb = get_supabase_client()
    existing_count = len(read_all(lambda: sb.table("families").select("id")))
    shells = _build_family_shells(req.mother_ids, req.father_ids, existing_count)
    if not shells:
        raise HTTPException(status_code=400, detail="at least one leader (mother or father) required to form families")
    exclude = list(set(req.mother_ids + req.father_ids + req.apostle_ids))
    pool = _fetch_students_pool(exclude)
    buckets = _group_students(pool)
    _distribute_students(shells, buckets, seed)
    current_ec = ethiopian_year(clock.now().date())
    previews: List[ShuffleFamilyPreview] = []
    for shell in shells:
        dept_mix: Dict[str, int] = {}
        year_mix: Dict[str, int] = {}
        for m in shell["members"]:
            dept_mix[m.get("department") or "unknown"] = dept_mix.get(m.get("department") or "unknown", 0) + 1
            batch = student_batch_year(m, current_ec)
            label = f"Batch {batch}" if batch is not None else (m.get("academic_year") or "unknown")
            year_mix[label] = year_mix.get(label, 0) + 1
        projected_size = len(shell["members"]) + (1 if shell.get("mother_id") else 0) + (1 if shell.get("father_id") else 0)
        previews.append(ShuffleFamilyPreview(
            temp_code=shell["temp_code"],
            father_id=shell.get("father_id"),
            mother_id=shell.get("mother_id"),
            member_ids=[m["id"] for m in shell["members"]],
            projected_size=projected_size,
            dept_mix=dept_mix,
            academic_year_mix=year_mix,
        ))
    return ShufflePreviewResponse(families_preview=previews, warnings=[], seed=seed, hash=_hash_preview_input(req, existing_count))

def commit_shuffle(req: ShuffleCommitRequest, executed_by_user_id: str):
    sb = get_supabase_client()
    existing_count = len(read_all(lambda: sb.table("families").select("id")))
    preview_hash = _hash_preview_input(req, existing_count)
    if preview_hash != req.accepted_preview_hash:
        raise HTTPException(status_code=400, detail="preview hash mismatch; refresh preview")
    preview = preview_shuffle(req)
    run_row = {
        "executed_by": executed_by_user_id,
        "seed": preview.seed,
        "total_families": len(preview.families_preview),
        "total_students_assigned": sum(f.projected_size for f in preview.families_preview),
        "config": req.constraints or {},
        "notes": req.notes,
    }
    run_resp = sb.table("family_shuffle_runs").insert(run_row).execute()
    run_id = None
    if isinstance(run_resp.data, list) and run_resp.data:
        run_id = run_resp.data[0]["id"]
    if not run_id:
        raise HTTPException(status_code=500, detail="failed to create shuffle run")
    apostle_rows = []
    for idx, ap_student_id in enumerate(req.apostle_ids):
        apostle_rows.append({
            "student_id": ap_student_id,
            "label": f"Apostle {idx+1}",
            "shuffle_run_id": run_id,
        })
    if apostle_rows:
        ap_resp = sb.table("apostles").insert(apostle_rows).execute()
        created_apostles = ap_resp.data or []
    else:
        created_apostles = []
    apostle_ids_cycle = [row["id"] for row in created_apostles] if created_apostles else []
    family_rows = []
    member_rows = []
    for idx, fam in enumerate(preview.families_preview):
        apostle_id = apostle_ids_cycle[idx % len(apostle_ids_cycle)] if apostle_ids_cycle else None
        family_rows.append({
            "code": fam.temp_code,
            "name": None,
            "shuffle_run_id": run_id,
            "apostle_id": apostle_id,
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

# Helper functions for shuffle logic
from .utils import _build_family_shells, _fetch_students_pool, _group_students, _distribute_students