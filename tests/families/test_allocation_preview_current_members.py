"""Allocation preview counts only current family members (``left_at`` empty).

A student who left a family is unassigned again, a departed parent no longer
leads the family, and family sizes leave departed members out.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import pytest

STAMP = "2026-09-11T00:00:00+00:00"
LEFT = "2026-11-01T00:00:00+00:00"

FAMILY = "f0000000-0000-0000-0000-000000000001"
MUM = "a0000000-0000-0000-0000-000000000001"
OLD_DAD = "a0000000-0000-0000-0000-000000000002"
STAYING = "a0000000-0000-0000-0000-000000000003"
RETURNING = "a0000000-0000-0000-0000-000000000004"
NEW = "a0000000-0000-0000-0000-000000000005"


def member(student, role="member", left_at=None):
    return {"id": f"m-{student[-1]}", "family_id": FAMILY, "student_id": student, "role": role,
            "joined_at": STAMP, "left_at": left_at, "assignment_source": "allocation"}


@pytest.fixture
def admin(fake_db, login):
    fake_db("services.families.allocation", "services.families.core", tables={
        "students": [{"id": s} for s in (MUM, OLD_DAD, STAYING, RETURNING, NEW)],
        "families": [{"id": FAMILY, "code": "F01", "apostle_id": None, "active": True}],
        "family_members": [
            member(MUM, "mother"),
            member(OLD_DAD, "father", left_at=LEFT),
            member(STAYING),
            member(RETURNING, left_at=LEFT),
        ],
    })
    return login("admin")


def preview(admin, *freshmen):
    resp = admin.post("/families/allocation/preview", json={
        "freshmen_ids": list(freshmen), "allow_new_families": False, "replace_apostles": False, "seed": "s",
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_a_student_who_left_is_placed_again(admin):
    body = preview(admin, RETURNING, NEW)

    family = body["families_preview"][0]
    assert sorted(family["added_freshmen_ids"]) == sorted([RETURNING, NEW])
    assert not any("already assigned" in w for w in body["warnings"])


def test_sizes_and_parents_count_current_members_only(admin):
    family = preview(admin, NEW)["families_preview"][0]

    assert family["current_size_before"] == 2  # mother + staying member
    assert family["mother_id"] == MUM
    assert family["father_id"] is None
