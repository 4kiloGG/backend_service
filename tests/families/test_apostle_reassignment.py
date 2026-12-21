from services.families import preview_allocation, commit_allocation
from schemas.family import AllocationPreviewRequest, AllocationCommitRequest
from core.supabase.client import get_supabase_client
import uuid
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"

def _seed_family_with_leaders(code: str, mother_id: str, father_id: str):
    sb = get_supabase_client()
    run = sb.table("family_shuffle_runs").insert({"executed_by": ADMIN_USER_ID, "seed": "s", "total_families": 1, "total_students_assigned": 0, "config": {}, "run_type": "allocation"}).execute().data[0]
    fam = sb.table("families").insert({"code": code, "shuffle_run_id": run["id"], "active": True}).execute().data[0]
    sb.table("family_members").insert([
        {"family_id": fam["id"], "student_id": mother_id, "role": "mother", "assignment_source": "allocation"},
        {"family_id": fam["id"], "student_id": father_id, "role": "father", "assignment_source": "allocation"},
    ]).execute()
    return fam

def test_apostle_reassignment_updates_existing_families():
    sb = get_supabase_client()
    # Seed leaders and apostles
    mother = str(uuid.uuid4())
    father = str(uuid.uuid4())
    apostle1 = str(uuid.uuid4())
    apostle2 = str(uuid.uuid4())
    sb.table("students").upsert([
        {"id": mother, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"},
        {"id": father, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"},
        {"id": apostle1, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y3"},
        {"id": apostle2, "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y3"},
    ]).execute()

    famA = _seed_family_with_leaders("FA1", mother, father)
    famB = _seed_family_with_leaders("FB1", mother, father)

    # No freshmen needed; we just want apostle reassignment across existing families
    req = AllocationPreviewRequest(
        freshmen_ids=[],
        mother_ids=[mother],
        father_ids=[father],
        apostle_ids=[apostle1, apostle2],
        allow_new_families=False,
        replace_apostles=True,
        seed="apostle-seed",
    )
    preview = preview_allocation(req)
    commit_req = AllocationCommitRequest(**req.model_dump(), accepted_preview_hash=preview.hash)
    commit_allocation(commit_req, executed_by_user_id=ADMIN_USER_ID)

    # Verify families got apostle_id set to one of the created apostles
    fam_rows = sb.table("families").select("id,apostle_id").in_("id", [famA["id"], famB["id"]]).execute().data
    assert all(r.get("apostle_id") for r in fam_rows)
