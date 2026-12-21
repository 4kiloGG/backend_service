"""GET /students?unassigned_only=true leaves out students who are in a family now.

A student who left their family (``left_at`` set) is unassigned again.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import services.students as students_module

ASSIGNED = "11111111-0000-0000-0000-000000000001"
FREE = "22222222-0000-0000-0000-000000000002"
LEFT = "33333333-0000-0000-0000-000000000003"


def test_unassigned_only_filters_assigned_students(fake_db, login):
    fake_db(students_module, tables={
        "students": [
            {"id": ASSIGNED, "first_name": "In", "last_name": "Family", "department": "cs", "academic_year": "Y1"},
            {"id": FREE, "first_name": "No", "last_name": "Family", "department": "cs", "academic_year": "Y1"},
        ],
        "family_members": [{"family_id": "fam-1", "student_id": ASSIGNED, "role": "member", "left_at": None}],
    })

    res = login("admin").get("/students/", params={"unassigned_only": "true", "limit": 50})

    assert res.status_code == 200, res.text
    assert [s["id"] for s in res.json()["items"]] == [FREE]


def test_a_student_who_left_their_family_counts_as_unassigned(fake_db, login):
    fake_db(students_module, tables={
        "students": [
            {"id": ASSIGNED, "first_name": "In", "last_name": "Family", "department": "cs", "academic_year": "Y1"},
            {"id": LEFT, "first_name": "Left", "last_name": "Family", "department": "cs", "academic_year": "Y1"},
        ],
        "family_members": [
            {"family_id": "fam-1", "student_id": ASSIGNED, "role": "member", "left_at": None},
            {"family_id": "fam-1", "student_id": LEFT, "role": "member", "left_at": "2026-11-01T00:00:00+00:00"},
        ],
    })

    res = login("admin").get("/students/", params={"unassigned_only": "true", "limit": 50})

    assert res.status_code == 200, res.text
    assert [s["id"] for s in res.json()["items"]] == [LEFT]
