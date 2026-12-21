import io, os
import pytest
from fastapi.testclient import TestClient
from main import app
from core.supabase.client import get_supabase_client

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

client = TestClient(app)

@pytest.fixture(autouse=True)
def patch_auth(monkeypatch):
    from utils import jwt as jwt_module
    def fake_extract(token: str):
        return "99999999-0000-0000-0000-000000000999"
    monkeypatch.setattr(jwt_module, "extract_user_id", fake_extract)
    # seed admin profile
    sb = get_supabase_client()
    try:
        sb.table("students").upsert({
            "id": "99999999-0000-0000-0000-000000000999",
            "user_id": "aaaaaaaa-0000-0000-0000-000000000999",
            "role": "admin",
            "first_name": "Admin",
            "last_name": "User",
            "email": "admin@example.com"
        }).execute()
    except Exception:
        pass
    yield

def _auth():
    return {"Authorization": "Bearer test-token"}

def test_media_upload_jpeg(monkeypatch):
    # Mock storage upload to avoid real network call
    sb = get_supabase_client()
    original_from = sb.storage.from_
    class FakeBucket:
        def upload(self, path, data, file_options=None):
            return {"Key": path}
    class FakeStorage:
        def from_(self, bucket):
            return FakeBucket()
    sb.storage.from_ = FakeStorage().from_  # type: ignore

    file_bytes = b"\xff\xd8\xff\xd9"  # minimal JPEG markers
    files = {"file": ("test.jpg", io.BytesIO(file_bytes), "image/jpeg")}
    r = client.post("/media/upload", data={"entity": "announcement"}, files=files, headers=_auth())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["path"].startswith("announcements/")
    assert body["content_type"] == "image/jpeg"
    sb.storage.from_ = original_from  # restore


def test_media_upload_invalid_type():
    files = {"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")}
    r = client.post("/media/upload", data={"entity": "announcement"}, files=files, headers=_auth())
    assert r.status_code == 400
    assert r.json()["error"]["message"] == "unsupported_media_type"
