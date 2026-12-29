"""Blog drafts stay private: readers see only published posts; admins preview drafts.

Seam 2: the real current-user dependency runs with only token decoding stubbed,
because opening a post works with or without a token.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
from main import app

STAMP = "2026-12-01T08:00:00+00:00"


def post(slug, status, deleted_at=None):
    return {
        "id": f"id-{slug}",
        "slug": slug,
        "title": slug.title(),
        "body_markdown": "text",
        "author_user_id": "u-admin",
        "status": status,
        "published_at": STAMP if status == "published" else None,
        "created_at": STAMP,
        "updated_at": STAMP,
        "deleted_at": deleted_at,
        "images": [],
        "tags": [],
    }


POSTS = [post("hello", "published"), post("secret", "draft"), post("gone", "published", deleted_at=STAMP)]
STUDENTS = [
    {"id": "s-student", "user_id": "u-student", "role": "student", "account_verified": "active"},
    {"id": "s-admin", "user_id": "u-admin", "role": "admin", "account_verified": "active"},
]


@pytest.fixture(autouse=True)
def db(fake_db, monkeypatch):
    db = fake_db("security.authz", "services.blog", tables={"students": STUDENTS, "blog_posts": POSTS})
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def get(path, user_id=None):
    headers = {"Authorization": f"Bearer tok-{user_id}"} if user_id else {}
    return TestClient(app).get(path, headers=headers)


@pytest.mark.parametrize("user_id", [None, "u-student"])
def test_reader_opens_a_published_post(user_id):
    resp = get("/blog/posts/hello", user_id)
    assert resp.status_code == 200
    assert resp.json()["slug"] == "hello"


@pytest.mark.parametrize("user_id", [None, "u-student"])
def test_reader_gets_404_for_a_draft(user_id):
    assert get("/blog/posts/secret", user_id).status_code == 404


def test_admin_previews_a_draft():
    resp = get("/blog/posts/secret", "u-admin")
    assert resp.status_code == 200
    assert resp.json()["status"] == "draft"


@pytest.mark.parametrize("user_id", [None, "u-admin"])
def test_deleted_post_is_404_for_everyone(user_id):
    assert get("/blog/posts/gone", user_id).status_code == 404


def test_admin_list_includes_drafts_when_asked():
    slugs = {p["slug"] for p in get("/blog/posts?include_drafts=true", "u-admin").json()["items"]}
    assert slugs == {"hello", "secret"}


@pytest.mark.parametrize("user_id", [None, "u-student"])
def test_reader_list_never_includes_drafts(user_id):
    slugs = {p["slug"] for p in get("/blog/posts?include_drafts=true", user_id).json()["items"]}
    assert slugs == {"hello"}


def test_bad_token_reads_as_anonymous():
    assert get("/blog/posts/secret", "u-nobody").status_code == 404
    assert get("/blog/posts/hello", "u-nobody").status_code == 200


@pytest.mark.parametrize("user_id, code", [(None, 401), ("u-student", 403), ("u-admin", 200)])
def test_lookup_by_id_stays_admin_only(user_id, code):
    assert get("/blog/posts/by-id/id-secret", user_id).status_code == code
