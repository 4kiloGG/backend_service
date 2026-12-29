"""GET /admin/stats: the five dashboard figures, counted by the database."""

from __future__ import annotations

import pytest

import services.admin.stats as stats_module

NOW = "2026-12-20T09:00:00+00:00"


@pytest.fixture
def db(fake_db, clock):
    def student(i, status, role="student"):
        return {"id": f"s-{i}", "user_id": f"u-{i}", "role": role, "account_verified": status}

    return fake_db(
        stats_module,
        tables={
            "students": [
                student(1, "pending"), student(2, "pending"),
                student(3, "active"), student(4, "active"), student(5, "active"),
                student(6, "active", role="admin"), student(7, "rejected"),
            ],
            "blog_posts": [
                {"id": "b1", "status": "draft", "deleted_at": None},
                {"id": "b2", "status": "draft", "deleted_at": "2026-12-01T00:00:00+00:00"},
                {"id": "b3", "status": "published", "deleted_at": None},
            ],
            "events": [
                {"id": "e-past", "starts_at": "2026-12-19T09:00:00+00:00"},
                {"id": "e-now", "starts_at": NOW},
                {"id": "e-soon", "starts_at": "2026-12-26T08:00:00+00:00"},
                {"id": "e-late", "starts_at": "2026-12-28T09:00:00+00:00"},
            ],
            "family_leave_requests": [
                {"id": "l1", "resolved_at": None, "cancelled_at": None},
                {"id": "l2", "resolved_at": NOW, "cancelled_at": None},
                {"id": "l3", "resolved_at": None, "cancelled_at": NOW},
            ],
        },
    )


def test_admin_gets_the_five_figures(db, login):
    resp = login("admin").get("/admin/stats")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "pending_approvals": 2,
        "draft_blog_posts": 1,
        "events_next_7_days": 2,
        "active_students": 3,
        "family_leave_requests_waiting": 1,
    }


@pytest.mark.parametrize("role", ["student", "course_manager", "qr-moderator"])
def test_only_admins_see_the_figures(db, login, role):
    assert login(role).get("/admin/stats").status_code == 403
