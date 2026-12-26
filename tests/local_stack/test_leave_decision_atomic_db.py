"""Deciding a family leave request closes it and ends the membership, all or nothing (real Postgres)."""

from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest
from postgrest.exceptions import APIError

FUNCTION = "decide_family_leave_request"
AT = "2026-12-25T09:00:00+00:00"


@pytest.fixture
def leave(local_db):
    """A student in a family with an open leave request."""
    student = local_db.table("students").insert({
        "user_id": str(uuid4()), "role": "student", "department": "Leave test",
        "batch_year": 2016, "account_verified": "active",
    }).execute().data[0]
    family = local_db.table("families").insert({
        "code": f"T{uuid4().hex[:5].upper()}", "name": "Leave test", "active": True,
    }).execute().data[0]
    member = local_db.table("family_members").insert({
        "family_id": family["id"], "student_id": student["id"], "role": "member", "assignment_source": "shuffle",
    }).execute().data[0]
    request = local_db.table("family_leave_requests").insert({
        "family_id": family["id"], "member_id": member["id"], "student_id": student["id"],
        "requested_by": student["user_id"], "description": "Moved away",
    }).execute().data[0]
    yield {"member": member["id"], "request": request["id"]}
    local_db.table("family_leave_requests").delete().eq("student_id", student["id"]).execute()
    local_db.table("family_members").delete().eq("student_id", student["id"]).execute()
    local_db.table("students").delete().eq("id", student["id"]).execute()
    local_db.table("families").delete().eq("id", family["id"]).execute()


def decide(local_db, leave, approved, father=None, mother=None, at=AT):
    return local_db.rpc(FUNCTION, {"p_request_id": leave["request"], "p_approved": approved,
                                   "p_father": father, "p_mother": mother, "p_at": at}).execute().data[0]


def left_at(local_db, leave):
    return local_db.table("family_members").select("left_at").eq("id", leave["member"]).execute().data[0]["left_at"]


def test_approval_closes_the_request_and_ends_the_membership(local_db, leave):
    row = decide(local_db, leave, True)
    assert (row["admin_approved"], row["overrode_leaders"]) == (True, False)
    assert row["resolved_at"] and row["father_answered_at"] is None
    assert left_at(local_db, leave)


def test_approving_over_a_leaders_no_is_recorded(local_db, leave):
    row = decide(local_db, leave, True, father=False, mother=True)
    assert (row["father_approved"], row["mother_approved"], row["overrode_leaders"]) == (False, True, True)
    assert row["father_answered_at"] and row["mother_answered_at"]


def test_a_refusal_closes_the_request_and_keeps_the_student(local_db, leave):
    row = decide(local_db, leave, False, father=False)
    assert row["resolved_at"] and (row["admin_approved"], row["overrode_leaders"]) == (False, False)
    assert left_at(local_db, leave) is None


def test_a_closed_request_cannot_be_decided_again(local_db, leave):
    decide(local_db, leave, False)
    with pytest.raises(APIError) as exc:
        decide(local_db, leave, True)
    assert "family_leave_request_closed" in exc.value.message
    assert left_at(local_db, leave) is None


def test_anon_key_cannot_call_it(local_db, leave):
    anon = os.environ.get("LOCAL_SUPABASE_ANON_KEY")
    if not anon:
        pytest.skip("set LOCAL_SUPABASE_ANON_KEY to check what the anon key can call")
    resp = httpx.post(
        f"{os.environ['LOCAL_SUPABASE_URL']}/rest/v1/rpc/{FUNCTION}",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}"},
        json={"p_request_id": leave["request"], "p_approved": True, "p_father": None, "p_mother": None, "p_at": AT},
    )
    assert resp.status_code in (401, 403, 404), resp.text
    assert left_at(local_db, leave) is None
