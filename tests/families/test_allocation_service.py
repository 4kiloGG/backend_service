from services.families import preview_allocation, commit_allocation
from schemas.family import AllocationPreviewRequest, AllocationCommitRequest
from core.supabase.client import get_supabase_client
import uuid
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"

def _seed_basic():
    sb = get_supabase_client()
    # create some existing families if absent? For simplicity ensure at least one active family
    # Insert students (freshmen + leaders)
    students = []
    for i in range(4):
        students.append({"id": str(uuid.uuid4()), "user_id": str(uuid.uuid4()), "role": "student", "department": "cs", "academic_year": "Y1"})
    # leaders (year2)
    for i in range(2):
        students.append({"id": f"mother{i}", "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"})
        students.append({"id": f"father{i}", "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"})
    sb.table("students").upsert(students).execute()
    # ensure one existing family with parents to test existing distribution
    fam_resp = sb.table("families").select("id,code").limit(1).execute()
    if not fam_resp.data:
        run = sb.table("family_shuffle_runs").insert({"executed_by": ADMIN_USER_ID, "seed": "s", "total_families": 1, "total_students_assigned": 0, "config": {}, "run_type": "allocation"}).execute()
        fam = sb.table("families").insert({"code": "F01", "shuffle_run_id": run.data[0]["id"]}).execute().data[0]
        # add one existing parent
        sb.table("family_members").insert({"family_id": fam["id"], "student_id": "mother0", "role": "mother", "assignment_source": "allocation"}).execute()

def test_allocation_preview_and_commit(monkeypatch):
    _seed_basic()
    sb = get_supabase_client()
    # Collect freshmen ids (academic_year Y1)
    fres = sb.table("students").select("id,academic_year").eq("academic_year", "Y1").execute().data or []
    freshmen_ids = [r["id"] for r in fres][:4]
    req = AllocationPreviewRequest(
        freshmen_ids=freshmen_ids,
        mother_ids=["mother0","mother1"],
        father_ids=["father0","father1"],
        apostle_ids=[],
        allow_new_families=True,
        seed="seedx",
        replace_apostles=False,
    )
    preview = preview_allocation(req)
    assert preview.families_preview, "should produce preview families"
    commit_req = AllocationCommitRequest(**req.model_dump(), accepted_preview_hash=preview.hash)
    result = commit_allocation(commit_req, executed_by_user_id=ADMIN_USER_ID)
    assert result["freshmen_assigned"] >= len(freshmen_ids)

def test_allocation_hash_mismatch_raises():
    _seed_basic()
    sb = get_supabase_client()
    fres = sb.table("students").select("id,academic_year").eq("academic_year", "Y1").execute().data or []
    freshmen_ids = [r["id"] for r in fres][:2]
    req = AllocationCommitRequest(
        freshmen_ids=freshmen_ids,
        mother_ids=["mother0"],
        father_ids=["father0"],
        apostle_ids=[],
        allow_new_families=True,
        seed="seedz",
        replace_apostles=False,
        accepted_preview_hash="bogus",
    )
    from fastapi import HTTPException
    try:
        commit_allocation(req, executed_by_user_id=ADMIN_USER_ID)
    except HTTPException as e:
        assert e.status_code == 400
    else:
        assert False, "expected HTTPException for hash mismatch"