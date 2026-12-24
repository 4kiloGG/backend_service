"""Course invitations accept only known Telegram results (real Postgres)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_an_unknown_telegram_status_is_refused(local_db):
    # Postgres checks the status rule before the foreign keys, so made-up ids are enough.
    with pytest.raises(APIError) as exc:
        local_db.table("course_registration_requests").insert({
            "run_id": str(uuid4()), "course_id": str(uuid4()), "student_id": str(uuid4()),
            "telegram_status": "bogus",
        }).execute()
    assert exc.value.code == "23514"
