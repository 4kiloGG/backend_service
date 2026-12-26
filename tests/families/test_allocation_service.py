"""Family allocation preview and commit routes (seam 1: in-memory DB).

Real PostgreSQL atomicity for ``commit_family_allocation`` is covered in
``tests/local_stack/test_family_allocation_db.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from services.families import allocation

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"
FRESHMEN_IDS = ["f-1", "f-2", "f-3", "f-4"]


@pytest.fixture
def allocation_db(fake_db, monkeypatch):
    students = [
        {"id": sid, "user_id": f"u-{sid}", "role": "student", "department": "cs", "academic_year": "Y1"}
        for sid in FRESHMEN_IDS
    ]
    for i in range(2):
        students.append({"id": f"mother{i}", "user_id": f"u-mother{i}", "role": "student", "department": "math", "academic_year": "Y2"})
        students.append({"id": f"father{i}", "user_id": f"u-father{i}", "role": "student", "department": "math", "academic_year": "Y2"})

    db = fake_db(
        allocation,
        "services.families.core",
        tables={
            "students": students,
            "families": [{"id": "f-01", "code": "F01", "apostle_id": None, "active": True}],
            "family_members": [
                {"id": "m-0", "family_id": "f-01", "student_id": "mother0", "role": "mother", "left_at": None, "assignment_source": "allocation"}
            ],
        },
    )
    calls = []

    def fake_rpc(name, params):
        calls.append((name, params))
        families_created = sum(1 for f in params["p_families"] if f.get("new_family"))
        freshmen_assigned = sum(len(f.get("added_freshmen_ids", [])) for f in params["p_families"])
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={
                    "run_id": "run-1",
                    "families_created": families_created,
                    "freshmen_assigned": freshmen_assigned,
                }
            )
        )

    monkeypatch.setattr(db, "rpc", fake_rpc, raising=False)
    return db, calls


def test_allocation_preview_and_commit(allocation_db, login, clock):
    _, calls = allocation_db
    client = login("admin", ADMIN_USER_ID)
    req_body = {
        "freshmen_ids": FRESHMEN_IDS,
        "mother_ids": ["mother0", "mother1"],
        "father_ids": ["father0", "father1"],
        "apostle_ids": [],
        "allow_new_families": True,
        "seed": "seedx",
        "replace_apostles": False,
    }

    preview_resp = client.post("/families/allocation/preview", json=req_body)
    assert preview_resp.status_code == 200, preview_resp.text
    preview = preview_resp.json()
    assert preview["families_preview"], "should produce preview families"

    commit_resp = client.post(
        "/families/allocation/commit",
        json={**req_body, "accepted_preview_hash": preview["hash"]},
    )
    assert commit_resp.status_code == 200, commit_resp.text
    result = commit_resp.json()
    assert result["freshmen_assigned"] >= len(FRESHMEN_IDS)
    assert len(calls) == 1
    name, params = calls[0]
    assert name == "commit_family_allocation"
    assigned = [sid for f in params["p_families"] for sid in f.get("added_freshmen_ids", [])]
    assert sorted(assigned) == sorted(FRESHMEN_IDS)


def test_allocation_hash_mismatch_raises(allocation_db, login):
    _, calls = allocation_db
    client = login("admin", ADMIN_USER_ID)
    req_body = {
        "freshmen_ids": FRESHMEN_IDS[:2],
        "mother_ids": ["mother0"],
        "father_ids": ["father0"],
        "apostle_ids": [],
        "allow_new_families": True,
        "seed": "seedz",
        "replace_apostles": False,
        "accepted_preview_hash": "bogus",
    }

    resp = client.post("/families/allocation/commit", json=req_body)
    assert resp.status_code == 400
    assert calls == []
