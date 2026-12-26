"""Families and their members are only readable after signing in."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

FAMILY = {"id": "f-1", "code": "F01", "name": "St. Mary", "created_at": "2026-09-11T00:00:00+00:00", "active": True, "apostle_id": None}
MEMBER = {"id": "m-1", "family_id": "f-1", "student_id": "s-1", "role": "member", "joined_at": "2026-09-11T00:00:00+00:00",
          "left_at": None, "assignment_source": "manual"}
PATHS = ["/families/", "/families/f-1", "/families/f-1/members"]


@pytest.fixture(autouse=True)
def db(fake_db):
    return fake_db("services.families.members", tables={
        "families": [dict(FAMILY)], "family_members": [dict(MEMBER)],
        "students": [{"id": "s-1", "first_name": "Abebe", "last_name": "Kebede"}],
    })


@pytest.mark.parametrize("path", PATHS)
def test_anonymous_is_401(path):
    from main import app

    resp = TestClient(app).get(path)
    assert resp.status_code == 401


@pytest.mark.parametrize("path", PATHS)
def test_signed_in_student_reads(login, path):
    resp = login("student").get(path)
    assert resp.status_code == 200


def test_members_carry_names(login):
    items = login("student").get("/families/f-1/members").json()["items"]
    assert items[0]["student_full_name"] == "Abebe Kebede"
