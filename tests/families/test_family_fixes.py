"""Family placement and leave requests (ticket 15, review item R5).

Seam 1: HTTP routes, the in-memory database and a signed-in user. Students sign
in as u-<name>; their student id is s-<name>.
"""

from __future__ import annotations

import pytest

STAMP = "2026-09-11T00:00:00+00:00"
LEFT = "2026-11-01T00:00:00+00:00"

STUDENTS = [{"id": f"s-{n}", "user_id": f"u-{n}", "department": "medicine"} for n in
            ("new", "placed", "returning", "dad", "mum", "kid", "kid2", "other_dad", "other_kid")]


def member(id_, family, student, role="member", left_at=None):
    return {"id": id_, "family_id": family, "student_id": student, "role": role,
            "joined_at": STAMP, "left_at": left_at, "assignment_source": "manual"}


def request(id_, family, member_id, student, user, **answers):
    return {"id": id_, "family_id": family, "member_id": member_id, "student_id": student, "requested_by": user,
            "requested_at": STAMP, "description": None, "father_approved": False, "mother_approved": False,
            "admin_approved": False, "resolved_at": None, "cancelled_at": None, **answers}


@pytest.fixture
def db(fake_db):
    db = fake_db("services.families.members", "services.families.leave", tables={
        "students": [dict(s) for s in STUDENTS],
        "families": [
            {"id": "f-big", "code": "F1", "active": True},        # 3 members, all left
            {"id": "f-small", "code": "F2", "active": True},      # 1 current member
            {"id": "f-retired", "code": "F3", "active": False},   # empty but retired
            {"id": "f-other", "code": "F4", "active": True},
        ],
        "family_members": [
            member("m-1", "f-big", "s-x1", left_at=LEFT), member("m-2", "f-big", "s-x2", left_at=LEFT),
            member("m-3", "f-big", "s-returning", left_at=LEFT),
            member("m-placed", "f-small", "s-placed"),
            member("m-dad", "f-other", "s-dad", role="father"), member("m-mum", "f-other", "s-mum", role="mother"),
            member("m-kid", "f-other", "s-kid"), member("m-kid2", "f-other", "s-kid2"),
        ],
        "family_leave_requests": [
            request("r-kid", "f-other", "m-kid", "s-kid", "u-kid"),
            request("r-elsewhere", "f-small", "m-placed", "s-placed", "u-placed"),
        ],
    })
    db.defaults("family_members", joined_at=STAMP, left_at=None)
    db.defaults("family_leave_requests", requested_at=STAMP, description=None, father_approved=False,
                mother_approved=False, admin_approved=False, resolved_at=None, cancelled_at=None)
    return db


def assign(login, student_id):
    return login("admin").post("/families/assign_new_student", json={"student_id": student_id})


# Assigning a new student --------------------------------------------------------

def test_a_student_already_in_a_family_is_refused(db, login):
    resp = assign(login, "s-placed")
    assert resp.status_code == 409
    assert resp.json()["error"]["message"] == "already_in_family"


def test_sizes_count_current_members_and_retired_families_are_skipped(db, login):
    # f-big has only past members, so it is the smallest active family; f-retired is skipped.
    resp = assign(login, "s-new")
    assert resp.status_code == 200
    assert resp.json()["family_id"] == "f-big"


def test_a_student_who_left_can_be_placed_again(db, login):
    resp = assign(login, "s-returning")
    assert resp.status_code == 200
    current = [m for m in db.tables["family_members"] if m["student_id"] == "s-returning" and m["left_at"] is None]
    assert len(current) == 1


# Leaders see their family's requests (R5) -----------------------------------------

def ids(resp):
    assert resp.status_code == 200
    return sorted(r["id"] for r in resp.json()["items"])


@pytest.mark.parametrize("leader", ["u-dad", "u-mum"])
def test_a_leader_sees_the_requests_from_their_family(db, login, leader):
    assert ids(login("student", user_id=leader).get("/families/leave_requests")) == ["r-kid"]


def test_a_member_sees_only_their_own_requests(db, login):
    assert ids(login("student", user_id="u-kid2").get("/families/leave_requests")) == []
    assert ids(login("student", user_id="u-kid").get("/families/leave_requests")) == ["r-kid"]


def test_admins_see_every_request(db, login):
    assert ids(login("admin").get("/families/leave_requests")) == ["r-elsewhere", "r-kid"]


# Leaders' answers and the admin's decision ------------------------------------------

def leader_answers(login, leader, approve):
    resp = login("student", user_id=leader).post("/families/leave_requests/r-kid/leader_decide", json={"approve": approve})
    assert resp.status_code == 200
    return resp.json()["request"]


def test_an_answer_after_the_request_was_closed_is_refused(db, login, after_next_read):
    after_next_read("family_leave_requests", lambda: db.tables["family_leave_requests"][0].update(resolved_at=STAMP))
    resp = login("student", user_id="u-dad").post("/families/leave_requests/r-kid/leader_decide", json={"approve": True})
    assert resp.status_code == 400
    assert db.tables["family_leave_requests"][0]["father_approved"] is False


@pytest.mark.parametrize("user, role", [("u-dad", "father"), ("u-mum", "mother"), ("u-kid", "member")])
def test_my_family_says_which_role_the_person_has(db, login, monkeypatch, user, role):
    monkeypatch.setattr("services.families.core.get_supabase_client", lambda: db)
    assert login("student", user_id=user).get("/families/me").json()["my_role"] == role


def decide(login, approve):
    return login("admin").post("/families/leave_requests/r-kid/admin_decide", json={"admin_approved": approve})


def test_a_leader_answer_is_recorded_with_its_time(db, login):
    answered = leader_answers(login, "u-dad", False)
    assert answered["father_approved"] is False
    assert answered["father_answered_at"] is not None
    assert answered["mother_answered_at"] is None


def test_approving_over_a_leaders_no_is_recorded(db, login):
    leader_answers(login, "u-dad", False)
    leader_answers(login, "u-mum", True)
    resp = decide(login, True)
    assert resp.status_code == 200
    body = resp.json()["request"]
    assert body["overrode_leaders"] is True
    assert (body["father_approved"], body["mother_approved"]) == (False, True)
    assert db.tables["family_leave_requests"][0]["overrode_leaders"] is True
    kid = next(m for m in db.tables["family_members"] if m["id"] == "m-kid")
    assert kid["left_at"] is not None


@pytest.mark.parametrize("answers", [{}, {"u-dad": True, "u-mum": True}])
def test_approving_without_a_leaders_no_overrides_nobody(db, login, answers):
    for leader, approve in answers.items():
        leader_answers(login, leader, approve)
    assert decide(login, True).json()["request"]["overrode_leaders"] is False


def test_an_admin_no_closes_the_request_and_the_student_stays(db, login):
    resp = decide(login, False)
    assert resp.status_code == 200
    body = resp.json()["request"]
    assert body["resolved_at"] is not None and body["admin_approved"] is False
    kid = next(m for m in db.tables["family_members"] if m["id"] == "m-kid")
    assert kid["left_at"] is None
    # With the old request closed, the student may ask again.
    again = login("student", user_id="u-kid").post("/families/leave_requests", json={"description": "moving"})
    assert again.status_code == 200
