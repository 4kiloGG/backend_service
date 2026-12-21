"""Announcements: list, create, read, tag rules and the tag filter.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture(autouse=True)
def db(announcements_db):
    return announcements_db


@pytest.fixture
def admin(login):
    return login("admin")


def test_list_announcements_basic():
    r = TestClient(app).get("/announcements?limit=5")

    assert r.status_code == 200
    assert r.json() == {"items": [], "next_cursor": None}


def test_create_and_get_announcement(admin):
    cr = admin.post("/announcements/", json={"title": "Fasting starts", "body": "Body text"})
    assert cr.status_code == 200, cr.text
    ann_id = cr.json()["id"]

    gr = TestClient(app).get(f"/announcements/{ann_id}")

    assert gr.status_code == 200
    assert gr.json()["title"] == "Fasting starts"
    assert gr.json()["body"] == "Body text"


def test_create_invalid_title(admin):
    r = admin.post("/announcements/", json={"title": "", "body": "abc"})

    assert r.status_code == 422


def test_create_with_tags_and_validation(admin):
    cr = admin.post("/announcements/", json={"title": "Tagged", "body": "Has tags", "tags": ["News", "Update", "update"]})
    assert cr.status_code == 200, cr.text
    assert sorted(cr.json()["tags"]) == ["news", "update"]

    too_many = admin.post("/announcements/", json={"title": "X", "body": "B", "tags": ["a1", "b2", "c3", "d4", "e5", "f6", "g7"]})
    bad_char = admin.post("/announcements/", json={"title": "Y", "body": "B", "tags": ["ok", "bad*"]})

    assert too_many.status_code == 422
    assert bad_char.status_code == 422


def test_filter_by_tag(admin):
    admin.post("/announcements/", json={"title": "A", "body": "X", "tags": ["timket", "shared"]})
    admin.post("/announcements/", json={"title": "B", "body": "Y", "tags": ["other", "shared"]})

    r = TestClient(app).get("/announcements?tag=Timket")

    assert r.status_code == 200
    assert [item["title"] for item in r.json()["items"]] == ["A"]
