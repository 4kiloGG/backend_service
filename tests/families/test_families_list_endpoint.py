"""GET /families search is case-insensitive over code and name, and filters by apostle.

Seam 1: HTTP routes, the in-memory database and a signed-in admin.
"""

from __future__ import annotations

import pytest

FAMILIES = [
    {"id": "f-1", "code": "FX01", "name": "Foxes", "apostle_id": "ap-z", "active": True, "created_at": "2026-09-11T00:00:00+00:00"},
    {"id": "f-2", "code": "BR02", "name": "Bears", "apostle_id": None, "active": True, "created_at": "2026-09-11T00:00:00+00:00"},
]


@pytest.fixture
def admin(fake_db, login):
    fake_db("services.families.members", tables={"families": [dict(f) for f in FAMILIES]})
    return login("admin")


def codes(resp):
    assert resp.status_code == 200, resp.text
    return [f["code"] for f in resp.json()["items"]]


def test_families_endpoint_search_and_filter(admin):
    assert codes(admin.get("/families?search=BEA")) == ["BR02"]
    assert codes(admin.get("/families?apostle_id=ap-z")) == ["FX01"]
