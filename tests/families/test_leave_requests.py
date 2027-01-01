"""A member asks to leave their family; an admin approves it, or the member cancels it.

Seam 1: HTTP routes, the in-memory database and a signed-in user. The student
signs in as u-kid; their student id is s-kid.
"""

from __future__ import annotations

import pytest
from postgrest.exceptions import APIError

from tests.fakes.supabase import FakeQuery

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


def test_the_list_says_who_asks_and_which_family(db, login):
    db.tables["students"][0].update(first_name="Abel", last_name="Tadesse", member_id="GG-2017-0015")
    ask_to_leave(login, "Need to pause")

    [item] = login("admin").get("/families/leave_requests").json()["items"]

    assert (item["student_name"], item["student_member_id"], item["family_name"]) == ("Abel Tadesse", "GG-2017-0015", "LV01")


def test_leave_request_cancel(db, login):
    req_id = ask_to_leave(login, "Testing cancel")

    c = login("student", "u-kid").post(f"/families/leave_requests/{req_id}/cancel")

    assert c.status_code == 200, c.text
    assert db.tables["family_leave_requests"][0]["cancelled_at"] is not None
    assert db.tables["family_members"][0]["left_at"] is None


def test_an_approval_that_fails_halfway_changes_nothing(db, login, monkeypatch):
    req_id = ask_to_leave(login, "Moving away")
    real_execute = FakeQuery.execute

    def failing(self):
        if self._table == "family_members" and self._op == "update":
            raise APIError({"message": "connection lost", "code": "08006", "hint": None, "details": None})
        return real_execute(self)

    monkeypatch.setattr(FakeQuery, "execute", failing)
    try:
        assert login("admin").post(f"/families/leave_requests/{req_id}/admin_decide",
                                   json={"admin_approved": True}).status_code != 200
    except APIError:
        pass

    [request] = db.tables["family_leave_requests"]
    assert (request["resolved_at"], request["admin_approved"]) == (None, False)
    assert db.tables["family_members"][0]["left_at"] is None


def test_a_request_closed_by_someone_else_meanwhile_is_refused(db, login):
    req_id = ask_to_leave(login, "Moving away")

    def closed(_db, _params):
        raise APIError({"message": "family_leave_request_closed", "code": "P0001", "hint": None, "details": None})

    db.function("decide_family_leave_request", closed)
    res = login("admin").post(f"/families/leave_requests/{req_id}/admin_decide", json={"admin_approved": True})

    assert res.status_code == 400
    assert "request already closed" in res.text


def test_a_request_approved_meanwhile_cannot_be_cancelled(db, login, after_next_read):
    req_id = ask_to_leave(login, "Changed my mind")
    row = db.tables["family_leave_requests"][0]
    after_next_read("family_leave_requests", lambda: row.update(admin_approved=True, resolved_at=STAMP))

    resp = login("student", "u-kid").post(f"/families/leave_requests/{req_id}/cancel")

    assert resp.status_code == 400, resp.text
    assert row["cancelled_at"] is None
