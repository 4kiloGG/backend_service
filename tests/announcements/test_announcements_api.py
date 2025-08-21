import os
import uuid
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

# NOTE: These tests assume the announcements table exists in the connected Supabase project.
# They are lightweight integration-style tests; for deterministic runs you may need an isolated test DB.

def test_list_announcements_basic():
    r = client.get('/announcements?limit=5')
    assert r.status_code == 200
    body = r.json()
    assert 'items' in body and isinstance(body['items'], list)
    assert 'next_cursor' in body


def test_create_and_get_announcement():
    title = f"Test Announcement {uuid.uuid4()}"
    payload = {"title": title, "body": "Body text"}
    cr = client.post('/announcements', json=payload)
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
    r = client.post('/announcements', json=payload)
    assert r.status_code == 422  # Pydantic validation should trigger


def test_create_with_tags_and_validation():
    title = f"Tagged Announcement {uuid.uuid4()}"
    payload = {"title": title, "body": "Has tags", "tags": ["News", "Update", "update"]}
    cr = client.post('/announcements', json=payload)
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
    client.post('/announcements', json={"title": f"A {tag_unique}", "body": "X", "tags": [tag_unique, "shared"]})
    client.post('/announcements', json={"title": "B other", "body": "Y", "tags": ["other", "shared"]})
    r = client.get(f'/announcements?tag={tag_unique}')
    assert r.status_code == 200
    data = r.json()
    assert all(tag_unique in (item.get('tags') or []) for item in data['items'])
