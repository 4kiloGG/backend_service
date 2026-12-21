from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client
import uuid
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"
STUDENT_USER_ID = "bbbbbbbb-0000-0000-0000-00000000stud"

def _admin():
    return {"Authorization": "Bearer tok-admin"}

def _student():
    return {"Authorization": "Bearer tok-student"}

def test_leave_request_flow_admin_override():
    sb = get_supabase_client()
    # Ensure a student exists and is assigned to a family
    sid = str(uuid.uuid4())
    sb.table("students").upsert({"id": sid, "user_id": STUDENT_USER_ID, "role": "student", "department": "cs", "academic_year": "Y1"}).execute()
    run = sb.table("family_shuffle_runs").insert({"executed_by": ADMIN_USER_ID, "seed": "seed-lv", "total_families": 1, "total_students_assigned": 0, "config": {}, "run_type": "allocation"}).execute().data[0]
    fam = sb.table("families").insert({"code": "LV01", "shuffle_run_id": run["id"], "active": True}).execute().data[0]
    mem = sb.table("family_members").insert({"family_id": fam["id"], "student_id": sid, "role": "member", "assignment_source": "post_shuffle"}).execute().data[0]

    # Student creates a leave request
    r = client.post("/families/leave_requests", json={"description": "Need to pause"}, headers=_student())
    assert r.status_code == 200, r.text
    req = r.json()["request"]

    # Admin approves (override)
    d = client.post(f"/families/leave_requests/{req['id']}/admin_decide", json={"admin_approved": True}, headers=_admin())
    assert d.status_code == 200, d.text
    decided = d.json()["request"]
    assert decided["admin_approved"] is True
    assert decided["resolved_at"] is not None

    # Member should now have left_at set
    m = sb.table("family_members").select("left_at").eq("id", mem["id"]).single().execute().data
    assert m["left_at"] is not None

def test_leave_request_cancel():
    sb = get_supabase_client()
    sid = str(uuid.uuid4())
    sb.table("students").upsert({"id": sid, "user_id": STUDENT_USER_ID, "role": "student", "department": "cs", "academic_year": "Y1"}).execute()
    run = sb.table("family_shuffle_runs").insert({"executed_by": ADMIN_USER_ID, "seed": "seed-lv2", "total_families": 1, "total_students_assigned": 0, "config": {}, "run_type": "allocation"}).execute().data[0]
    fam = sb.table("families").insert({"code": "LV02", "shuffle_run_id": run["id"], "active": True}).execute().data[0]
    sb.table("family_members").insert({"family_id": fam["id"], "student_id": sid, "role": "member", "assignment_source": "post_shuffle"}).execute()

    r = client.post("/families/leave_requests", json={"description": "Testing cancel"}, headers=_student())
    assert r.status_code == 200, r.text
    req_id = r.json()["request"]["id"]

    c = client.post(f"/families/leave_requests/{req_id}/cancel", headers=_student())
    assert c.status_code == 200, c.text
    # Ensure cancelled_at set in DB
    dbrec = sb.table("family_leave_requests").select("cancelled_at").eq("id", req_id).single().execute().data
    assert dbrec["cancelled_at"] is not None
