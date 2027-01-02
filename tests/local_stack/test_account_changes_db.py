"""Changing a role or status is logged, atomic, and never leaves the fellowship without an admin (real Postgres)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError

AT = "2027-01-02T09:00:00+00:00"


@pytest.fixture
def people(local_db):
    def add(role, status="active", **extra):
        return local_db.table("students").insert({
            "user_id": str(uuid4()), "role": role, "first_name": "Account", "last_name": "Test",
            "account_verified": status, **extra,
        }).execute().data[0]

    made = {"one": add("admin"), "two": add("admin"), "abel": add("student"), "grad": add("student", "graduated", graduated_ec_year=2018)}
    yield made
    local_db.table("students").delete().in_("id", [p["id"] for p in made.values()]).execute()


def change(db, actor, target, role=None, status=None, reason=None):
    return db.rpc("change_account", {"p_student_id": target["id"], "p_actor": actor["user_id"], "p_role": role,
                                     "p_status": status, "p_reason": reason, "p_at": AT}).execute().data


def now_is(db, target):
    row = db.table("students").select("role,account_verified").eq("id", target["id"]).single().execute().data
    return row["role"], row["account_verified"]


def test_a_change_is_made_and_logged_together(local_db, people):
    [log] = change(local_db, people["one"], people["abel"], role="qr-moderator", reason="Door team")
    assert now_is(local_db, people["abel"]) == ("qr-moderator", "active")
    assert (log["from_role"], log["to_role"], log["reason"], log["changed_by"]) == ("student", "qr-moderator", "Door team", people["one"]["user_id"])
    assert change(local_db, people["one"], people["abel"], role="qr-moderator") == []


def test_a_graduate_is_a_graduate_again_after_enabling(local_db, people):
    change(local_db, people["one"], people["grad"], status="disabled")
    assert now_is(local_db, people["grad"])[1] == "disabled"
    change(local_db, people["one"], people["grad"], status="enabled")
    assert now_is(local_db, people["grad"])[1] == "graduated"


def test_refusals_change_nothing(local_db, people):
    for target, args, error in [
        (people["one"], {"role": "student"}, "cannot_change_own_account"),
        (people["grad"], {"role": "admin"}, "role_needs_active_account"),
        (people["abel"], {"role": "king"}, "unknown_role"),
        ({"id": str(uuid4())}, {"status": "disabled"}, "student_not_found"),
    ]:
        with pytest.raises(APIError) as exc:
            change(local_db, people["one"], target, **args)
        assert error in exc.value.message
    with pytest.raises(APIError) as exc:
        change(local_db, people["abel"], people["two"], role="student")
    assert "insufficient_role" in exc.value.message
    assert now_is(local_db, people["one"]) == now_is(local_db, people["two"]) == ("admin", "active")


def test_two_admins_removing_each_other_at_once_leaves_one(local_db, people):
    one, two = people["one"], people["two"]
    for _ in range(5):
        def attempt(pair):
            try:
                change(local_db, *pair, role="student")
                return True
            except APIError as exc:
                assert "insufficient_role" in exc.message
                return False

        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(attempt, [(one, two), (two, one)])) == [False, True]
        local_db.table("students").update({"role": "admin"}).in_("id", [one["id"], two["id"]]).execute()
