"""Allocation preview validation and warnings for duplicate/already-assigned freshmen (seam 1)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from services.families import allocation

ADMIN_USER_ID = "aaaaaaaa-0000-0000-0000-00000000admn"


@pytest.fixture
def warning_db(fake_db, monkeypatch):
    db = fake_db(
        allocation,
        "services.families.core",
        tables={
            "students": [
                {"id": "mother", "user_id": "u-mother", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "father", "user_id": "u-father", "role": "student", "department": "math", "academic_year": "Y2"},
                {"id": "f0", "user_id": "u-f0", "role": "student", "department": "cs", "academic_year": "Y1"},
                {"id": "f1", "user_id": "u-f1", "role": "student", "department": "cs", "academic_year": "Y1"},
                {"id": "f2", "user_id": "u-f2", "role": "student", "department": "cs", "academic_year": "Y1"},
            ],
            "families": [{"id": "fam-warn", "code": "FWARN", "apostle_id": None, "active": True}],
            "family_members": [
                {"id": "m-mother", "family_id": "fam-warn", "student_id": "mother", "role": "mother", "left_at": None, "assignment_source": "allocation"},
                {"id": "m-f0", "family_id": "fam-warn", "student_id": "f0", "role": "member", "left_at": None, "assignment_source": "allocation"},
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
                    "run_id": "run-warn",
                    "families_created": families_created,
                    "freshmen_assigned": freshmen_assigned,
                }
            )
        )

    monkeypatch.setattr(db, "rpc", fake_rpc, raising=False)
    return db, calls


def test_duplicate_freshmen_ids_are_rejected(warning_db, login, clock):
    _, calls = warning_db
    client = login("admin", ADMIN_USER_ID)
    req_body = {
        "freshmen_ids": ["f1", "f1", "f2"],
        "mother_ids": ["mother"],
        "father_ids": ["father"],
        "apostle_ids": [],
        "allow_new_families": True,
        "replace_apostles": False,
        "seed": "warn-seed",
    }

    resp = client.post("/families/allocation/preview", json=req_body)
    assert resp.status_code == 422, resp.text
    assert "duplicate ids in list" in resp.text
    assert calls == []


def test_preview_warns_for_already_assigned_freshmen(warning_db, login, clock):
    _, calls = warning_db
    client = login("admin", ADMIN_USER_ID)
    req_body = {
        "freshmen_ids": ["f1", "f2", "f0"],
        "mother_ids": ["mother"],
        "father_ids": ["father"],
        "apostle_ids": [],
        "allow_new_families": True,
        "replace_apostles": False,
        "seed": "warn-seed",
    }

    preview_resp = client.post("/families/allocation/preview", json=req_body)
    assert preview_resp.status_code == 200, preview_resp.text
    preview = preview_resp.json()
    assert any("already assigned" in w for w in preview["warnings"])

    commit_resp = client.post(
        "/families/allocation/commit",
        json={**req_body, "accepted_preview_hash": preview["hash"]},
    )
    assert commit_resp.status_code == 200, commit_resp.text
    assert commit_resp.json()["freshmen_assigned"] == 2
    assert len(calls) == 1
    _, params = calls[0]
    assigned = [sid for f in params["p_families"] for sid in f.get("added_freshmen_ids", [])]
    assert sorted(assigned) == ["f1", "f2"]
    assert "f0" not in assigned
