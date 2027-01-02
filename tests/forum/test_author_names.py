"""Posts and comments carry the author's name, so the app doesn't show "Anonymous"."""

from __future__ import annotations

from uuid import uuid4

import pytest

POST, COMMENT, GONE, BLOG, BLOG_COMMENT = (str(uuid4()) for _ in range(5))
AT = "2027-01-01T09:00:00+00:00"


@pytest.fixture
def db(fake_db):
    def comment(cid, post, author):
        return {"id": cid, "post_id": post, "parent_id": None, "depth": 0, "body_markdown": "Hello", "author_user_id": author,
                "created_at": AT, "updated_at": AT, "deleted_at": None, "is_deleted": False}

    db = fake_db("services.forum", "services.blog", "services.blog_comments", tables={
        "students": [{"id": "s1", "user_id": "u-student", "first_name": "Abel", "last_name": "Bekele"}],
        "forum_posts": [{"id": POST, "title": "Question", "body_markdown": "?", "category": "general", "images": [], "tags": [],
                         "author_user_id": "u-student", "locked": False, "created_at": AT, "updated_at": AT, "deleted_at": None}],
        "forum_comments": [comment(COMMENT, POST, "u-student"), comment(GONE, POST, "u-gone")],
        "blog_posts": [{"id": BLOG, "slug": "news", "title": "News", "body_markdown": "!", "images": [], "tags": [], "author_user_id": "u-admin",
                        "status": "published", "published_at": AT, "created_at": AT, "updated_at": AT, "deleted_at": None, "is_deleted": False}],
        "blog_comments": [comment(BLOG_COMMENT, BLOG, "u-student")],
    })
    db.defaults("forum_comments", created_at=AT, updated_at=AT)
    return db


@pytest.fixture
def student(db, login):
    return login("student")


def test_forum_posts(student):
    assert student.get("/forum/posts").json()["items"][0]["author_name"] == "Abel Bekele"
    assert student.get(f"/forum/posts/{POST}").json()["author_name"] == "Abel Bekele"
    assert student.patch(f"/forum/posts/{POST}", json={"title": "Edited"}).json()["author_name"] == "Abel Bekele"


def test_forum_comments_and_an_account_that_is_gone(student):
    comments = student.get(f"/forum/posts/{POST}/comments").json()["comments"]
    assert {c["id"]: c["author_name"] for c in comments} == {COMMENT: "Abel Bekele", GONE: None}
    assert student.patch(f"/forum/comments/{COMMENT}", json={"body_markdown": "Hi"}).json()["author_name"] == "Abel Bekele"


def test_blog_comments(student):
    resp = student.get(f"/blog/posts/{BLOG}/comments")
    assert resp.status_code == 200, resp.text
    assert resp.json()["comments"][0]["author_name"] == "Abel Bekele"
    assert student.patch(f"/blog/comments/{BLOG_COMMENT}", json={"body_markdown": "Hi"}).json()["author_name"] == "Abel Bekele"
