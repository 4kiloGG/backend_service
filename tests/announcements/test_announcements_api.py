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
