"""Real Postgres schema and constraints for graduation (Q27, Q28)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_graduation_columns_check_constraint_and_default_setting(local_db):
    settings = (
        local_db.table("fellowship_settings")
        .select("key,value")
        .eq("key", "program_length_years")
        .execute()
        .data
    )
    assert settings and int(settings[0]["value"]) == 5

    student = (
        local_db.table("students")
        .insert({
            "user_id": str(uuid4()),
            "role": "student",
            "department": "Grad test",
            "batch_year": 2015,
            "account_verified": "active",
        })
        .execute()
        .data[0]
    )
    sid = student["id"]
    try:
        # Invalid account_verified status rejected
        with pytest.raises(APIError) as exc:
            local_db.table("students").update({"account_verified": "alumni"}).eq("id", sid).execute()
        assert exc.value.code == "23514"

        # Invalid graduated_ec_year rejected
        with pytest.raises(APIError) as exc:
            local_db.table("students").update({"graduated_ec_year": 1800}).eq("id", sid).execute()
        assert exc.value.code == "23514"

        # Valid graduated state succeeds
        now_iso = datetime.now(timezone.utc).isoformat()
        updated = (
            local_db.table("students")
            .update({
                "account_verified": "graduated",
                "graduated_at": now_iso,
                "graduated_ec_year": 2019,
            })
            .eq("id", sid)
            .execute()
            .data[0]
        )
        assert updated["account_verified"] == "graduated"
        assert updated["graduated_ec_year"] == 2019
        assert updated["graduated_at"] is not None
    finally:
        local_db.table("students").delete().eq("id", sid).execute()
