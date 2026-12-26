"""Q33: Family change requests (change or request a family with a reason; admin approves & assigns)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from postgrest.exceptions import APIError


@pytest.fixture
def fcr_db(fake_db, clock):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))
    db = fake_db(
        "services.families.change_requests",
        "services.families.core",
        tables={
            "students": [
                {
                    "id": "s-1",
                    "user_id": "u-1",
                    "member_id": "GG-2016-0001",
                    "first_name": "Abel",
                    "last_name": "One",
                    "account_verified": "active",
                },
                {
                    "id": "s-unassigned",
                    "user_id": "u-unassigned",
                    "member_id": "GG-2019-0001",
                    "first_name": "New",
                    "last_name": "Student",
                    "account_verified": "active",
                },
                {
                    "id": "s-grad",
                    "user_id": "u-grad",
                    "member_id": "GG-2014-0001",
                    "first_name": "Grad",
                    "last_name": "Past",
                    "account_verified": "graduated",
                },
            ],
            "families": [
                {"id": "fam-a", "code": "F01", "name": "Family A", "active": True, "created_at": "2026-01-01T00:00:00+00:00"},
                {"id": "fam-b", "code": "F02", "name": "Family B", "active": True, "created_at": "2026-01-01T00:00:00+00:00"},
                {"id": "fam-old", "code": "F99", "name": "Retired", "active": False, "created_at": "2024-01-01T00:00:00+00:00"},
            ],
            "family_members": [
                {
                    "id": "fm-1",
                    "family_id": "fam-a",
                    "student_id": "s-1",
                    "role": "member",
                    "joined_at": "2026-01-02T00:00:00+00:00",
                    "left_at": None,
                    "assignment_source": "shuffle",
                }
            ],
            "family_change_requests": [],
        },
    )
    db.unique(
        "family_change_requests",
        "student_id",
        where=lambda r: r.get("status") == "pending",
    )
    return db


def test_create_list_cancel_and_graduated_refused(fcr_db, login):
    # Graduated refused
    assert login("student", "u-grad").post("/families/change-requests", json={"reason": "Move"}).status_code == 403

    stu = login("student", "u-1")
    created = stu.post("/families/change-requests", json={"reason": "Schedule conflict"})
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["current_family_id"] == "fam-a"
    assert body["current_family_code"] == "F01"
    assert body["member_id"] == "GG-2016-0001"
    assert body["status"] == "pending"
    req_id = body["id"]

    # Duplicate pending refused
    assert stu.post("/families/change-requests", json={"reason": "Again"}).status_code == 409

    # Another student cannot cancel
    assert login("student", "u-unassigned").post(f"/families/change-requests/{req_id}/cancel").status_code == 403

    # Owner cancels
    stu = login("student", "u-1")
    cancelled = stu.post(f"/families/change-requests/{req_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_unassigned_student_gets_family_on_approval(fcr_db, login):
    stu = login("student", "u-unassigned")
    assert stu.get("/families/me").json()["family"] is None
    req_id = stu.post("/families/change-requests", json={"reason": "Need a family"}).json()["id"]

    admin = login("admin", "u-admin")
    res = admin.post(
        f"/families/change-requests/{req_id}/decide",
        json={"decision": "approve", "assigned_family_id": "fam-b", "note": "Welcome"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "approved"
    assert res.json()["assigned_family_code"] == "F02"

    # Immediately reflected in /families/me
    me = login("student", "u-unassigned").get("/families/me")
    assert me.status_code == 200
    assert me.json()["family"]["id"] == "fam-b"


def test_reject_and_approve_change_moves_membership_immediately(fcr_db, login):
    req1 = login("student", "u-1").post("/families/change-requests", json={"reason": "First"}).json()["id"]

    # Non-admin refused
    assert login("student", "u-1").get("/families/change-requests").status_code == 403
    assert login("student", "u-1").post(
        f"/families/change-requests/{req1}/decide",
        json={"decision": "reject"},
    ).status_code == 403

    admin = login("admin", "u-admin")
    # Reject leaves membership untouched
    rej = admin.post(
        f"/families/change-requests/{req1}/decide",
        json={"decision": "reject", "note": "Try next term"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    assert fcr_db.tables["family_members"][0]["left_at"] is None

    # Student can submit a new request after rejection
    req2 = login("student", "u-1").post("/families/change-requests", json={"reason": "Second"}).json()["id"]

    admin = login("admin", "u-admin")
    # Validations
    assert admin.post(f"/families/change-requests/{req2}/decide", json={"decision": "approve"}).status_code == 400
    assert admin.post(
        f"/families/change-requests/{req2}/decide",
        json={"decision": "approve", "assigned_family_id": "fam-old"},
    ).status_code == 400
    assert admin.post(
        f"/families/change-requests/{req2}/decide",
        json={"decision": "approve", "assigned_family_id": "fam-a"},
    ).status_code == 400

    # Approve and move to Family B
    app_resp = admin.post(
        f"/families/change-requests/{req2}/decide",
        json={"decision": "approve", "assigned_family_id": "fam-b", "note": "Approved"},
    )
    assert app_resp.status_code == 200, app_resp.text
    assert app_resp.json()["assigned_family_id"] == "fam-b"

    # Old membership ended, new membership active with assignment_source='change_request'
    mems = fcr_db.tables["family_members"]
    old_mem = next(m for m in mems if m["family_id"] == "fam-a")
    new_mem = next(m for m in mems if m["family_id"] == "fam-b")
    assert old_mem["left_at"] is not None
    assert new_mem["left_at"] is None
    assert new_mem["assignment_source"] == "change_request"

    # /families/me returns Family B immediately
    me = login("student", "u-1").get("/families/me")
    assert me.status_code == 200
    assert me.json()["family"]["id"] == "fam-b"
    assert [m["student_id"] for m in me.json()["members"]] == ["s-1"]


def _pending_request(fcr_db, login):
    created = login("student", "u-1").post("/families/change-requests", json={"reason": "Moved house"})
    assert created.status_code == 200, created.text
    return created.json()["id"]


def test_a_move_that_fails_halfway_leaves_the_student_in_their_old_family(fcr_db, login):
    req_id = _pending_request(fcr_db, login)
    # Make joining the new family fail after the old membership would have ended.
    fcr_db.unique("family_members", "student_id", where=lambda r: r.get("family_id") == "fam-b")
    fcr_db.tables["family_members"].append({
        "id": "fm-blocker", "family_id": "fam-b", "student_id": "s-1", "role": "member",
        "joined_at": "2025-01-01T00:00:00+00:00", "left_at": "2025-06-01T00:00:00+00:00",
        "assignment_source": "shuffle",
    })

    admin = login("admin", "u-admin")
    try:
        res = admin.post(f"/families/change-requests/{req_id}/decide",
                         json={"decision": "approve", "assigned_family_id": "fam-b"})
        assert res.status_code != 200
    except APIError:
        pass

    current = [m for m in fcr_db.tables["family_members"] if m["student_id"] == "s-1" and m["left_at"] is None]
    assert [m["family_id"] for m in current] == ["fam-a"]
    request = next(r for r in fcr_db.tables["family_change_requests"] if r["id"] == req_id)
    assert request["status"] == "pending"


def test_a_request_decided_by_another_admin_meanwhile_is_refused(fcr_db, login):
    req_id = _pending_request(fcr_db, login)

    def already_decided(db, params):
        raise APIError({"message": "family_change_request_already_decided", "code": "P0001",
                        "hint": None, "details": None})

    fcr_db.function("approve_family_change_request", already_decided)
    res = login("admin", "u-admin").post(f"/families/change-requests/{req_id}/decide",
                                         json={"decision": "approve", "assigned_family_id": "fam-b"})
    assert res.status_code == 409
    assert "family_change_request_already_decided" in res.text


@pytest.mark.parametrize("path,user,body", [
    ("decide", ("admin", "u-admin"), {"decision": "reject"}),
    ("cancel", ("student", "u-1"), None),
])
def test_a_request_decided_meanwhile_is_not_overwritten(fcr_db, login, after_next_read, path, user, body):
    req_id = login("student", "u-1").post("/families/change-requests", json={"reason": "Move"}).json()["id"]
    row = fcr_db.tables["family_change_requests"][0]
    after_next_read("family_change_requests", lambda: row.update(status="approved"))

    resp = login(*user).post(f"/families/change-requests/{req_id}/{path}", json=body)

    assert resp.status_code == 409, resp.text
    assert row["status"] == "approved"
