"""Family shuffle and placement routes (seam 1: in-memory database)."""

from __future__ import annotations

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"


def test_preview_requires_admin(login):
    r = login("student").post("/families/shuffle/preview", json={"mother_ids": [], "father_ids": [], "apostle_ids": []})

    assert r.status_code == 403


def test_assign_new_student(fake_db, login):
    db = fake_db("services.families.members", tables={
        "students": [{"id": "s-new", "user_id": "u-new", "department": "physics"}],
        "families": [{"id": "f-1", "code": "F1", "active": True}],
        "family_members": [],
    })

    r = login("admin").post("/families/assign_new_student", json={"student_id": "s-new"})

    assert r.status_code == 200, r.text
    assert [(m["family_id"], m["student_id"]) for m in db.tables["family_members"]] == [("f-1", "s-new")]


def test_leader_candidates_and_commit_flow(fake_db, login):
    mothers = ["s-m1", "s-m2"]
    fathers = ["s-f1", "s-f2"]
    db = fake_db(
        "services.families.leaders",
        "services.families.shuffle",
        "services.families.utils",
        "services.families.core",
        "services.families.members",
        tables={
            "students": [
                {"id": "s-admin", "user_id": ADMIN_USER_ID, "role": "admin", "department": "cs", "academic_year": "Y1"},
                {"id": "s-m1", "user_id": "u-m1", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "s-m2", "user_id": "u-m2", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "s-f1", "user_id": "u-f1", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "s-f2", "user_id": "u-f2", "role": "student", "department": "math", "academic_year": "Y2"},
            ],
            "families": [],
            "family_members": [],
            "family_shuffle_runs": [],
            "apostles": [],
            "leader_candidate_submissions": [],
        },
    )
    db.defaults("families", active=True)
    db.defaults("family_members", left_at=None, assignment_source="shuffle")

    client = login("admin", ADMIN_USER_ID)
    cr = client.post("/families/leader_candidates", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": []})
    assert cr.status_code == 200, cr.text
    pr = client.post("/families/shuffle/preview", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx"})
    assert pr.status_code == 200, pr.text
    cm = client.post(
        "/families/shuffle/commit",
        json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx", "accepted_preview_hash": pr.json()["hash"]},
    )
    assert cm.status_code == 200, cm.text
    assert db.tables["families"]
    assert db.tables["family_members"]
    me = client.get("/families/me")
    assert me.status_code == 200, me.text
