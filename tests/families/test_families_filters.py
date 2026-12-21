"""GET /families filters by apostle and searches code and name.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import pytest

FAMILIES = [
    {"id": "f-1", "code": "F100", "name": "Falcons", "apostle_id": "ap-x", "active": True, "created_at": "2026-09-11T00:00:00+00:00"},
    {"id": "f-2", "code": "F200", "name": "Tigers", "apostle_id": None, "active": True, "created_at": "2026-09-11T00:00:00+00:00"},
]


@pytest.fixture
def admin(fake_db, login):
    fake_db("services.families.members", tables={"families": [dict(f) for f in FAMILIES]})
    return login("admin")


def codes(resp):
    assert resp.status_code == 200, resp.text
    return [f["code"] for f in resp.json()["items"]]


def test_list_families_filters_by_apostle_and_search(admin):
    assert codes(admin.get("/families", params={"apostle_id": "ap-x"})) == ["F100"]
    assert codes(admin.get("/families", params={"search": "tige"})) == ["F200"]
