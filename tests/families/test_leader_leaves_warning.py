"""When a father or mother leaves a family, the admin is warned that the family loses that leader.

Seam 1: HTTP routes, the in-memory database and a signed-in user. The warning shows on the
request while it waits for a decision, and again in the approval reply.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

STAMP = "2026-09-11T00:00:00+00:00"


def member(mid, family_id, student_id, role, left_at=None):
    return {"id": mid, "family_id": family_id, "student_id": student_id, "role": role,
            "joined_at": STAMP, "left_at": left_at, "assignment_source": "shuffle"}


@pytest.fixture
def db(fake_db, clock):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))
    db = fake_db("services.families.change_requests", "services.families.leave", tables={
        "students": [
            {"id": "s-dad", "user_id": "u-dad", "first_name": "Dawit", "last_name": "Father", "account_verified": "active"},
            {"id": "s-mom", "user_id": "u-mom", "first_name": "Marta", "last_name": "Mother", "account_verified": "active"},
            {"id": "s-kid", "user_id": "u-kid", "first_name": "Kidus", "last_name": "Member", "account_verified": "active"},
            {"id": "s-old", "user_id": "u-old", "first_name": "Old", "last_name": "Father", "account_verified": "active"},
        ],
        "families": [
            {"id": "f-a", "code": "F01", "name": "Family A", "active": True},
            {"id": "f-b", "code": "F02", "name": "Family B", "active": True},
        ],
        "family_members": [
            member("m-dad", "f-a", "s-dad", "father"),
            member("m-mom", "f-a", "s-mom", "mother"),
            member("m-kid", "f-a", "s-kid", "member"),
            member("m-old", "f-a", "s-old", "father", left_at=STAMP),  # a father who already left
        ],
        "family_change_requests": [],
        "family_leave_requests": [],
    })
    db.unique("family_change_requests", "student_id", where=lambda r: r.get("status") == "pending")
    db.defaults("family_leave_requests", requested_at=STAMP, description=None, father_approved=False,
                mother_approved=False, admin_approved=False, resolved_at=None, cancelled_at=None)
    return db


def ask_to_change(login, user_id):
    r = login("student", user_id).post("/families/change-requests", json={"reason": "Changed campus"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def pending_change(login, req_id):
    items = login("admin", "u-admin").get("/families/change-requests", params={"status": "pending"}).json()["items"]
    return next(i for i in items if i["id"] == req_id)


def test_admin_sees_the_warning_before_approving_a_father_move(db, login):
    req_id = ask_to_change(login, "u-dad")

    item = pending_change(login, req_id)

    assert item["current_family_role"] == "father"
    assert item["warnings"] == ["family_left_without_father"]


def test_approving_a_mother_move_repeats_the_warning(db, login):
    req_id = ask_to_change(login, "u-mom")

    res = login("admin", "u-admin").post(
        f"/families/change-requests/{req_id}/decide", json={"decision": "approve", "assigned_family_id": "f-b"}
    )

    assert res.status_code == 200, res.text
    assert res.json()["warnings"] == ["family_left_without_mother"]
    assert res.json()["status"] == "approved"


def test_no_warning_when_another_father_stays(db, login):
    db.tables["family_members"].append(member("m-dad2", "f-a", "s-kid2", "father"))
    req_id = ask_to_change(login, "u-dad")

    assert pending_change(login, req_id)["warnings"] == []


def test_no_warning_for_an_ordinary_member(db, login):
    req_id = ask_to_change(login, "u-kid")

    item = pending_change(login, req_id)

    assert item["current_family_role"] == "member"
    assert item["warnings"] == []


def test_leave_request_from_a_father_warns_the_admin(db, login):
    r = login("student", "u-dad").post("/families/leave_requests", json={"description": "Moving away"})
    req_id = r.json()["request"]["id"]

    listed = login("admin", "u-admin").get("/families/leave_requests").json()["items"]
    decided = login("admin", "u-admin").post(
        f"/families/leave_requests/{req_id}/admin_decide", json={"admin_approved": True}
    )

    assert next(i for i in listed if i["id"] == req_id)["warnings"] == ["family_left_without_father"]
    assert decided.json()["request"]["warnings"] == ["family_left_without_father"]
