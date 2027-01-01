"""The pass mark is limited to 0-100 in the database (migration 20261224000015)."""

from __future__ import annotations

import uuid

import pytest
from postgrest.exceptions import APIError


@pytest.mark.parametrize("mark", [101, -1])
def test_a_pass_mark_outside_0_to_100_is_refused(local_db, mark):
    with pytest.raises(APIError) as exc:
        local_db.table("course_week_quizzes").insert(
            {"week_id": str(uuid.uuid4()), "title": "t", "passing_score": mark}
        ).execute()
    assert exc.value.code == "23514"
