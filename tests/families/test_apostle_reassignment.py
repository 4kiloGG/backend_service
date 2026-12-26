"""Apostle reassignment across existing families (seam 1)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from services.families import allocation

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"


@pytest.fixture
def apostle_db(fake_db, monkeypatch):
    db = fake_db(
        allocation,
        "services.families.core",
        tables={
            "students": [
                {"id": "mother", "user_id": "u-mother", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "father", "user_id": "u-father", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "apostle1", "user_id": "u-ap1", "role": "student", "department": "math", "academic_year": "Y3"},
                {"id": "apostle2", "user_id": "u-ap2", "role": "student", "department": "math", "academic_year": "Y3"},
            ],
            "families": [
                {"id": "fam-a", "code": "FA1", "apostle_id": None, "active": True},
                {"id": "fam-b", "code": "FB1", "apostle_id": None, "active": True},
            ],
            "family_members": [
                {"id": "m-a-m", "family_id": "fam-a", "student_id": "mother", "role": "mother", "left_at": None, "assignment_source": "allocation"},
                {"id": "m-a-f", "family_id": "fam-a", "student_id": "father", "role": "father", "left_at": None, "assignment_source": "allocation"},
                {"id": "m-b-m", "family_id": "fam-b", "student_id": "mother", "role": "mother", "left_at": None, "assignment_source": "allocation"},
                {"id": "m-b-f", "family_id": "fam-b", "student_id": "father", "role": "father", "left_at": None, "assignment_source": "allocation"},
            ],
        },
    )
    calls = []

    def fake_rpc(name, params):
        calls.append((name, params))
        return SimpleNamespace(
            execute=lambda: SimpleNamespace(
                data={"run_id": "run-ap", "families_created": 0, "freshmen_assigned": 0}
            )
        )

    monkeypatch.setattr(db, "rpc", fake_rpc, raising=False)
    return db, calls


def test_apostle_reassignment_updates_existing_families(apostle_db, login, clock):
    _, calls = apostle_db
    client = login("admin", ADMIN_USER_ID)
    req_body = {
        "freshmen_ids": [],
        "mother_ids": ["mother"],
        "father_ids": ["father"],
        "apostle_ids": ["apostle1", "apostle2"],
        "allow_new_families": False,
        "replace_apostles": True,
        "seed": "apostle-seed",
    }

    preview_resp = client.post("/families/allocation/preview", json=req_body)
    assert preview_resp.status_code == 200, preview_resp.text
    preview = preview_resp.json()

    commit_resp = client.post(
        "/families/allocation/commit",
        json={**req_body, "accepted_preview_hash": preview["hash"]},
    )
    assert commit_resp.status_code == 200, commit_resp.text
    assert len(calls) == 1
    name, params = calls[0]
    assert name == "commit_family_allocation"
    assert params["p_apostle_ids"] == ["apostle1", "apostle2"]
    assert len(params["p_families"]) == 2
    assert all(f["apostle_id"] in {"apostle1", "apostle2"} for f in params["p_families"])
