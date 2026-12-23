"""Only admins lock or unlock a forum post; the rest get a clear 403."""

from __future__ import annotations

import pytest

POST = "11111111-1111-1111-1111-111111111111"
AUTHOR = "u-author"
OTHER = "u-other"


def _post(**overrides):
    row = {
        "id": POST,
        "title": "Topic",
        "body_markdown": "Body",
        "category": "general",
        "images": [],
        "tags": [],
        "author_user_id": AUTHOR,
        "locked": False,
        "comment_count": 0,
        "created_at": "2026-12-20T09:00:00+00:00",
        "updated_at": "2026-12-20T09:00:00+00:00",
        "deleted_at": None,
    }
    row.update(overrides)
    return row


@pytest.fixture
def db(fake_db):
    return fake_db("services.forum", tables={"forum_posts": [_post()]})


def test_author_cannot_lock_their_own_post(db, login):
    resp = login("student", AUTHOR).patch(f"/forum/posts/{POST}", json={"locked": True})

    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "lock_admin_only"
    assert db.tables["forum_posts"][0]["locked"] is False


def test_another_student_cannot_lock_a_post(db, login):
    resp = login("student", OTHER).patch(f"/forum/posts/{POST}", json={"locked": True})

    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "lock_admin_only"


def test_admin_can_lock_and_unlock_a_post(db, login):
    client = login("admin", "u-admin")

    locked = client.patch(f"/forum/posts/{POST}", json={"locked": True})
    assert locked.status_code == 200, locked.text
    assert locked.json()["locked"] is True
    assert db.tables["forum_posts"][0]["locked"] is True

    unlocked = client.patch(f"/forum/posts/{POST}", json={"locked": False})
    assert unlocked.status_code == 200, unlocked.text
    assert unlocked.json()["locked"] is False
    assert db.tables["forum_posts"][0]["locked"] is False


def test_author_can_still_edit_an_unlocked_post(db, login):
    resp = login("student", AUTHOR).patch(f"/forum/posts/{POST}", json={"title": "New title"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["title"] == "New title"


def test_author_still_cannot_edit_a_locked_post(db, login):
    db.tables["forum_posts"][0]["locked"] = True

    resp = login("student", AUTHOR).patch(f"/forum/posts/{POST}", json={"title": "New title"})

    assert resp.status_code == 423
    assert resp.json()["error"]["message"] == "post_locked"


def test_comment_post_id_mismatch_is_still_400(db, login):
    resp = login("student", AUTHOR).post(
        f"/forum/posts/{POST}/comments",
        json={"post_id": "22222222-2222-2222-2222-222222222222", "body_markdown": "hi"},
    )

    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "post_id_mismatch"
