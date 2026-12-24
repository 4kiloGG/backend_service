"""Real Postgres constraints for repeat_year_requests (seam 3)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_repeat_requests_constraints_and_partial_unique_index(local_db):
    student = (
        local_db.table("students")
        .insert({
            "user_id": str(uuid4()),
            "role": "student",
            "department": "Repeat test",
            "batch_year": 2016,
        })
        .execute()
        .data[0]
    )
    sid = student["id"]
    try:
        # Must increment by exactly 1
        with pytest.raises(APIError) as exc:
            local_db.table("repeat_year_requests").insert({
                "student_id": sid,
                "from_batch_year": 2016,
                "to_batch_year": 2018,
            }).execute()
        assert exc.value.code == "23514"

        # Invalid status rejected
        with pytest.raises(APIError) as exc:
            local_db.table("repeat_year_requests").insert({
                "student_id": sid,
                "from_batch_year": 2016,
                "to_batch_year": 2017,
                "status": "bogus",
            }).execute()
        assert exc.value.code == "23514"

        # First pending row succeeds
        first = (
            local_db.table("repeat_year_requests")
            .insert({"student_id": sid, "from_batch_year": 2016, "to_batch_year": 2017})
            .execute()
            .data[0]
        )

        # Second pending row blocked by partial unique index
        with pytest.raises(APIError) as exc:
            local_db.table("repeat_year_requests").insert({
                "student_id": sid,
                "from_batch_year": 2016,
                "to_batch_year": 2017,
            }).execute()
        assert exc.value.code == "23505"

        # After cancelling first, a new pending request is allowed
        local_db.table("repeat_year_requests").update({"status": "cancelled"}).eq("id", first["id"]).execute()
        local_db.table("repeat_year_requests").insert({
            "student_id": sid,
            "from_batch_year": 2016,
            "to_batch_year": 2017,
        }).execute()

        # Cascade delete removes requests
        local_db.table("students").delete().eq("id", sid).execute()
        left = local_db.table("repeat_year_requests").select("id").eq("student_id", sid).execute().data
        assert left == []
    finally:
        local_db.table("students").delete().eq("id", sid).execute()
