"""GET /students?unassigned_only=true leaves out students who are in a family.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import services.students as students_module

ASSIGNED = "11111111-0000-0000-0000-000000000001"
FREE = "22222222-0000-0000-0000-000000000002"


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
