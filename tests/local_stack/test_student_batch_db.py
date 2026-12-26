"""Real Postgres constraints for students.batch_year, joined_on, and student_batch_history (seam 3)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_student_batch_history_constraints_and_cascade(local_db):
    student = (
        local_db.table("students")
        .insert({
            "user_id": str(uuid4()),
            "role": "student",
            "department": "Batch test",
            "batch_year": 2017,
            "joined_on": "2024-09-12",
        })
        .execute()
        .data[0]
    )
    sid = student["id"]
    try:
        # Invalid reason rejected by check constraint
        with pytest.raises(APIError) as exc:
            local_db.table("student_batch_history").insert({
                "student_id": sid,
                "to_batch_year": 2017,
                "reason": "bogus_reason",
            }).execute()
        assert exc.value.code == "23514"

        # Invalid batch_year bounds rejected by check constraint
        with pytest.raises(APIError) as exc:
            local_db.table("student_batch_history").insert({
                "student_id": sid,
                "to_batch_year": 1800,
                "reason": "initial",
            }).execute()
        assert exc.value.code == "23514"

        # Valid history row inserted
        created = (
            local_db.table("student_batch_history")
            .insert({
                "student_id": sid,
                "from_batch_year": 2016,
                "to_batch_year": 2017,
                "joined_on": "2024-09-12",
                "reason": "admin_correction",
                "note": "Test entry",
            })
            .execute()
            .data[0]
        )
        assert created["student_id"] == sid

        # Deleting the student cascades to history
        local_db.table("students").delete().eq("id", sid).execute()
        remaining = local_db.table("student_batch_history").select("id").eq("student_id", sid).execute().data
        assert remaining == []
    finally:
        local_db.table("students").delete().eq("id", sid).execute()
