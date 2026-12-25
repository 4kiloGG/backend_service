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


# Search, filters and pages over more students than one page holds ------------


def sid(n):
    return f"00000000-0000-0000-0000-{n:012d}"


def many(n, **special):
    """``n`` students; ``special`` maps ``s<number>`` to fields that replace the defaults."""
    return [{"id": sid(i), "first_name": "Student", "last_name": f"No{i:05d}", "department": "cs",
             "academic_year": "Y1", "account_verified": "active", **special.get(f"s{i}", {})} for i in range(1, n + 1)]


def pages(client, **params):
    """Every page of the list, following ``next_cursor``."""
    seen, cursor = [], None
    for _ in range(50):
        body = client.get("/students/", params={**params, **({"cursor": cursor} if cursor else {})}).json()
        seen.append([item["id"] for item in body["items"]])
        cursor = body["next_cursor"]
        if not cursor:
            return seen
    raise AssertionError("the list never ended")


def test_search_finds_a_student_beyond_the_first_page(fake_db, login):
    fake_db(students_module, tables={"students": many(120, s110={"first_name": "Marta"}), "family_members": []})

    res = login("admin").get("/students/", params={"search": "marta", "limit": 50})

    assert [s["id"] for s in res.json()["items"]] == [sid(110)]
    assert res.json()["next_cursor"] is None


def test_paging_shows_every_student_exactly_once(fake_db, login):
    fake_db(students_module, tables={"students": many(25), "family_members": []})

    assert pages(login("admin"), limit=10) == [
        [sid(i) for i in range(1, 11)], [sid(i) for i in range(11, 21)], [sid(i) for i in range(21, 26)]]


def test_unassigned_only_fills_its_pages_past_assigned_students(fake_db, login):
    fake_db(students_module, tables={
        "students": many(60),
        "family_members": [{"family_id": "f", "student_id": sid(i), "role": "member", "left_at": None} for i in range(1, 51)],
    })

    assert pages(login("admin"), unassigned_only="true", limit=5) == [
        [sid(i) for i in range(51, 56)], [sid(i) for i in range(56, 61)]]


def test_a_full_size_page_and_the_unassigned_check_pass_1000_rows(fake_db, login, row_cap):
    fake_db(students_module, tables={
        "students": many(1203),
        "family_members": [{"id": sid(i), "family_id": "f", "student_id": sid(i), "role": "member", "left_at": None}
                           for i in range(1, 1202)],
    })
    admin = login("admin")

    assert [len(page) for page in pages(admin, limit=1000)] == [1000, 203]
    assert pages(admin, unassigned_only="true", limit=50) == [[sid(1202), sid(1203)]]
