from typing import List, Dict, Any, Tuple
from datetime import datetime
import random, hashlib
from fastapi import HTTPException
from core.supabase.client import get_supabase_client
from schemas.family import (
    ShufflePreviewRequest,
    ShufflePreviewResponse,
    ShuffleFamilyPreview,
    ShuffleCommitRequest,
    Family,
    FamilyMember,
    FamiliesListResponse,
    FamilyMembersResponse,
    AssignNewStudentRequest,
    AssignNewStudentResponse,
    FamilyResponse,
    FamilyShuffleRun,
    LeaderCandidatesUpsertRequest,
    LeaderCandidatesResponse,
)

def _hash_preview_input(req: ShufflePreviewRequest, existing_count: int) -> str:
    # Stable hash of input lists + seed + existing families count ensures determinism with offset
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

def _fetch_students_pool(exclude_ids: List[str]) -> List[Dict[str, Any]]:
    sb = get_supabase_client()
    # Fetch essential columns; ignore inactive filtering for now (TODO if column exists)
    resp = sb.table("students").select("id,department,academic_year").execute()
    rows = resp.data or []
    pool = [r for r in rows if r["id"] not in exclude_ids]
    # Sort to ensure deterministic ordering across preview/commit
    pool.sort(key=lambda r: r["id"])
    return pool

def _validate_students_exist(ids: List[str]):
    if not ids:
        return
    sb = get_supabase_client()
    resp = sb.table("students").select("id").in_("id", ids).execute()  # type: ignore
    found = {r["id"] for r in (resp.data or [])}
    missing = [i for i in ids if i not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"unknown student ids: {missing}")

def _build_family_shells(mothers: List[str], fathers: List[str], existing_count: int) -> List[Dict[str, Any]]:
    shells: List[Dict[str, Any]] = []
    n = max(len(mothers), len(fathers))
    for i in range(n):
        seq = existing_count + i + 1
        shells.append({
            "temp_code": f"F{str(seq).zfill(2)}",
            "mother_id": mothers[i] if i < len(mothers) else None,
            "father_id": fathers[i] if i < len(fathers) else None,
            "members": []  # will hold student ids
        })
    return shells

def _group_students(pool: List[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    buckets: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for r in pool:
        dept = r.get("department") or "unknown"
        year = r.get("academic_year") or "unknown"
        key = (dept, year)
        buckets.setdefault(key, []).append(r)
    return buckets

def _shuffle_bucket(bucket: List[Dict[str, Any]], seed: str, salt: str) -> None:
    rng = random.Random(seed + ":" + salt)
    rng.shuffle(bucket)

def _distribute_students(shells: List[Dict[str, Any]], buckets: Dict[Tuple[str, str], List[Dict[str, Any]]], seed: str) -> None:
    # Round-robin across families smallest size first within each bucket
    for key, bucket in buckets.items():
        _shuffle_bucket(bucket, seed, f"{key[0]}:{key[1]}")
        while bucket:
            # sort shells by current total (leaders + assigned)
            shells.sort(key=lambda s: (len(s["members"]) + (1 if s.get("mother_id") else 0) + (1 if s.get("father_id") else 0)))
            for shell in shells:
                if not bucket:
                    break
                student = bucket.pop()
                shell["members"].append(student)

def _get_existing_families_count() -> int:
    sb = get_supabase_client()
    try:
        resp = sb.table("families").select("id", count='exact').limit(1).execute()  # type: ignore
        # supabase-py may not expose count directly; fallback to len(data)
        data = resp.data or []
        return len(data) if len(data) > 0 else 0
    except Exception:
        return 0

def _preview(req: ShufflePreviewRequest) -> ShufflePreviewResponse:
    seed = req.seed or datetime.utcnow().strftime("%Y%m%d%H%M%S")
    # Validate no overlaps among lists
    overlaps = set(req.mother_ids) & set(req.father_ids) | set(req.mother_ids) & set(req.apostle_ids) | set(req.father_ids) & set(req.apostle_ids)
    if overlaps:
        raise HTTPException(status_code=400, detail=f"overlapping ids in leader/apostle lists: {sorted(list(overlaps))}")
    _validate_students_exist(req.mother_ids + req.father_ids + req.apostle_ids)
    existing_count = _get_existing_families_count()
    shells = _build_family_shells(req.mother_ids, req.father_ids, existing_count)
    if not shells:
        raise HTTPException(status_code=400, detail="at least one leader (mother or father) required to form families")
    exclude = list(set(req.mother_ids + req.father_ids + req.apostle_ids))
    pool = _fetch_students_pool(exclude)
    buckets = _group_students(pool)
    _distribute_students(shells, buckets, seed)
    previews: List[ShuffleFamilyPreview] = []
    for shell in shells:
        dept_mix: Dict[str, int] = {}
        year_mix: Dict[str, int] = {}
        for m in shell["members"]:
            dept_mix[m.get("department") or "unknown"] = dept_mix.get(m.get("department") or "unknown", 0) + 1
            year_mix[m.get("academic_year") or "unknown"] = year_mix.get(m.get("academic_year") or "unknown", 0) + 1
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

def preview_shuffle(req: ShufflePreviewRequest) -> ShufflePreviewResponse:
    return _preview(req)

def commit_shuffle(req: ShuffleCommitRequest, executed_by_user_id: str):
    existing_count = _get_existing_families_count()
    preview_hash = _hash_preview_input(req, existing_count)
    if preview_hash != req.accepted_preview_hash:
        raise HTTPException(status_code=400, detail="preview hash mismatch; refresh preview")
    preview = _preview(req)  # recompute; deterministic
    sb = get_supabase_client()
    # Begin writes; Supabase client lacks explicit transaction; rely on backend DB or later move to RPC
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
    # Create apostles (placeholders if fewer than 12? keep exactly provided for now)
    apostle_rows = []
    for idx, ap_student_id in enumerate(req.apostle_ids):
        apostle_rows.append({
            "student_id": ap_student_id,
            "label": f"Apostle {idx+1}",
            "shuffle_run_id": run_id,
        })
    if apostle_rows:
        ap_resp = sb.table("apostles").insert(apostle_rows).execute()
        # map in order
        created_apostles = ap_resp.data or []
    else:
        created_apostles = []
    # map apostle index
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
    # Insert members (leaders + assigned members)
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

def list_families() -> FamiliesListResponse:
    sb = get_supabase_client()
    resp = sb.table("families").select("id,code,name,created_at,active,apostle_id").order("code").execute()
    rows = resp.data or []
    return FamiliesListResponse(items=[Family(**r) for r in rows])

def get_family(family_id: str) -> FamilyResponse:
    sb = get_supabase_client()
    resp = sb.table("families").select("id,code,name,created_at,active,apostle_id").eq("id", family_id).single().execute()
    if not resp.data:
        raise HTTPException(status_code=404, detail="family not found")
    return FamilyResponse(family=Family(**resp.data))

def get_latest_shuffle_run() -> FamilyShuffleRun:
    sb = get_supabase_client()
    resp = sb.table("family_shuffle_runs").select("id,executed_by,executed_at,seed,total_families,total_students_assigned,config,notes").order("executed_at", desc=True).limit(1).execute()
    rows = resp.data or []
    if not rows:
        raise HTTPException(status_code=404, detail="no shuffle runs")
    return FamilyShuffleRun(**rows[0])

def get_family_members(family_id: str) -> FamilyMembersResponse:
    sb = get_supabase_client()
    resp = sb.table("family_members").select("id,family_id,student_id,role,joined_at,left_at,assignment_source").eq("family_id", family_id).execute()
    rows = resp.data or []
    return FamilyMembersResponse(items=[FamilyMember(**r) for r in rows])

def assign_new_student(req: AssignNewStudentRequest) -> AssignNewStudentResponse:
    # Placement: smallest size, tie-breaker: fewest members of student's department.
    sb = get_supabase_client()
    fam_resp = sb.table("families").select("id,code").execute()
    families = fam_resp.data or []
    if not families:
        raise HTTPException(status_code=400, detail="no families exist")
    stu_resp = sb.table("students").select("id,department").eq("id", req.student_id).single().execute()
    if not stu_resp.data:
        raise HTTPException(status_code=404, detail="student not found")
    dept = (stu_resp.data.get("department") or "unknown").lower()
    mem_resp = sb.table("family_members").select("family_id,student_id").execute()
    members = mem_resp.data or []
    # Build maps
    size_map: Dict[str, int] = {f["id"]: 0 for f in families}
    fam_member_ids: Dict[str, List[str]] = {f["id"]: [] for f in families}
    for row in members:
        fid = row["family_id"]
        size_map[fid] = size_map.get(fid, 0) + 1
        fam_member_ids.setdefault(fid, []).append(row["student_id"])
    # Fetch departments for all member student ids once
    all_member_ids = {sid for lst in fam_member_ids.values() for sid in lst}
    dept_map: Dict[str, str] = {}
    if all_member_ids:
        dep_resp = sb.table("students").select("id,department").in_("id", list(all_member_ids)).execute()  # type: ignore
        for r in (dep_resp.data or []):
            dept_map[r["id"]] = (r.get("department") or "unknown").lower()
    # Evaluate candidate families
    best = None
    for f in families:
        fid = f["id"]
        size = size_map.get(fid, 0)
        same_dept_count = sum(1 for sid in fam_member_ids.get(fid, []) if dept_map.get(sid, "unknown") == dept)
        score = (size, same_dept_count)  # minimize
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

def get_family_for_user(user_id: str) -> Dict[str, Any]:
    """Return the family (and basic members) for the student whose auth user_id matches.
    If the student has multiple memberships (shouldn't happen), returns the first active family.
    """
    sb = get_supabase_client()
    # Resolve student id
    stu_resp = sb.table("students").select("id").eq("user_id", user_id).single().execute()
    if not stu_resp.data:
        raise HTTPException(status_code=404, detail="student profile not found")
    student_id = stu_resp.data["id"]
    mem_resp = sb.table("family_members").select("family_id,role").eq("student_id", student_id).limit(1).execute()
    if not mem_resp.data:
        return {"family": None}
    family_id = mem_resp.data[0]["family_id"]
    fam_resp = sb.table("families").select("id,code,name,created_at,active,apostle_id").eq("id", family_id).single().execute()
    if not fam_resp.data:
        return {"family": None}
    members_resp = sb.table("family_members").select("student_id,role").eq("family_id", family_id).execute()
    return {"family": fam_resp.data, "members": members_resp.data or []}

def get_shuffle_run_detail(run_id: str) -> Dict[str, Any]:
    sb = get_supabase_client()
    run_resp = sb.table("family_shuffle_runs").select("id,executed_by,executed_at,seed,total_families,total_students_assigned,config,notes").eq("id", run_id).single().execute()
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
    # Set active=false for families belonging to run
    try:
        sb.table("families").update({"active": False}).eq("shuffle_run_id", run_id).execute()
    except Exception:
        raise HTTPException(status_code=500, detail="failed to deactivate families")
    return {"run_id": run_id, "status": "deactivated"}

def upsert_leader_candidates(payload: LeaderCandidatesUpsertRequest, submitted_by: str) -> LeaderCandidatesResponse:
    # Clear existing rows for provided types then insert new ones.
    sb = get_supabase_client()
    all_ids = payload.mother_ids + payload.father_ids + payload.apostle_ids
    _validate_students_exist(all_ids)
    # Delete existing of those types
    types = []
    if payload.mother_ids: types.append('mother')
    if payload.father_ids: types.append('father')
    if payload.apostle_ids: types.append('apostle')
    if types:
        sb.table("leader_candidate_submissions").delete().in_("type", types).execute()  # type: ignore
    rows = []
    rows += [{"student_id": sid, "type": "mother", "submitted_by": submitted_by} for sid in payload.mother_ids]
    rows += [{"student_id": sid, "type": "father", "submitted_by": submitted_by} for sid in payload.father_ids]
    rows += [{"student_id": sid, "type": "apostle", "submitted_by": submitted_by} for sid in payload.apostle_ids]
    if rows:
        sb.table("leader_candidate_submissions").insert(rows).execute()
    return get_leader_candidates()

def get_leader_candidates() -> LeaderCandidatesResponse:
    sb = get_supabase_client()
    resp = sb.table("leader_candidate_submissions").select("student_id,type").execute()
    mothers: List[str] = []
    fathers: List[str] = []
    apostles: List[str] = []
    for r in (resp.data or []):
        t = r.get("type")
        sid = r.get("student_id")
        if t == 'mother': mothers.append(sid)
        elif t == 'father': fathers.append(sid)
        elif t == 'apostle': apostles.append(sid)
    return LeaderCandidatesResponse(mothers=mothers, fathers=fathers, apostles=apostles)
