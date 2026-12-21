from services.families import preview_allocation, commit_allocation
from schemas.family import AllocationPreviewRequest, AllocationCommitRequest
from core.supabase.client import get_supabase_client
from fastapi import HTTPException
import uuid
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"

def _seed_students(n: int, year: str = "Y1", dept: str = "cs") -> list[str]:
    sb = get_supabase_client()
    ids = []
    rows = []
    for _ in range(n):
        sid = str(uuid.uuid4())
        ids.append(sid)
        rows.append({
            "id": sid,
            "user_id": str(uuid.uuid4()),
            "role": "student",
            "department": dept,
            "academic_year": year,
        })
    sb.table("students").upsert(rows).execute()
    return ids

def _ensure_family_with_parent(parent_id: str):
    sb = get_supabase_client()
    run = sb.table("family_shuffle_runs").insert({
        "executed_by": ADMIN_USER_ID,
        "seed": "seed-test",
        "total_families": 1,
        "total_students_assigned": 0,
        "config": {},
        "run_type": "allocation",
    }).execute().data[0]
    fam = sb.table("families").insert({"code": "FWARN", "shuffle_run_id": run["id"], "active": True}).execute().data[0]
    sb.table("family_members").upsert({
        "family_id": fam["id"],
        "student_id": parent_id,
        "role": "mother",
        "assignment_source": "allocation",
    }).execute()
    return fam["id"], fam["code"]

def test_preview_warnings_for_duplicates_and_already_assigned():
    sb = get_supabase_client()
    # Seed leaders and an existing family with a parent
    mother = str(uuid.uuid4())
    father = str(uuid.uuid4())
    sb.table("students").upsert([
        {"id": mother, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"},
        {"id": father, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"},
    ]).execute()
    fam_id, _ = _ensure_family_with_parent(parent_id=mother)

    # Seed freshmen and assign one to existing family to trigger "already assigned"
    fres = _seed_students(3, year="Y1")
    already = fres[0]
    sb.table("family_members").insert({
        "family_id": fam_id,
        "student_id": already,
        "role": "member",
        "assignment_source": "allocation",
    }).execute()

    # Duplicate freshmen ids in input
    dup_list = [fres[1], fres[1], fres[2], already]
    req = AllocationPreviewRequest(
        freshmen_ids=dup_list,
        mother_ids=[mother],
        father_ids=[father],
        apostle_ids=[],
        allow_new_families=True,
        replace_apostles=False,
        seed="warn-seed",
    )
    preview = preview_allocation(req)
    assert any("duplicate freshmen" in w for w in preview.warnings)
    assert any("already assigned" in w for w in preview.warnings)

    # Ensure commit still works with accepted hash
    commit_req = AllocationCommitRequest(**req.model_dump(), accepted_preview_hash=preview.hash)
    res = commit_allocation(commit_req, executed_by_user_id=ADMIN_USER_ID)
    assert res["freshmen_assigned"] >= 2
