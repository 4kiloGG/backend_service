from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from schemas.forum import ForumCommentCreate
from services import forum


class FakeQuery:
    def __init__(self, sb, table):
        self.sb = sb
        self.table = table
        self.filters = []
        self._insert = None

    def select(self, *_args):
        return self

    def eq(self, col, value):
        self.filters.append((col, "eq", value))
        return self

    def is_(self, col, value):
        self.filters.append((col, "is", value))
        return self

    def limit(self, _n):
        return self

    def in_(self, col, values):
        self.filters.append((col, "in", values))
        return self

    def order(self, _col):
        return self

    def range(self, _start, _end):
        return self

    def insert(self, data):
        self._insert = data
        return self

    def _matches(self, row):
        for col, op, value in self.filters:
            if op == "eq" and row.get(col) != value:
                return False
            if op == "in" and row.get(col) not in value:
                return False
            if op == "is" and value is None and row.get(col) is not None:
                return False
        return True

    def execute(self):
        if self._insert is not None:
            row = {
                "id": "comment-new",
                **self._insert,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            self.sb.inserted.append(row)
            return type("Resp", (), {"data": [row]})()
        rows = [r for r in self.sb.rows.get(self.table, []) if self._matches(r)]
        return type("Resp", (), {"data": rows})()


class FakeSupabase:
    def __init__(self, rows):
        self.rows = rows
        self.inserted = []

    def table(self, name):
        return FakeQuery(self, name)


class FakeNotifier:
    def __init__(self):
        self.comments = []
        self.replies = []

    def notify_forum_comment(self, **kwargs):
        self.comments.append(kwargs)

    def notify_forum_reply(self, **kwargs):
        self.replies.append(kwargs)


POST_ID = "11111111-1111-1111-1111-111111111111"
OTHER_POST_ID = "22222222-2222-2222-2222-222222222222"
PARENT_ID = "33333333-3333-3333-3333-333333333333"
PARENT_AUTHOR = "user-parent"
CALLER = "user-caller"


def _setup(monkeypatch, parent_row):
    rows = {
        "forum_posts": [
            {
                "id": POST_ID,
                "locked": False,
                "author_user_id": "user-post-author",
                "title": "Topic",
                "deleted_at": None,
            }
        ],
        "forum_comments": [parent_row],
    }
    sb = FakeSupabase(rows)
    notifier = FakeNotifier()
    monkeypatch.setattr(forum, "get_supabase_client", lambda: sb)
    monkeypatch.setattr(forum, "_get_user_name", lambda _sb, _uid: "Tester")
    monkeypatch.setattr(forum, "notification_orchestrator", notifier)
    return sb, notifier


def _parent(**overrides):
    row = {
        "id": PARENT_ID,
        "post_id": POST_ID,
        "depth": 0,
        "author_user_id": PARENT_AUTHOR,
        "deleted_at": None,
    }
    row.update(overrides)
    return row


def test_reply_rejects_parent_from_another_post(monkeypatch):
    sb, _ = _setup(monkeypatch, _parent(post_id=OTHER_POST_ID))
    payload = ForumCommentCreate(post_id=POST_ID, parent_id=PARENT_ID, body_markdown="hi")

    with pytest.raises(HTTPException) as exc:
        forum.create_forum_comment(payload, CALLER)

    assert exc.value.status_code == 400
    assert exc.value.detail == "invalid_parent_comment"
    assert sb.inserted == []


def test_reply_rejects_soft_deleted_parent(monkeypatch):
    sb, _ = _setup(monkeypatch, _parent(deleted_at="2025-12-13T00:00:00+00:00"))
    payload = ForumCommentCreate(post_id=POST_ID, parent_id=PARENT_ID, body_markdown="hi")

    with pytest.raises(HTTPException) as exc:
        forum.create_forum_comment(payload, CALLER)

    assert exc.value.status_code == 400
    assert exc.value.detail == "invalid_parent_comment"
    assert sb.inserted == []


def test_reply_accepts_parent_on_same_post(monkeypatch):
    sb, notifier = _setup(monkeypatch, _parent())
    payload = ForumCommentCreate(post_id=POST_ID, parent_id=PARENT_ID, body_markdown="hi")

    comment = forum.create_forum_comment(payload, CALLER)

    assert comment.depth == 1
    assert comment.parent_id == PARENT_ID
    assert len(sb.inserted) == 1
    assert notifier.replies and notifier.replies[0]["comment_author_id"] == PARENT_AUTHOR


def test_reply_rejects_excessive_depth(monkeypatch):
    _setup(monkeypatch, _parent(depth=4))
    payload = ForumCommentCreate(post_id=POST_ID, parent_id=PARENT_ID, body_markdown="too deep")

    with pytest.raises(HTTPException) as exc:
        forum.create_forum_comment(payload, CALLER)

    assert exc.value.status_code == 400
    assert exc.value.detail == "max_depth_exceeded"
