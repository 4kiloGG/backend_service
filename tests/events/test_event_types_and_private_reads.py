"""Q35 (admin-managed event types) and Q-a (forum & resource library require sign-in)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
from main import app

STAMP = "2026-12-24T09:00:00+00:00"


@pytest.fixture
def et_db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))
    # Creating an event soon to start sends notices; these tests are about event types.
    monkeypatch.setattr("services.events.notification_orchestrator.notify_event_reminder", lambda **_k: None)
    db = fake_db(
        "security.authz",
        "services.events",
        "services.attendance_analytics",
        "services.forum",
        "services.resources",
        "services.announcements",
        tables={
            "students": [
                {"id": "s-admin", "user_id": "u-admin", "role": "admin", "account_verified": "active"},
                {"id": "s-active", "user_id": "u-active", "role": "student", "account_verified": "active", "batch_year": 2016},
                {"id": "s-grad", "user_id": "u-grad", "role": "student", "account_verified": "graduated", "batch_year": 2014},
                {"id": "s-pend", "user_id": "u-pend", "role": "student", "account_verified": "pending", "batch_year": 2019},
            ],
            "event_types": [
                {"id": "et-1", "slug": "fellowship", "name": "Fellowship", "description": None, "active": True, "sort_order": 1, "created_at": STAMP, "updated_at": STAMP},
                {"id": "et-2", "slug": "retreat", "name": "Retreat", "description": None, "active": True, "sort_order": 2, "created_at": STAMP, "updated_at": STAMP},
            ],
            "events": [],
            "course_runs": [],
            "attendance": [],
            "announcements": [
                {"id": "an-1", "title": "Hello", "body_markdown": "Body", "pinned": False, "urgent": False, "created_at": STAMP, "updated_at": STAMP}
            ],
            "forum_posts": [
                {"id": "fp-1", "title": "Post", "body_markdown": "Text", "category": "general", "images": [], "tags": [], "author_user_id": "u-active", "locked": False, "comment_count": 0, "created_at": STAMP, "updated_at": STAMP, "deleted_at": None}
            ],
            "forum_comments": [],
            "resources": [
                {"id": "res-1", "type": "spiritual_book", "title": "Book", "description": "Desc", "created_at": STAMP, "updated_at": STAMP}
            ],
            "resource_assets": [],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _req(method: str, path: str, user_id: str | None = None, **kwargs):
    headers = {"Authorization": f"Bearer tok-{user_id}"} if user_id else {}
    return getattr(TestClient(app), method)(path, headers=headers, **kwargs)


def test_event_types_crud_and_visibility(et_db):
    # Public list returns active types
    pub = _req("get", "/events/types")
    assert pub.status_code == 200
    assert [t["slug"] for t in pub.json()["items"]] == ["fellowship", "retreat"]

    # Non-admin cannot create
    assert _req("post", "/events/types", "u-active", json={"name": "Prayer"}).status_code == 403

    # Admin creates a type
    created = _req("post", "/events/types", "u-admin", json={"name": "Prayer Night", "sort_order": 3})
    assert created.status_code == 201, created.text
    tid = created.json()["id"]
    assert created.json()["slug"] == "prayer-night"

    # Duplicate rejected
    assert _req("post", "/events/types", "u-admin", json={"name": "prayer night"}).status_code == 409

    # Deactivate type
    upd = _req("patch", f"/events/types/{tid}", "u-admin", json={"active": False})
    assert upd.status_code == 200
    assert upd.json()["active"] is False

    # Non-admin with include_inactive=true still only sees active
    non_admin = _req("get", "/events/types", "u-active", params={"include_inactive": True})
    assert [t["slug"] for t in non_admin.json()["items"]] == ["fellowship", "retreat"]

    # Admin with include_inactive=true sees all
    admin_all = _req("get", "/events/types", "u-admin", params={"include_inactive": True})
    assert len(admin_all.json()["items"]) == 3


def test_events_filter_and_analytics_include_event_type(et_db):
    # Invalid event_type_id rejected
    bad = _req(
        "post",
        "/events/",
        "u-admin",
        json={
            "title": "Bad",
            "starts_at": "2026-12-25T10:00:00+00:00",
            "ends_at": "2026-12-25T12:00:00+00:00",
            "event_type_id": "missing",
        },
    )
    assert bad.status_code == 400

    ev1 = _req(
        "post",
        "/events/",
        "u-admin",
        json={
            "title": "Weekly Fellowship",
            "starts_at": "2026-12-25T10:00:00+00:00",
            "ends_at": "2026-12-25T12:00:00+00:00",
            "event_type_id": "et-1",
        },
    )
    assert ev1.status_code == 200, ev1.text
    assert ev1.json()["event_type_name"] == "Fellowship"

    ev2 = _req(
        "post",
        "/events/",
        "u-admin",
        json={
            "title": "Annual Retreat",
            "starts_at": "2026-12-26T10:00:00+00:00",
            "ends_at": "2026-12-26T14:00:00+00:00",
            "event_type_id": "et-2",
        },
    )
    assert ev2.status_code == 200, ev2.text

    # Filter by event_type_id
    filtered = _req("get", "/events", params={"event_type_id": "et-1"})
    assert filtered.status_code == 200
    assert [e["title"] for e in filtered.json()["items"]] == ["Weekly Fellowship"]

    # Overview analytics exposes event_type_id & event_type_name
    ov = _req("get", "/attendance/analytics/overview", "u-admin", params={"ec_year": 2019})
    assert ov.status_code == 200
    by_title = {e["title"]: e for e in ov.json()["events"]}
    assert by_title["Weekly Fellowship"]["event_type_id"] == "et-1"
    assert by_title["Weekly Fellowship"]["event_type_name"] == "Fellowship"


def test_q_a_forum_and_resources_require_signin_while_announcements_and_events_stay_public(et_db):
    private_paths = [
        "/forum/posts",
        "/forum/posts/fp-1",
        "/forum/posts/fp-1/comments",
        "/resources",
        "/resources/res-1",
        "/resources/res-1/download-url?assetId=a-1",
    ]
    for path in private_paths:
        assert _req("get", path).status_code == 401, f"expected 401 anonymously on {path}"

    # Pending account gets 403 account_not_active
    for path in ("/forum/posts", "/resources"):
        r = _req("get", path, "u-pend")
        assert r.status_code == 403
        assert r.json()["error"]["message"] == "account_not_active"

    # Active & graduated accounts can read forum & resources
    for uid in ("u-active", "u-grad"):
        assert _req("get", "/forum/posts", uid).status_code == 200
        assert _req("get", "/resources", uid).status_code == 200

    # Announcements & Events stay public anonymously
    assert _req("get", "/announcements").status_code == 200
    assert _req("get", "/events").status_code == 200
