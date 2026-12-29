"""POST /media/upload stores an image under its entity's folder; other file types are refused.

Seam 1: HTTP routes, a signed-in admin and a stand-in for Supabase Storage.
"""

from __future__ import annotations

import io

import pytest

import routers.media.media_router as media_router
import services.media as media


class FakeBucket:
    def __init__(self):
        self.uploads = []

    def upload(self, path, file, file_options=None):
        self.uploads.append((path, file, file_options))
        return {"Key": path}


@pytest.fixture
def bucket(monkeypatch):
    fake = FakeBucket()

    class FakeClient:
        class storage:  # noqa: N801 - mimics the client attribute
            @staticmethod
            def from_(_bucket):
                return fake

    monkeypatch.setattr(media_router, "get_supabase_client", lambda: FakeClient())
    monkeypatch.setattr(media, "_ensured_buckets", {"media"})
    return fake


@pytest.fixture
def admin(login):
    return login("admin")


def test_media_upload_jpeg(admin, bucket):
    files = {"file": ("test.jpg", io.BytesIO(b"\xff\xd8\xff\xd9"), "image/jpeg")}

    r = admin.post("/media/upload", params={"entity": "announcement"}, files=files)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["path"].startswith("announcements/")
    assert body["content_type"] == "image/jpeg"
    assert [path for path, *_ in bucket.uploads] == [body["path"]]


def test_media_upload_invalid_type(admin, bucket):
    files = {"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")}

    r = admin.post("/media/upload", params={"entity": "announcement"}, files=files)

    assert r.status_code == 400
    assert r.json()["error"]["message"] == "unsupported_media_type"
    assert bucket.uploads == []
