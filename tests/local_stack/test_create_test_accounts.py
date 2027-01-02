"""scripts/create_test_accounts.py against the real auth server and students table."""
import os
import uuid
from datetime import date

import pytest
from supabase import create_client

from scripts.create_test_accounts import KEPT, create_accounts, plan_accounts


@pytest.fixture
def sb(local_db):
    return create_client(os.environ["LOCAL_SUPABASE_URL"], os.environ["LOCAL_SUPABASE_SERVICE_ROLE_KEY"])


@pytest.fixture
def accounts(sb):
    plan = plan_accounts(f"t{uuid.uuid4().hex[:10]}@example.com", 2, date(2027, 1, 2))
    yield plan
    for row in sb.table("students").select("user_id").in_("email", [a["email"] for a in plan]).execute().data:
        sb.table("students").delete().eq("user_id", row["user_id"]).execute()
        sb.auth.admin.delete_user(row["user_id"])


def _login(account, password):
    client = create_client(os.environ["LOCAL_SUPABASE_URL"], os.environ["LOCAL_SUPABASE_SERVICE_ROLE_KEY"])
    return client.auth.sign_in_with_password({"email": account["email"], "password": password}).session


def test_accounts_can_sign_in_and_a_second_run_restores_them(sb, accounts):
    create_accounts(sb, accounts)
    passwords = {a["email"]: a["password"] for a in accounts}
    assert len(set(passwords.values())) == len(accounts)

    rows = sb.table("students").select("email,role,account_verified,batch_year,member_id").in_("email", list(passwords)).execute().data
    assert sorted(r["role"] for r in rows) == ["admin", "course_manager", "qr-moderator", "student", "student"]
    assert {r["batch_year"] for r in rows if r["role"] == "student"} == {2019, 2018}
    assert all(r["account_verified"] == "active" and r["member_id"] for r in rows)
    student = accounts[-1]
    assert _login(student, passwords[student["email"]])

    sb.table("students").update({"role": "admin", "account_verified": "disabled"}).eq("email", student["email"]).execute()
    create_accounts(sb, accounts)
    assert {a["password"] for a in accounts} == {KEPT}
    row = sb.table("students").select("role,account_verified").eq("email", student["email"]).single().execute().data
    assert row == {"role": "student", "account_verified": "active"}
    assert _login(student, passwords[student["email"]])


@pytest.mark.parametrize("bad", ["nobody", "a+b@gmail.com", "@gmail.com", "a@gmail"])
def test_the_mailbox_must_be_a_plain_address(bad):
    with pytest.raises(ValueError):
        plan_accounts(bad, 2, date(2027, 1, 2))
