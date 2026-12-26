"""GET /families filters by apostle and searches code and name, ignoring case.

Seam 1: HTTP routes, the in-memory database and a signed-in admin. Search text
with commas and LIKE characters is checked against real Postgres in
tests/local_stack/test_family_search.py.
"""

from __future__ import annotations

import pytest

STAMP = "2026-09-11T00:00:00+00:00"
FAMILIES = [
    {"id": "f-1", "code": "FX01", "name": "Foxes", "apostle_id": "ap-z", "active": True, "created_at": STAMP},
    {"id": "f-2", "code": "BR02", "name": "Bears", "apostle_id": None, "active": True, "created_at": STAMP},
    {"id": "f-3", "code": "TG03", "name": "Tigers", "apostle_id": None, "active": True, "created_at": STAMP},
]


@pytest.fixture
def admin(fake_db, login):
    fake_db("services.families.members", tables={"families": [dict(f) for f in FAMILIES]})
    return login("admin")


def codes(resp):
    assert resp.status_code == 200, resp.text
    return [f["code"] for f in resp.json()["items"]]


def test_filter_by_apostle(admin):
    assert codes(admin.get("/families", params={"apostle_id": "ap-z"})) == ["FX01"]


@pytest.mark.parametrize("search,expected", [("tige", ["TG03"]), ("BEA", ["BR02"]), ("br0", ["BR02"])])
def test_search_matches_code_or_name_ignoring_case(admin, search, expected):
    assert codes(admin.get("/families", params={"search": search})) == expected
