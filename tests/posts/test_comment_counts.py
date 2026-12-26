"""Forum and blog posts return their comment count in lists and detail.

Seam 1: HTTP routes and the in-memory database. The count itself is kept by database
triggers (tests/local_stack/test_comment_counts_db.py); here the stored value must
reach the response, and a post stored before the column existed reads as 0.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
from main import app

STAMP = "2026-12-01T08:00:00+00:00"


def forum_post(id_, **extra):
    return {
        "id": id_, "title": id_, "body_markdown": "text", "category": "general", "images": [], "tags": [],
        "author_user_id": "u-1", "locked": False, "created_at": STAMP, "updated_at": STAMP, "deleted_at": None,
        **extra,
    }


def blog_post(slug, **extra):
    return {
        "id": f"id-{slug}", "slug": slug, "title": slug, "body_markdown": "text", "author_user_id": "u-1",
        "status": "published", "published_at": STAMP, "created_at": STAMP, "updated_at": STAMP,
        "deleted_at": None, "images": [], "tags": [], **extra,
    }


@pytest.fixture(autouse=True)
def db(fake_db, monkeypatch):
    db = fake_db(
        "security.authz", "services.forum", "services.blog",
        tables={
            "students": [{"id": "s-1", "user_id": "u-1", "role": "student", "account_verified": "active"}],
            "forum_posts": [forum_post("f-busy", comment_count=7), forum_post("f-old")],
            "blog_posts": [blog_post("busy", comment_count=3), blog_post("old")],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def get(path, user_id=None):
    headers = {"Authorization": f"Bearer tok-{user_id}"} if user_id else {}
    return TestClient(app).get(path, headers=headers)


def counts(items, key="id"):
    return {item[key]: item["comment_count"] for item in items}


def test_forum_list_shows_comment_counts():
    resp = get("/forum/posts", user_id="u-1")
    assert resp.status_code == 200
    assert counts(resp.json()["items"]) == {"f-busy": 7, "f-old": 0}


def test_forum_post_shows_its_comment_count():
    assert get("/forum/posts/f-busy", user_id="u-1").json()["comment_count"] == 7


def test_blog_list_shows_comment_counts():
    resp = get("/blog/posts")
    assert resp.status_code == 200
    assert counts(resp.json()["items"], key="slug") == {"busy": 3, "old": 0}


def test_blog_post_shows_its_comment_count():
    assert get("/blog/posts/busy").json()["comment_count"] == 3
