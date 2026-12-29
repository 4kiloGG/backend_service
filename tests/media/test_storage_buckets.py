"""Storage buckets get created when missing, and storage failures read as server errors."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import routers.media.media_router as media_router
import routers.profile.router as profile_router
import services.media as media
import services.profile.profile_service as profile_service_module
from main import app

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 16


class FakeBucketAPI:
    def __init__(self):
        self.calls = []
        self.fail = False

    def upload(self, **kwargs):
        if self.fail:
            raise RuntimeError("Bucket not found")
        return {"Key": kwargs.get("path")}


class FakeStorage:
    def __init__(self, existing=()):
        self.buckets = list(existing)
        self.created = []
        self.list_error = None
        self.bucket_api = FakeBucketAPI()

    def list_buckets(self):
        if self.list_error:
            raise self.list_error
        return [type("B", (), {"name": n, "id": n})() for n in self.buckets]

    def create_bucket(self, bucket_id, name=None, options=None):
        self.created.append((bucket_id, options))
        self.buckets.append(bucket_id)

    def from_(self, _bucket):
        return self.bucket_api


class FakeClient:
    def __init__(self, storage):
        self.storage = storage


@pytest.fixture
def storage(monkeypatch):
    fake = FakeStorage()
    monkeypatch.setattr(media, "get_supabase_client", lambda: FakeClient(fake))
    monkeypatch.setattr(media, "_ensured_buckets", set())
    return fake


def test_a_missing_bucket_is_created_public(storage):
    media.ensure_bucket("media")
    assert storage.created == [("media", {"public": True})]


def test_an_existing_bucket_is_left_alone(storage):
    storage.buckets.append("media")
    media.ensure_bucket("media")
    assert storage.created == []


def test_a_failure_is_not_remembered(storage):
    storage.list_error = RuntimeError("storage down")
    media.ensure_bucket("media")
    storage.list_error = None
    media.ensure_bucket("media")
    assert storage.created == [("media", {"public": True})]


def test_media_upload_storage_failure_is_502(storage, monkeypatch, login):
    storage.buckets.append("media")
    storage.bucket_api.fail = True
    monkeypatch.setattr(media_router, "get_supabase_client", lambda: FakeClient(storage))
    resp = login("admin").post("/media/upload", params={"entity": "announcement"}, files={"file": ("a.png", PNG, "image/png")})
    assert resp.status_code == 502
    assert resp.json()["error"]["message"] == "storage_unavailable"


def test_profile_photo_storage_failure_is_502(storage, monkeypatch):
    storage.buckets.append("profile-images")
    storage.bucket_api.fail = True
    monkeypatch.setattr(profile_router, "extract_user_id", lambda token: "u-1")
    # A real service on the fake storage (another test module replaces the router's service).
    monkeypatch.setattr(profile_service_module, "get_supabase_client", lambda: FakeClient(storage))
    monkeypatch.setattr(profile_router, "service", profile_service_module.ProfileService())
    resp = TestClient(app).post("/profile/me/photo", headers={"Authorization": "Bearer t"}, files={"file": ("a.png", PNG, "image/png")})
    assert resp.status_code == 502
    assert resp.json()["error"]["message"] == "storage_unavailable"
