"""The tables are reached only through the backend: the project's public key opens none of them,
signed in or not (migration 20261224000016)."""

from __future__ import annotations

import os
import uuid

import httpx
import pytest


@pytest.fixture
def rest(local_db):  # local_db skips the test when there is no local stack
    url, anon = os.environ["LOCAL_SUPABASE_URL"], os.environ.get("LOCAL_SUPABASE_ANON_KEY")
    if not anon:
        pytest.skip("set LOCAL_SUPABASE_ANON_KEY to check what the public key can reach")

    def call(method, path, token=None, **kwargs):
        return httpx.request(method, f"{url}{path}", headers={"apikey": anon, "Authorization": f"Bearer {token or anon}"}, **kwargs)

    return call


@pytest.fixture
def student(local_db, rest):
    """A signed-in student: (auth user id, access token)."""
    email, password = f"{uuid.uuid4().hex}@example.com", uuid.uuid4().hex
    uid = local_db.auth.admin.create_user({"email": email, "password": password, "email_confirm": True}).user.id
    try:
        local_db.table("students").insert({"user_id": uid, "email": email, "role": "student", "account_verified": "pending"}).execute()
        token = rest("POST", "/auth/v1/token?grant_type=password", json={"email": email, "password": password}).json()["access_token"]
        yield uid, token
    finally:
        local_db.table("students").delete().eq("user_id", uid).execute()
        local_db.auth.admin.delete_user(uid)


def test_a_student_cannot_change_their_own_role_or_status_directly(local_db, rest, student):
    uid, token = student
    resp = rest("PATCH", f"/rest/v1/students?user_id=eq.{uid}", token, json={"role": "admin", "account_verified": "active"})
    row = local_db.table("students").select("role,account_verified").eq("user_id", uid).single().execute().data
    assert row == {"role": "student", "account_verified": "pending"}
    assert resp.status_code in (401, 403), resp.text


@pytest.mark.parametrize("table", ["students", "attendance", "families", "family_members", "family_leave_requests", "resources"])
def test_no_table_can_be_read_directly(rest, student, table):
    for token in (None, student[1]):
        assert rest("GET", f"/rest/v1/{table}?select=*&limit=1", token).status_code in (401, 403)
