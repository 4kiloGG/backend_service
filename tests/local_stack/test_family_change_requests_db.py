"""Real Postgres constraints for family_change_requests and assignment_source='change_request' (Q33)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_family_change_requests_db_constraints(local_db):
    sid = None
    fid = None
    try:
        student = local_db.table("students").insert({
            "user_id": str(uuid4()),
            "role": "student",
            "department": "FCR test",
            "batch_year": 2016,
            "account_verified": "active",
        }).execute().data[0]
        sid = student["id"]

        family = local_db.table("families").insert({
            "code": f"T{uuid4().hex[:5].upper()}",
            "name": "FCR Family",
            "active": True,
        }).execute().data[0]
        fid = family["id"]

        # assignment_source='change_request' is allowed
        local_db.table("family_members").insert({
            "family_id": fid,
            "student_id": sid,
            "role": "member",
            "assignment_source": "change_request",
        }).execute()

        # Invalid status rejected
        with pytest.raises(APIError) as exc:
            local_db.table("family_change_requests").insert({
                "student_id": sid,
                "reason": "Need change",
                "status": "invalid",
            }).execute()
        assert exc.value.code == "23514"

        # First pending request succeeds
        r1 = local_db.table("family_change_requests").insert({
            "student_id": sid,
            "current_family_id": fid,
            "reason": "Schedule conflict",
            "status": "pending",
        }).execute().data[0]

        # Second pending request blocked by partial unique index
        with pytest.raises(APIError) as exc:
            local_db.table("family_change_requests").insert({
                "student_id": sid,
                "reason": "Duplicate",
                "status": "pending",
            }).execute()
        assert exc.value.code == "23505"

        # After cancelling, a new pending request is allowed
        local_db.table("family_change_requests").update({"status": "cancelled"}).eq("id", r1["id"]).execute()
        local_db.table("family_change_requests").insert({
            "student_id": sid,
            "reason": "Retry",
            "status": "pending",
        }).execute()
    finally:
        if sid:
            local_db.table("students").delete().eq("id", sid).execute()
        if fid:
            local_db.table("families").delete().eq("id", fid).execute()
