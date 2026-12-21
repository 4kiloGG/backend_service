"""A member asks to leave their family; an admin approves it, or the member cancels it.

Seam 1: HTTP routes, the in-memory database and a signed-in user. The student
signs in as u-kid; their student id is s-kid.
"""

from __future__ import annotations

import pytest

STAMP = "2026-09-11T00:00:00+00:00"


@pytest.fixture
def db(fake_db):
    db = fake_db("services.families.leave", tables={
        "students": [{"id": "s-kid", "user_id": "u-kid", "department": "cs"}],
        "families": [{"id": "f-1", "code": "LV01", "active": True}],
        "family_members": [{"id": "m-kid", "family_id": "f-1", "student_id": "s-kid", "role": "member",
                            "joined_at": STAMP, "left_at": None, "assignment_source": "post_shuffle"}],
        "family_leave_requests": [],
    })
    db.defaults("family_leave_requests", requested_at=STAMP, description=None, father_approved=False,
                mother_approved=False, admin_approved=False, resolved_at=None, cancelled_at=None)
    return db


def ask_to_leave(login, description):
    r = login("student", "u-kid").post("/families/leave_requests", json={"description": description})
    assert r.status_code == 200, r.text
    return r.json()["request"]["id"]


def test_leave_request_flow_admin_override(db, login):
    req_id = ask_to_leave(login, "Need to pause")

    d = login("admin").post(f"/families/leave_requests/{req_id}/admin_decide", json={"admin_approved": True})

    assert d.status_code == 200, d.text
    decided = d.json()["request"]
    assert decided["admin_approved"] is True
    assert decided["resolved_at"] is not None
    assert db.tables["family_members"][0]["left_at"] is not None


def test_leave_request_cancel(db, login):
    req_id = ask_to_leave(login, "Testing cancel")

    c = login("student", "u-kid").post(f"/families/leave_requests/{req_id}/cancel")

    assert c.status_code == 200, c.text
    assert db.tables["family_leave_requests"][0]["cancelled_at"] is not None
    assert db.tables["family_members"][0]["left_at"] is None
