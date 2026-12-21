import pytest
from fastapi.testclient import TestClient
from main import app
from core.config import get_settings
from core.supabase.client import get_supabase_client
import os

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

@pytest.fixture(scope="module", autouse=True)
def seed_students():
    sb = get_supabase_client()
    users = [
    {"id": "00000000-0000-0000-0000-000000000001", "user_id": "11111111-0000-0000-0000-000000000001", "role": "student", "first_name": "Stu", "last_name": "Dent"},
    {"id": "00000000-0000-0000-0000-000000000002", "user_id": "11111111-0000-0000-0000-000000000002", "role": "admin", "first_name": "Ad", "last_name": "Min"},
    ]
    for u in users:
        sb.table("students").upsert({**u}).execute()

# Helper to forge bearer (bypass real JWT decode by monkeypatching extract_user_id if needed)

@pytest.fixture(autouse=True)
def patch_jwt(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        mapping = {
            "tok-student": "00000000-0000-0000-0000-000000000001",
            "tok-admin": "00000000-0000-0000-0000-000000000002",
        }
        return mapping[token]
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    yield

@pytest.mark.parametrize("token,status", [
    ("tok-student", 403),
    ("tok-admin", 200),
])
def test_create_announcement_authz(token, status):
    res = client.post(
        "/announcements/",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "AuthZ Test", "body": "Body"}
    )
    assert res.status_code == status, res.text


def test_disable_flag_allows_any_role(monkeypatch):
    monkeypatch.setenv("ENABLE_AUTHZ", "false")
    # Reload settings cache bypass (simple approach: clear lru_cache)
    from core import config as cfg
    cfg.get_settings.cache_clear()  # type: ignore
    res = client.post(
        "/announcements/",
        headers={"Authorization": "Bearer tok-student"},
        json={"title": "AuthZ Flag Off", "body": "Body"}
    )
    assert res.status_code in (200, 201), res.text
    # restore flag
    monkeypatch.setenv("ENABLE_AUTHZ", "true")
    cfg.get_settings.cache_clear()  # type: ignore
