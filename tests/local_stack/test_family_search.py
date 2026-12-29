"""Family search text is matched as text, never read as filter syntax (real PostgREST)."""

from __future__ import annotations

import pytest

import services.families.members as members

FAMILIES = [
    {"code": "SEAM3-F1", "name": "St. Mary, (North)", "active": True},
    {"code": "SEAM3-F2", "name": "Seam three hidden", "active": False},
    {"code": "SEAM3-F3", "name": 'Quote "and" back\\slash', "active": True},
]


@pytest.fixture
def families(local_db, monkeypatch):
    local_db.table("families").delete().like("code", "SEAM3-%").execute()
    local_db.table("families").insert(FAMILIES).execute()
    monkeypatch.setattr(members, "get_supabase_client", lambda: local_db)
    yield
    local_db.table("families").delete().like("code", "SEAM3-%").execute()


def search(login, text):
    resp = login("student").get("/families/", params={"search": text})
    assert resp.status_code == 200, resp.text
    return sorted(f["code"] for f in resp.json()["items"] if f["code"].startswith("SEAM3-"))


@pytest.mark.parametrize("text, expected", [
    ("Mary, (North)", ["SEAM3-F1"]),
    ("seam3-f1", ["SEAM3-F1"]),
    ('Quote "and"', ["SEAM3-F3"]),
    ("back\\slash", ["SEAM3-F3"]),
    ("seam3_f1", []),   # "_" is a character to match, not a wildcard
    ("100%", []),
])
def test_punctuation_is_searched_as_text(families, login, text, expected):
    assert search(login, text) == expected


def test_search_text_cannot_add_conditions(families, login):
    assert search(login, "zzz%,name.eq.Seam three hidden,code.eq.zzz") == []
