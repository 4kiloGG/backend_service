"""Approving a family change request moves the student all or nothing (real Postgres)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from uuid import uuid4

import httpx
import pytest
from postgrest.exceptions import APIError

FUNCTION = "approve_family_change_request"


@pytest.fixture
def move(local_db):
    """A student in family A with a pending request; family B to move to."""
    made = {"students": [], "families": []}

    def family(name):
        row = local_db.table("families").insert({
            "code": f"T{uuid4().hex[:5].upper()}", "name": name, "active": True,
        }).execute().data[0]
        made["families"].append(row["id"])
        return row["id"]

    student = local_db.table("students").insert({
        "user_id": str(uuid4()), "role": "student", "department": "Move test",
        "batch_year": 2016, "account_verified": "active",
    }).execute().data[0]
    made["students"].append(student["id"])
    fam_a, fam_b = family("Move A"), family("Move B")
    local_db.table("family_members").insert({
        "family_id": fam_a, "student_id": student["id"], "role": "father", "assignment_source": "shuffle",
    }).execute()
    request = local_db.table("family_change_requests").insert({
        "student_id": student["id"], "current_family_id": fam_a, "reason": "Moved house", "status": "pending",
    }).execute().data[0]
    yield {"student": student["id"], "a": fam_a, "b": fam_b, "request": request["id"]}
    for sid in made["students"]:
        local_db.table("family_change_requests").delete().eq("student_id", sid).execute()
        local_db.table("family_members").delete().eq("student_id", sid).execute()
        local_db.table("students").delete().eq("id", sid).execute()
    for fid in made["families"]:
        local_db.table("families").delete().eq("id", fid).execute()


def approve(local_db, m, family_id):
    return local_db.rpc(FUNCTION, {
        "p_request_id": m["request"], "p_family_id": family_id, "p_admin_id": str(uuid4()),
        "p_note": "Welcome", "p_at": datetime(2026, 12, 24, 9, tzinfo=timezone.utc).isoformat(),
    }).execute()


def current_families(local_db, student_id):
    rows = local_db.table("family_members").select("family_id,role,assignment_source") \
        .eq("student_id", student_id).is_("left_at", "null").execute().data
    return rows


def request_status(local_db, request_id):
    return local_db.table("family_change_requests").select("status").eq("id", request_id).execute().data[0]["status"]


def test_approval_moves_the_student_and_approves_the_request(local_db, move):
    result = approve(local_db, move, move["b"])

    assert result.data[0]["status"] == "approved"
    assert result.data[0]["assigned_family_id"] == move["b"]
    assert current_families(local_db, move["student"]) == [
        {"family_id": move["b"], "role": "member", "assignment_source": "change_request"}
    ]
    assert request_status(local_db, move["request"]) == "approved"


def test_a_failure_after_leaving_undoes_the_whole_move(local_db, move):
    # A family that doesn't exist: joining fails after the old membership was ended.
    with pytest.raises(APIError) as exc:
        approve(local_db, move, str(uuid4()))
    assert exc.value.code == "23503"

    assert [r["family_id"] for r in current_families(local_db, move["student"])] == [move["a"]]
    assert request_status(local_db, move["request"]) == "pending"


def test_a_second_approval_is_refused_and_changes_nothing(local_db, move):
    approve(local_db, move, move["b"])
    with pytest.raises(APIError) as exc:
        approve(local_db, move, move["a"])
    assert "family_change_request_already_decided" in exc.value.message

    assert [r["family_id"] for r in current_families(local_db, move["student"])] == [move["b"]]


def test_anon_key_cannot_call_the_move_function(local_db):
    url, anon = os.environ["LOCAL_SUPABASE_URL"], os.environ.get("LOCAL_SUPABASE_ANON_KEY")
    if not anon:
        pytest.skip("set LOCAL_SUPABASE_ANON_KEY to check what the anon key can call")
    resp = httpx.post(
        f"{url}/rest/v1/rpc/{FUNCTION}",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}"},
        json={"p_request_id": str(uuid4()), "p_family_id": str(uuid4()), "p_admin_id": str(uuid4()),
              "p_note": None, "p_at": "2026-12-24T09:00:00+00:00"},
    )
    assert resp.status_code in (401, 403, 404), resp.text
