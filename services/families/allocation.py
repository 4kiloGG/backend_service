"""
Family allocation logic: preview and commit allocation of new students into families.
"""
from typing import List, Dict
import hashlib, random
from fastapi import HTTPException
from core import clock
from core.supabase.client import get_supabase_client
from .core import _validate_students_exist
from schemas.family import (
    AllocationPreviewRequest,
    AllocationPreviewResponse,
    AllocationFamilyPreview,
    AllocationCommitRequest,
)

def _hash_allocation_input(req: AllocationPreviewRequest, existing_family_count: int) -> str:
    m = hashlib.sha256()
    for label, arr in [
        ("freshmen", sorted(req.freshmen_ids)),
        ("mothers", sorted(req.mother_ids)),
        ("fathers", sorted(req.father_ids)),
        ("apostles", sorted(req.apostle_ids)),
    ]:
        m.update(label.encode()); m.update(b"|"); m.update(",".join(arr).encode())
    m.update(str(req.allow_new_families).encode())
    m.update((req.seed or "").encode())
    m.update(f"existing:{existing_family_count}".encode())
    return m.hexdigest()

def preview_allocation(req: AllocationPreviewRequest) -> AllocationPreviewResponse:
    # Validate students exist (leaders, apostles, freshmen)
    _validate_students_exist(req.freshmen_ids + req.mother_ids + req.father_ids + req.apostle_ids)
    sb = get_supabase_client()
    fam_resp = sb.table("families").select("id,code,apostle_id,active").eq("active", True).order("code").execute()
    families = fam_resp.data or []
    fam_ids = [f["id"] for f in families]
    # Current members only: a student who left (left_at set) is unassigned again and
    # neither counts toward the family's size nor leads it.
    members = (
        sb.table("family_members").select("family_id,student_id,role")
        .in_("family_id", fam_ids).is_("left_at", None).execute().data or []
    ) if fam_ids else []
    size_map: Dict[str,int] = {f["id"]:0 for f in families}
    parent_map: Dict[str, Dict[str, str]] = {f["id"]: {"mother": None, "father": None} for f in families}  # type: ignore
    for m in members:
        fid = m["family_id"]
        size_map[fid] = size_map.get(fid,0)+1
        role = m.get("role")
        if role in ("mother","father"):
            parent_map[fid][role] = m["student_id"]
    new_shells = []
    if req.allow_new_families:
        n = min(len(req.mother_ids), len(req.father_ids))
        existing_parent_ids = {m for pm in parent_map.values() for m in pm.values() if m}
        for i in range(n):
            mid = req.mother_ids[i]
            fid = req.father_ids[i]
            if mid in existing_parent_ids and fid in existing_parent_ids:
                continue
            code_seq = len(families) + len(new_shells) + 1
            code = f"F{str(code_seq).zfill(2)}"
            new_shells.append({
                "code": code,
                "mother_id": mid,
                "father_id": fid,
                "members": [],
                "existing_family_id": None,
                "current_size_before": 0,
            })
    combined = []
    for f in families:
        combined.append({
            "code": f["code"],
            "existing_family_id": f["id"],
            "new_family": False,
            "mother_id": parent_map[f["id"]]["mother"],
            "father_id": parent_map[f["id"]]["father"],
            "members": [],
            "current_size_before": size_map.get(f["id"],0),
            "apostle_id": f.get("apostle_id"),
        })
    combined.extend([dict(s, new_family=True) for s in new_shells])
    if not combined:
        raise HTTPException(status_code=400, detail="no active families and no new leader pairs provided")
    combined.sort(key=lambda x: x["code"])
    seed = req.seed or clock.now().strftime("%Y%m%d%H%M%S")
    rng = random.Random(seed)
    warnings: List[str] = []
    seen = set()
    duplicates = [sid for sid in req.freshmen_ids if sid in seen or seen.add(sid)]  # type: ignore
    if duplicates:
        warnings.append(f"duplicate freshmen ids provided (deduplicated): {len(set(duplicates))}")
    assigned_student_ids = {m["student_id"] for m in members}
    graduated_ids = set()
    if req.freshmen_ids:
        stu_resp = sb.table("students").select("id,account_verified").in_("id", req.freshmen_ids).execute()
        graduated_ids = {str(r["id"]) for r in (stu_resp.data or []) if r.get("account_verified") == "graduated"}
    input_unique = list(dict.fromkeys(req.freshmen_ids))
    excluded_graduated = [sid for sid in input_unique if str(sid) in graduated_ids]
    if excluded_graduated:
        sample = ", ".join(excluded_graduated[:5])
        more = "" if len(excluded_graduated) <= 5 else f" (+{len(excluded_graduated)-5} more)"
        warnings.append(f"excluded {len(excluded_graduated)} graduated student(s): {sample}{more}")
    unassigned_freshmen = [sid for sid in input_unique if sid not in assigned_student_ids and str(sid) not in graduated_ids]
    excluded_assigned = [sid for sid in input_unique if sid in assigned_student_ids and str(sid) not in graduated_ids]
    if excluded_assigned:
        sample = ", ".join(excluded_assigned[:5])
        more = "" if len(excluded_assigned) <= 5 else f" (+{len(excluded_assigned)-5} more)"
        warnings.append(f"excluded {len(excluded_assigned)} freshmen already assigned to a family: {sample}{more}")
    rng.shuffle(unassigned_freshmen)
    for sid in unassigned_freshmen:
        combined.sort(key=lambda c: c["current_size_before"] + len(c["members"]))
        combined[0]["members"].append(sid)
    apostle_cycle = list(req.apostle_ids)
    for idx, fam in enumerate(combined):
        if req.replace_apostles and apostle_cycle:
            fam["apostle_id"] = apostle_cycle[idx % len(apostle_cycle)]
    previews: List[AllocationFamilyPreview] = []
    for fam in combined:
        previews.append(AllocationFamilyPreview(
            code=fam["code"],
            existing_family_id=fam.get("existing_family_id"),
            new_family=fam.get("new_family", False),
            current_size_before=fam["current_size_before"],
            projected_size_after=fam["current_size_before"] + len(fam["members"]),
            added_freshmen_ids=fam["members"],
            mother_id=fam.get("mother_id"),
            father_id=fam.get("father_id"),
            apostle_id=fam.get("apostle_id"),
        ))
    h = _hash_allocation_input(req, len(families))
    return AllocationPreviewResponse(seed=seed, hash=h, families_preview=previews, warnings=warnings)

def commit_allocation(req: AllocationCommitRequest, executed_by_user_id: str):
    sb = get_supabase_client()
    fam_resp = sb.table("families").select("id,code,apostle_id").eq("active", True).execute()
    active_families = fam_resp.data or []
    existing_active_count = len(active_families)
    expected_hash = _hash_allocation_input(req, existing_active_count)
    if expected_hash != req.accepted_preview_hash:
        raise HTTPException(status_code=400, detail="preview hash mismatch; refresh preview")
    preview = preview_allocation(req)
    run_row = {
        "executed_by": executed_by_user_id,
        "seed": preview.seed,
        "total_families": len(preview.families_preview),
        "total_students_assigned": sum(len(f.added_freshmen_ids) for f in preview.families_preview),
        "config": {"replace_apostles": req.replace_apostles, "allow_new_families": req.allow_new_families},
        "notes": None,
        "run_type": "allocation",
    }
    try:
        response = sb.rpc("commit_family_allocation", {
            "p_run": run_row,
            "p_families": [family.model_dump() for family in preview.families_preview],
            "p_apostle_ids": req.apostle_ids if req.replace_apostles else [],
        }).execute()
    except Exception as error:
        raise HTTPException(status_code=500, detail="allocation_commit_failed") from error

    return response.data
