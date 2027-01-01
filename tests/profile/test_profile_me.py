import pytest
from fastapi.testclient import TestClient
from main import app

import routers.profile.router as profile_router_module  # type: ignore

class DummyProfileService:
    def __init__(self):
        self.rows = {}
    def get_profile(self, user_id: str):
        row = self.rows.get(user_id)
        if not row:
            return None, False
        complete = all(row.get(k) for k in ("phone","academic_year","department"))
        return row, complete
    def update_profile(self, user_id: str, updates: dict):
        row = self.rows.get(user_id)
        if row is None:
            row = {"id": 1, "user_id": user_id, "phone": None, "academic_year": None, "department": None, "role": "student"}
        row.update(updates)
        self.rows[user_id] = row
        complete = all(row.get(k) for k in ("phone","academic_year","department"))
        return row, complete

@pytest.fixture(autouse=True)
def dummy_profiles(monkeypatch):
    monkeypatch.setattr(profile_router_module, "service", DummyProfileService())
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda token: token)  # the token is the user id


client = TestClient(app)

def auth_header(uid="user-1"):
    return {"Authorization": f"Bearer {uid}"}

def test_get_profile_not_found():
    resp = client.get("/profile/me", headers=auth_header())
    assert resp.status_code == 404

def test_patch_creates_and_updates_incomplete_then_complete():
    # First update only phone -> incomplete
    r1 = client.patch("/profile/me", headers=auth_header(), json={"phone": "+251911111111"})
    assert r1.status_code == 200, r1.text
    j1 = r1.json()
    assert j1["profile"]["phone"] == "+251911111111"
    assert j1["profile_complete"] is False

    # Add academic_year
    r2 = client.patch("/profile/me", headers=auth_header(), json={"academic_year": "sophomore"})
    assert r2.status_code == 200
    assert r2.json()["profile_complete"] is False

    # Add department -> now complete
    r3 = client.patch("/profile/me", headers=auth_header(), json={"department": "Computer Science"})
    assert r3.status_code == 200
    assert r3.json()["profile_complete"] is True

    # GET should now show complete
    r4 = client.get("/profile/me", headers=auth_header())
    assert r4.status_code == 200
    assert r4.json()["profile_complete"] is True
