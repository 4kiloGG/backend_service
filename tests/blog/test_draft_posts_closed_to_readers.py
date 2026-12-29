"""Comments and reactions follow the same rule as reading: drafts are for admins only."""

from __future__ import annotations

import pytest

import services.blog_comments as blog_comments

STAMP = "2026-12-01T08:00:00+00:00"


def post(id_, status):
    return {"id": id_, "slug": id_, "title": id_.title(), "body_markdown": "text", "author_user_id": "u-admin",
            "status": status, "published_at": STAMP if status == "published" else None, "created_at": STAMP,
            "updated_at": STAMP, "deleted_at": None, "images": [], "tags": []}


@pytest.fixture(autouse=True)
def db(fake_db, monkeypatch):
    db = fake_db("services.blog", "services.blog_comments", "services.reactions", tables={
        "blog_posts": [post("p-live", "published"), post("p-draft", "draft")],
        "blog_comments": [], "reactions": [], "students": [],
    })
    db.defaults("blog_comments", updated_at=lambda: STAMP, is_deleted=False, parent_id=None)
    monkeypatch.setattr(blog_comments.notification_orchestrator, "notify_blog_comment", lambda **_k: None)
    return db


CALLS = [
    ("get", "/blog/posts/{id}/comments", None),
    ("post", "/blog/posts/{id}/comments", {"body_markdown": "hi"}),
    ("get", "/blog/posts/{id}/reactions", None),
    ("put", "/blog/posts/{id}/reactions", {"reaction": "like"}),
    ("delete", "/blog/posts/{id}/reactions", None),
]


def call(client, method, path, body, post_id):
    url = path.format(id=post_id)
    return getattr(client, method)(url, json=body) if body is not None else getattr(client, method)(url)


@pytest.mark.parametrize("method, path, body", CALLS)
def test_a_draft_is_not_found_for_students(login, db, method, path, body):
    resp = call(login("student"), method, path, body, "p-draft")
    assert resp.status_code == 404
    assert db.tables["blog_comments"] == [] and db.tables["reactions"] == []


@pytest.mark.parametrize("method, path, body", CALLS)
def test_a_published_post_still_works_for_students(login, method, path, body):
    assert call(login("student"), method, path, body, "p-live").status_code in (200, 201)


@pytest.mark.parametrize("method, path, body", CALLS)
def test_admins_can_use_drafts(login, method, path, body):
    assert call(login("admin"), method, path, body, "p-draft").status_code in (200, 201)
