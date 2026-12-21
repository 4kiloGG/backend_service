import os
import uuid
from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

# NOTE: These tests assume the announcements table exists in the connected Supabase project.
# They are lightweight integration-style tests; for deterministic runs you may need an isolated test DB.

@pytest.fixture(scope="module", autouse=True)
def seed_admin():
    sb = get_supabase_client()
    sb.table("students").upsert({
        "id": "99999999-0000-0000-0000-000000000999",
        "user_id": "aaaaaaaa-0000-0000-0000-000000000999",
        "role": "admin",
        "first_name": "Admin",
        "last_name": "User",
        "email": "admin.test@example.com"
    }).execute()

def _auth():
    return {"Authorization": "Bearer tok-admin-test"}

@pytest.fixture(autouse=True)
def patch_jwt(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        # Return the students.user_id value to satisfy role lookup
        return "aaaaaaaa-0000-0000-0000-000000000999"
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    yield

def test_list_announcements_basic():
    r = client.get('/announcements?limit=5')
    assert r.status_code == 200
    body = r.json()
    assert 'items' in body and isinstance(body['items'], list)
    assert 'next_cursor' in body


def test_create_and_get_announcement():
    title = f"Test Announcement {uuid.uuid4()}"
    payload = {"title": title, "body": "Body text"}
    cr = client.post('/announcements/', json=payload, headers=_auth())
    assert cr.status_code == 200, cr.text
    created = cr.json()
    assert created['title'] == title
    ann_id = created['id']

    gr = client.get(f'/announcements/{ann_id}')
    assert gr.status_code == 200
    got = gr.json()
    assert got['id'] == ann_id
    assert got['body'] == 'Body text'


def test_create_invalid_title():
    payload = {"title": "", "body": "abc"}
    r = client.post('/announcements/', json=payload, headers=_auth())
    assert r.status_code == 422  # Pydantic validation should trigger


def test_create_with_tags_and_validation():
    title = f"Tagged Announcement {uuid.uuid4()}"
    payload = {"title": title, "body": "Has tags", "tags": ["News", "Update", "update"]}
    cr = client.post('/announcements/', json=payload, headers=_auth())
    assert cr.status_code == 200, cr.text
    created = cr.json()
    # duplicates should collapse & lowercase
    assert sorted(created['tags']) == ["news", "update"]

    # invalid too many tags
    bad_payload = {"title": "X", "body": "B", "tags": ["a1","b2","c3","d4","e5","f6","g7"]}
    r2 = client.post('/announcements', json=bad_payload)
    assert r2.status_code == 422

    # invalid character
    bad_char = {"title": "Y", "body": "B", "tags": ["ok", "bad*"]}
    r3 = client.post('/announcements', json=bad_char)
    assert r3.status_code == 422


def test_filter_by_tag():
    # Create two announcements with distinct tags
    import uuid
    tag_unique = f"tag{uuid.uuid4().hex[:6]}"
    client.post('/announcements/', json={"title": f"A {tag_unique}", "body": "X", "tags": [tag_unique, "shared"]}, headers=_auth())
    client.post('/announcements/', json={"title": "B other", "body": "Y", "tags": ["other", "shared"]}, headers=_auth())
    r = client.get(f'/announcements?tag={tag_unique}')
    assert r.status_code == 200
    data = r.json()
    assert all(tag_unique in (item.get('tags') or []) for item in data['items'])
