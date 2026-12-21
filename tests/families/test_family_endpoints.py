import uuid
from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"
STUDENT_USER_ID = "bbbbbbbb-0000-0000-0000-00000000stud"

@pytest.fixture(scope="module", autouse=True)
def seed_users():
    sb = get_supabase_client()
    # base student rows
    base_rows = [
        {"id": str(uuid.uuid4()), "user_id": ADMIN_USER_ID, "role": "admin", "department": "cs", "academic_year": "Y1"},
        {"id": str(uuid.uuid4()), "user_id": STUDENT_USER_ID, "role": "student", "department": "cs", "academic_year": "Y1"},
    ]
    # Add some leader candidate students
    for _ in range(4):
        base_rows.append({"id": str(uuid.uuid4()), "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"})
    sb.table("students").upsert(base_rows).execute()

@pytest.fixture(autouse=True)
def patch_jwt(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        if token == 'tok-admin':
            return ADMIN_USER_ID
        if token == 'tok-student':
            return STUDENT_USER_ID
        return STUDENT_USER_ID
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    yield

def _admin():
    return {"Authorization": "Bearer tok-admin"}

def _student():
    return {"Authorization": "Bearer tok-student"}

def test_preview_requires_admin():
    r = client.post("/families/shuffle/preview", json={"mother_ids":[], "father_ids":[], "apostle_ids":[]}, headers=_student())
    assert r.status_code in (401,403)

def test_leader_candidates_and_commit_flow():
    # Fetch some student ids to act as leaders
    sb = get_supabase_client()
    rows = (sb.table("students").select("id").limit(4).execute().data) or []
    ids = [r['id'] for r in rows]
    mothers = ids[:2]
    fathers = ids[2:4]
    # Upsert leader candidates
    cr = client.post("/families/leader_candidates", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": []}, headers=_admin())
    assert cr.status_code == 200, cr.text
    # Preview
    pr = client.post("/families/shuffle/preview", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx"}, headers=_admin())
    assert pr.status_code == 200, pr.text
    preview = pr.json()
    h = preview['hash']
    # Commit
    cm = client.post("/families/shuffle/commit", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx", "accepted_preview_hash": h}, headers=_admin())
    assert cm.status_code == 200, cm.text
    # /me for admin (as leader) should show a family now (may or may not if admin not in leader list)
    me = client.get("/families/me", headers=_admin())
    assert me.status_code == 200

def test_assign_new_student():
    # Create a new student to assign
    sb = get_supabase_client()
    new_student_id = str(uuid.uuid4())
    sb.table("students").upsert({"id": new_student_id, "user_id": str(uuid.uuid4()), "role": "student", "department": "physics", "academic_year": "Y1"}).execute()
    r = client.post("/families/assign_new_student", json={"student_id": new_student_id}, headers=_admin())
    assert r.status_code == 200, r.text