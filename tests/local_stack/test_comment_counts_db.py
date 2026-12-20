"""Posts keep their comment count through triggers (migration 20261222000002)."""

from __future__ import annotations

import uuid

import pytest

TITLE = "SEAM3 comment count"
AUTHOR = ""  # set per test to a throwaway auth user (blog comments must belong to one)


@pytest.fixture
def db(local_db):
    global AUTHOR

    def clean():
        local_db.table("forum_posts").delete().eq("title", TITLE).execute()
        local_db.table("blog_posts").delete().eq("title", TITLE).execute()

    user = local_db.auth.admin.create_user(
        {"email": f"seam3-{uuid.uuid4().hex[:8]}@example.test", "password": uuid.uuid4().hex, "email_confirm": True}
    ).user
    AUTHOR = user.id
    clean()
    yield local_db
    clean()
    local_db.auth.admin.delete_user(user.id)


def forum_post(db):
    return db.table("forum_posts").insert(
        {"title": TITLE, "body_markdown": "x", "category": "general", "author_user_id": AUTHOR}
    ).execute().data[0]


def blog_post(db):
    return db.table("blog_posts").insert(
        {"title": TITLE, "slug": f"seam3-{uuid.uuid4().hex[:8]}", "body_markdown": "x", "author_user_id": AUTHOR,
         "status": "published"}
    ).execute().data[0]


def row(db, table, id_):
    return db.table(table).select("comment_count,updated_at").eq("id", id_).execute().data[0]


def count(db, table, id_):
    return row(db, table, id_)["comment_count"]


def test_forum_count_follows_adds_soft_deletes_restores_and_deletes(db):
    post = forum_post(db)
    assert post["comment_count"] == 0
    add = lambda: db.table("forum_comments").insert(  # noqa: E731
        {"post_id": post["id"], "body_markdown": "c", "author_user_id": AUTHOR}
    ).execute().data[0]
    first, second = add(), add()
    assert count(db, "forum_posts", post["id"]) == 2

    db.table("forum_comments").update({"deleted_at": "2026-12-20T10:00:00+00:00"}).eq("id", first["id"]).execute()
    assert count(db, "forum_posts", post["id"]) == 1
    db.table("forum_comments").update({"deleted_at": "2026-12-20T11:00:00+00:00"}).eq("id", first["id"]).execute()
    assert count(db, "forum_posts", post["id"]) == 1  # deleting again changes nothing

    db.table("forum_comments").update({"deleted_at": None}).eq("id", first["id"]).execute()
    assert count(db, "forum_posts", post["id"]) == 2

    db.table("forum_comments").update({"body_markdown": "edited"}).eq("id", second["id"]).execute()
    assert count(db, "forum_posts", post["id"]) == 2

    db.table("forum_comments").delete().eq("id", second["id"]).execute()
    assert count(db, "forum_posts", post["id"]) == 1


def test_blog_count_follows_adds_soft_deletes_restores_and_deletes(db):
    post = blog_post(db)
    add = lambda: db.table("blog_comments").insert(  # noqa: E731
        {"post_id": post["id"], "body_markdown": "c", "author_user_id": AUTHOR}
    ).execute().data[0]
    first, second = add(), add()
    assert count(db, "blog_posts", post["id"]) == 2

    db.table("blog_comments").update({"is_deleted": True}).eq("id", first["id"]).execute()
    assert count(db, "blog_posts", post["id"]) == 1
    db.table("blog_comments").update({"is_deleted": False}).eq("id", first["id"]).execute()
    assert count(db, "blog_posts", post["id"]) == 2

    db.table("blog_comments").delete().eq("id", second["id"]).execute()
    assert count(db, "blog_posts", post["id"]) == 1


@pytest.mark.parametrize("table, comments", [("forum_posts", "forum_comments"), ("blog_posts", "blog_comments")])
def test_a_new_comment_does_not_mark_the_post_edited(db, table, comments):
    post = forum_post(db) if table == "forum_posts" else blog_post(db)
    before = row(db, table, post["id"])["updated_at"]

    db.table(comments).insert({"post_id": post["id"], "body_markdown": "c", "author_user_id": AUTHOR}).execute()

    after = row(db, table, post["id"])
    assert after["comment_count"] == 1
    assert after["updated_at"] == before


def test_editing_a_post_still_moves_updated_at(db):
    post = forum_post(db)

    db.table("forum_posts").update({"body_markdown": "edited"}).eq("id", post["id"]).execute()

    assert row(db, "forum_posts", post["id"])["updated_at"] != post["updated_at"]
