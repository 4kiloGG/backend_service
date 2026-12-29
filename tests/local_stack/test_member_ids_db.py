"""Real Postgres trigger, sequence, and immutability checks for member_id (Q31)."""

from __future__ import annotations

import re
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError

_RE_2016 = re.compile(r"^GG-2016-(\d{4,})$")


def test_member_id_trigger_immutability_and_format(local_db):
    created_ids = []
    try:
        # 1. Inserting active student with batch_year auto-assigns GG-2016-NNNN
        s1 = (
            local_db.table("students")
            .insert({
                "user_id": str(uuid4()),
                "role": "student",
                "department": "MemberID test",
                "batch_year": 2016,
                "account_verified": "active",
            })
            .execute()
            .data[0]
        )
        created_ids.append(s1["id"])
        m1 = _RE_2016.match(s1["member_id"] or "")
        assert m1 is not None, f"unexpected member_id: {s1['member_id']}"

        # 2. Pending student with batch_year stays NULL until activated
        s2 = (
            local_db.table("students")
            .insert({
                "user_id": str(uuid4()),
                "role": "student",
                "department": "MemberID test",
                "batch_year": 2016,
                "account_verified": "pending",
            })
            .execute()
            .data[0]
        )
        created_ids.append(s2["id"])
        assert s2["member_id"] is None

        s2_active = (
            local_db.table("students")
            .update({"account_verified": "active"})
            .eq("id", s2["id"])
            .execute()
            .data[0]
        )
        m2 = _RE_2016.match(s2_active["member_id"] or "")
        assert m2 is not None
        assert int(m2.group(1)) > int(m1.group(1))

        # 3. Updating batch_year (repeat) preserves member_id
        s1_repeat = (
            local_db.table("students")
            .update({"batch_year": 2017})
            .eq("id", s1["id"])
            .execute()
            .data[0]
        )
        assert s1_repeat["member_id"] == s1["member_id"]

        # 4. Changing an issued member_id is rejected by trigger
        with pytest.raises(APIError) as exc:
            local_db.table("students").update({"member_id": "GG-2017-9999"}).eq("id", s1["id"]).execute()
        assert exc.value.code == "23514"

        # 5. Invalid format is rejected by check constraint
        with pytest.raises(APIError) as exc:
            local_db.table("students").insert({
                "user_id": str(uuid4()),
                "role": "student",
                "department": "MemberID test",
                "batch_year": 2016,
                "account_verified": "pending",
                "member_id": "BAD-ID",
            }).execute()
        assert exc.value.code == "23514"
    finally:
        for sid in created_ids:
            local_db.table("students").delete().eq("id", sid).execute()
