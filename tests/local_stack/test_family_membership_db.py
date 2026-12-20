"""A student can rejoin a family they left, but holds one current place in it (migration 20261222000001)."""

from __future__ import annotations

import pytest
from postgrest.exceptions import APIError

CODE = "SEAM3-FAM"


@pytest.fixture
def family(local_db):
    students = local_db.table("students").select("id").limit(1).execute().data
    if not students:
        pytest.skip("the local database has no students (run scripts/seed_demo_users.py)")
    local_db.table("families").delete().eq("code", CODE).execute()
    fam = local_db.table("families").insert({"code": CODE, "name": "Seam three"}).execute().data[0]
    yield local_db, fam["id"], students[0]["id"]
    local_db.table("families").delete().eq("code", CODE).execute()


def join(db, family_id, student_id, left_at=None):
    row = {"family_id": family_id, "student_id": student_id, "role": "member",
           "assignment_source": "post_shuffle", "left_at": left_at}
    return db.table("family_members").insert(row).execute().data[0]


def test_a_student_who_left_can_rejoin(family):
    db, family_id, student_id = family
    join(db, family_id, student_id, left_at="2026-11-01T00:00:00+00:00")
    assert join(db, family_id, student_id)["left_at"] is None


def test_two_current_places_in_one_family_are_refused(family):
    db, family_id, student_id = family
    join(db, family_id, student_id)
    with pytest.raises(APIError) as caught:
        join(db, family_id, student_id)
    assert caught.value.code == "23505"
