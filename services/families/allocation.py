"""
Family allocation logic: preview and commit allocation of new students into families.
"""
from typing import List, Dict, Any, Optional
from datetime import datetime
import hashlib, random
import uuid
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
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
    mem_resp = sb.table("family_members").select("family_id,student_id,role").in_("family_id", fam_ids).execute() if fam_ids else type('obj',(object,),{'data': []})()
    members = mem_resp.data or []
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
    seed = req.seed or datetime.utcnow().strftime("%Y%m%d%H%M%S")
    rng = random.Random(seed)
    warnings: List[str] = []
    seen = set()
    duplicates = [sid for sid in req.freshmen_ids if sid in seen or seen.add(sid)]  # type: ignore
    if duplicates:
        warnings.append(f"duplicate freshmen ids provided (deduplicated): {len(set(duplicates))}")
    assigned_student_ids = {m["student_id"] for m in members}
    input_unique = list(dict.fromkeys(req.freshmen_ids))
    unassigned_freshmen = [sid for sid in input_unique if sid not in assigned_student_ids]
    excluded_assigned = [sid for sid in input_unique if sid in assigned_student_ids]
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

def commit_allocation(req: AllocationCommitRequest, executed_by_user_id: uuid.UUID):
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
    run_resp = sb.table("family_shuffle_runs").insert(run_row).execute()
    run_id = run_resp.data[0]["id"] if run_resp.data else None
    if not run_id:
        raise HTTPException(status_code=500, detail="failed to create allocation run")

    created_apostle_ids: List[str] = []
    created_families: List[Dict[str, Any]] = []
    updated_families_old_apostle: Dict[str, Optional[str]] = {}
    inserted_member_rows: List[Dict[str, Any]] = []

    try:
        apostle_id_map: Dict[str,str] = {}
        if req.replace_apostles and req.apostle_ids:
            rows = []
            for idx, sid in enumerate(req.apostle_ids):
                rows.append({"student_id": sid, "label": f"Apostle {idx+1}", "shuffle_run_id": run_id})
            ap_resp = sb.table("apostles").insert(rows).execute()
            for r in (ap_resp.data or []):
                sid = r.get("student_id"); aid = r.get("id")
                if sid and aid:
                    apostle_id_map[sid] = aid
                    created_apostle_ids.append(aid)

        new_family_rows = []
        for fam in preview.families_preview:
            if fam.new_family:
                new_family_rows.append({
                    "code": fam.code,
                    "name": None,
                    "shuffle_run_id": run_id,
                    "apostle_id": apostle_id_map.get(fam.apostle_id) if req.replace_apostles else None,
                })
        if new_family_rows:
            fam_ins = sb.table("families").insert(new_family_rows).execute()
            created_families = fam_ins.data or []

        code_to_id = {f["code"]: f["id"] for f in active_families}
        code_to_id.update({f["code"]: f["id"] for f in created_families})

        if req.replace_apostles and apostle_id_map:
            update_groups: Dict[str, List[str]] = {}
            active_old_map = {f["id"]: f.get("apostle_id") for f in active_families}
            for fam in preview.families_preview:
                if not fam.new_family:
                    student_apostle_id = fam.apostle_id
                    apostle_db_id = apostle_id_map.get(student_apostle_id) if student_apostle_id else None
                    if apostle_db_id:
                        fid = code_to_id.get(fam.code)
                        if fid:
                            if fid not in updated_families_old_apostle:
                                updated_families_old_apostle[fid] = active_old_map.get(fid)
                            update_groups.setdefault(apostle_db_id, []).append(fid)
            for apostle_db_id, fam_ids in update_groups.items():
                if fam_ids:
                    sb.table("families").update({"apostle_id": apostle_db_id}).in_("id", fam_ids).execute()

        member_rows = []
        for fam in preview.families_preview:
            if fam.new_family:
                fid = code_to_id[fam.code]
                if fam.mother_id:
                    member_rows.append({"family_id": fid, "student_id": fam.mother_id, "role": "mother", "assignment_source": "allocation"})
                if fam.father_id:
                    member_rows.append({"family_id": fid, "student_id": fam.father_id, "role": "father", "assignment_source": "allocation"})
                for sid in fam.added_freshmen_ids:
                    member_rows.append({"family_id": fid, "student_id": sid, "role": "member", "assignment_source": "allocation"})
            else:
                if fam.added_freshmen_ids:
                    fid = code_to_id.get(fam.code)
                    if fid:
                        for sid in fam.added_freshmen_ids:
                            member_rows.append({"family_id": fid, "student_id": sid, "role": "member", "assignment_source": "allocation"})
        if member_rows:
            fam_ids = list({row["family_id"] for row in member_rows})
            stu_ids = list({row["student_id"] for row in member_rows})
            existing_pairs = set()
            if fam_ids and stu_ids:
                mem_resp = sb.table("family_members").select("family_id,student_id").in_("family_id", fam_ids).in_("student_id", stu_ids).execute()
                for m in (mem_resp.data or []):
                    existing_pairs.add((m["family_id"], m["student_id"]))
            filtered_rows = [row for row in member_rows if (row["family_id"], row["student_id"]) not in existing_pairs]
            if filtered_rows:
                sb.table("family_members").insert(filtered_rows).execute()
                inserted_member_rows = filtered_rows

    except Exception as e:
        # Best-effort rollback
        try:
            for fid, old_val in updated_families_old_apostle.items():
                sb.table("families").update({"apostle_id": old_val}).eq("id", fid).execute()
        except Exception:
            pass
        try:
            if inserted_member_rows:
                # Remove inserted members from this attempt
                for chunk_start in range(0, len(inserted_member_rows), 1000):
                    chunk = inserted_member_rows[chunk_start:chunk_start+1000]
                    for row in chunk:
                        sb.table("family_members").delete().eq("family_id", row["family_id"]).eq("student_id", row["student_id"]).eq("role", row["role"]).execute()
        except Exception:
            pass
        try:
            if created_families:
                sb.table("families").update({"active": False}).in_("id", [f["id"] for f in created_families]).execute()
        except Exception:
            pass
        try:
            if created_apostle_ids:
                sb.table("apostles").delete().in_("id", created_apostle_ids).execute()
        except Exception:
            pass
        try:
            sb.table("family_shuffle_runs").update({"notes": f"rollback due to error: {str(e)}"}).eq("id", run_id).execute()
        except Exception:
            pass
        raise HTTPException(status_code=500, detail="allocation commit failed; rollback attempted")

    return {
        "run_id": run_id,
        "families_created": len(created_families),
        "freshmen_assigned": sum(len(f.added_freshmen_ids) for f in preview.families_preview),
    }

# Helper import for student validation
from .core import _validate_students_exist
