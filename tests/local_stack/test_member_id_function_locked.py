"""The member ID generator is for the server only: the public anon key must not be able to call it."""

import os

import httpx
import pytest


def test_anon_key_cannot_call_next_member_id(local_db):
    url, anon = os.environ["LOCAL_SUPABASE_URL"], os.environ.get("LOCAL_SUPABASE_ANON_KEY")
    if not anon:
        pytest.skip("set LOCAL_SUPABASE_ANON_KEY to check what the anon key can call")
    resp = httpx.post(
        f"{url}/rest/v1/rpc/next_member_id",
        headers={"apikey": anon, "Authorization": f"Bearer {anon}"},
        json={"p_batch_year": 2016},
    )
    assert resp.status_code in (401, 403, 404), resp.text
