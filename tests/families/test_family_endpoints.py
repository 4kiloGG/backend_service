"""Family shuffle and placement routes.

The role check and placing a new student run on the in-memory database (seam 1).
The leader-candidates → preview → commit flow still needs a live Supabase: the
allocation commit is being moved into one database transaction (issue #27),
which will give it a local-stack test.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from core.supabase.client import get_supabase_client
from main import app

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"
STUDENT_USER_ID = "bbbbbbbb-0000-0000-0000-00000000stud"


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


# Live Supabase only ---------------------------------------------------------------

@pytest.fixture
def live_seed(monkeypatch):
    sb = get_supabase_client()
    rows = [
        {"id": str(uuid.uuid4()), "user_id": ADMIN_USER_ID, "role": "admin", "department": "cs", "academic_year": "Y1"},
        {"id": str(uuid.uuid4()), "user_id": STUDENT_USER_ID, "role": "student", "department": "cs", "academic_year": "Y1"},
    ]
    for _ in range(4):
        rows.append({"id": str(uuid.uuid4()), "user_id": str(uuid.uuid4()), "role": "student", "department": "math", "academic_year": "Y2"})
    sb.table("students").upsert(rows).execute()

    from utils import jwt as jwt_module
    monkeypatch.setattr(jwt_module, "extract_user_id", lambda token: ADMIN_USER_ID if token == "tok-admin" else STUDENT_USER_ID)
    return sb


# Needs a live Supabase: CI skips it with -m "not live_supabase".
@pytest.mark.live_supabase
def test_leader_candidates_and_commit_flow(live_seed):
    client = TestClient(app)
    admin = {"Authorization": "Bearer tok-admin"}
    ids = [r["id"] for r in (live_seed.table("students").select("id").limit(4).execute().data or [])]
    mothers, fathers = ids[:2], ids[2:4]

    cr = client.post("/families/leader_candidates", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": []}, headers=admin)
    assert cr.status_code == 200, cr.text
    pr = client.post("/families/shuffle/preview", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx"}, headers=admin)
    assert pr.status_code == 200, pr.text
    cm = client.post("/families/shuffle/commit", json={"mother_ids": mothers, "father_ids": fathers, "apostle_ids": [], "seed": "seedx", "accepted_preview_hash": pr.json()["hash"]}, headers=admin)
    assert cm.status_code == 200, cm.text
    me = client.get("/families/me", headers=admin)
    assert me.status_code == 200
