from services.students import list_students_service
from core.supabase.client import get_supabase_client
import uuid
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

def test_unassigned_only_filters_assigned_students():
    sb = get_supabase_client()
    sid_assigned = str(uuid.uuid4())
    sid_free = str(uuid.uuid4())
    sb.table("students").upsert([
        {"id": sid_assigned, "user_id": str(uuid.uuid4()), "role": "student", "department": "cs", "academic_year": "Y1"},
        {"id": sid_free, "user_id": str(uuid.uuid4()), "role": "student", "department": "cs", "academic_year": "Y1"},
    ]).execute()
    # Create a family and assign one student
    run = sb.table("family_shuffle_runs").insert({"executed_by": "test", "seed": "s", "total_families": 1, "total_students_assigned": 0, "config": {}, "run_type": "allocation"}).execute().data[0]
    fam = sb.table("families").insert({"code": "STU1", "shuffle_run_id": run["id"], "active": True}).execute().data[0]
    sb.table("family_members").insert({"family_id": fam["id"], "student_id": sid_assigned, "role": "member", "assignment_source": "allocation"}).execute()

    res = list_students_service(limit=50, unassigned_only=True)
    ids = [s.id for s in res.items]
    assert sid_assigned not in ids
    assert sid_free in ids
