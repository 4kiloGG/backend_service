import pytest
from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def seed_students_events():
    sb = get_supabase_client()
    for uid, user_id, role, fn, ln in [
        ("00000000-0000-0000-0000-000000000011", "31111111-0000-0000-0000-000000000011", "student", "Stu", "Dent"),
        ("00000000-0000-0000-0000-000000000012", "31111111-0000-0000-0000-000000000012", "admin", "Ad", "Min"),
    ]:
        sb.table("students").upsert({"id": uid, "user_id": user_id, "role": role, "first_name": fn, "last_name": ln}).execute()

@pytest.fixture(autouse=True)
def patch_jwt(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        mapping = {
            "tok-student-ev": "00000000-0000-0000-0000-000000000011",
            "tok-admin-ev": "00000000-0000-0000-0000-000000000012",
        }
        return mapping[token]
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    yield

def test_event_create_student_forbidden():
    res = client.post(
        "/events/",
        headers={"Authorization": "Bearer tok-student-ev"},
        json={"title": "E1", "starts_at": "2030-01-01T10:00:00Z"}
    )
    assert res.status_code == 403

def test_event_create_admin_allowed():
    res = client.post(
        "/events/",
        headers={"Authorization": "Bearer tok-admin-ev"},
        json={"title": "E2", "starts_at": "2030-01-02T10:00:00Z"}
    )
    assert res.status_code in (200,201), res.text
    data = res.json()
    eid = data["id"]
    up = client.put(
        f"/events/{eid}",
        headers={"Authorization": "Bearer tok-admin-ev"},
        json={"location": "Auditorium"}
    )
    assert up.status_code == 200, up.text
    assert up.json()["location"] == "Auditorium"

def test_event_update_student_forbidden():
    res = client.post(
        "/events/",
        headers={"Authorization": "Bearer tok-admin-ev"},
        json={"title": "E3", "starts_at": "2030-01-03T10:00:00Z"}
    )
    eid = res.json()["id"]
    up = client.put(
        f"/events/{eid}",
        headers={"Authorization": "Bearer tok-student-ev"},
        json={"title": "Nope"}
    )
    assert up.status_code == 403
