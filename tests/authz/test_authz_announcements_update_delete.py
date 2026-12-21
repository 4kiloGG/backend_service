import pytest
from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def seed_students_announcements_ud():
    sb = get_supabase_client()
    for uid, user_id, role, fn, ln in [
        ("00000000-0000-0000-0000-000000000021", "21111111-0000-0000-0000-000000000021", "student", "Stu", "Dent"),
        ("00000000-0000-0000-0000-000000000022", "21111111-0000-0000-0000-000000000022", "admin", "Ad", "Min"),
    ]:
        sb.table("students").upsert({"id": uid, "user_id": user_id, "role": role, "first_name": fn, "last_name": ln}).execute()

@pytest.fixture(autouse=True)
def patch_jwt(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        mapping = {
            "tok-student-ann": "00000000-0000-0000-0000-000000000021",
            "tok-admin-ann": "00000000-0000-0000-0000-000000000022",
        }
        return mapping[token]
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    yield

def _create():
    res = client.post(
        "/announcements/",
        headers={"Authorization": "Bearer tok-admin-ann"},
        json={"title": "U1", "body": "Body"}
    )
    assert res.status_code in (200,201), res.text
    return res.json()["id"]


def test_update_forbidden_for_student():
    aid = _create()
    res = client.put(
        f"/announcements/{aid}",
        headers={"Authorization": "Bearer tok-student-ann"},
        json={"title": "Nope"}
    )
    assert res.status_code == 403


def test_update_allowed_for_admin():
    aid = _create()
    res = client.put(
        f"/announcements/{aid}",
        headers={"Authorization": "Bearer tok-admin-ann"},
        json={"title": "Updated"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["title"] == "Updated"


def test_delete_forbidden_for_student():
    aid = _create()
    res = client.delete(
        f"/announcements/{aid}",
        headers={"Authorization": "Bearer tok-student-ann"},
    )
    assert res.status_code == 403


def test_delete_allowed_for_admin():
    aid = _create()
    res = client.delete(
        f"/announcements/{aid}",
        headers={"Authorization": "Bearer tok-admin-ann"},
    )
    assert res.status_code == 204, res.text


def test_update_not_found():
    res = client.put(
        "/announcements/11111111-1111-1111-1111-111111111111",
        headers={"Authorization": "Bearer tok-admin-ann"},
        json={"title": "X"}
    )
    assert res.status_code == 404


def test_delete_not_found():
    res = client.delete(
        "/announcements/22222222-2222-2222-2222-222222222222",
        headers={"Authorization": "Bearer tok-admin-ann"},
    )
    assert res.status_code == 404


def test_update_tags_add_and_remove():
    # create with tags
    res = client.post(
        "/announcements/",
        headers={"Authorization": "Bearer tok-admin-ann"},
        json={"title": "Tagged", "body": "Body", "tags": ["One", "Two"]}
    )
    aid = res.json()["id"]
    up = client.put(
        f"/announcements/{aid}",
        headers={"Authorization": "Bearer tok-admin-ann"},
        json={"tags": ["two", "Three"]}
    )
    assert up.status_code == 200, up.text
    tags = sorted(up.json()["tags"])
    assert tags == ["three", "two"], tags
