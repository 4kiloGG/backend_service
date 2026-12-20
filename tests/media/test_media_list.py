from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from routers.media import media_router


class FakeBucket:
    """In-memory stand-in for a Supabase storage bucket."""

    def __init__(self, folders, failing=None):
        self.folders = folders
        self.failing = set(failing or [])
        self.calls = []

    def list(self, path=None, options=None):
        options = options or {}
        self.calls.append((path, options))
        if path in self.failing:
            raise RuntimeError("storage unavailable")
        entries = sorted(self.folders.get(path, []), key=lambda e: e.get("name", ""))
        offset = options.get("offset", 0)
        # Supabase caps a single list call at 1,000 entries.
        limit = min(options.get("limit", 100), 1000)
        return entries[offset:offset + limit]


class FakeStorage:
    def __init__(self, bucket):
        self.bucket = bucket

    def from_(self, name):
        return self.bucket


class FakeSupabase:
    def __init__(self, bucket):
        self.storage = FakeStorage(bucket)


def _file(name):
    return {"name": name, "id": f"id-{name}", "metadata": {"mimetype": "image/jpeg", "size": 10}}


def _folder(name):
    return {"name": name}


def _wire(monkeypatch, bucket):
    sb = FakeSupabase(bucket)
    monkeypatch.setattr(media_router, "get_supabase_client", lambda: sb)
    monkeypatch.setattr(media_router, "ensure_media_bucket", lambda: None)
    monkeypatch.setattr(
        media_router,
        "get_settings",
        lambda: SimpleNamespace(media_bucket="media", supabase_url="https://example.supabase.co"),
    )
    return sb


def test_collect_media_pages_past_thousand_files(monkeypatch):
    bucket = FakeBucket({"announcements": [_file(f"f{i:04d}.jpg") for i in range(1001)]})
    sb = _wire(monkeypatch, bucket)

    items = []
    media_router._collect_media(sb, "media", "announcements", items)

    assert len(items) == 1001
    assert len({i.path for i in items}) == 1001
    offsets = [opts.get("offset", 0) for path, opts in bucket.calls if path == "announcements"]
    assert offsets == [0, 1000]


def test_collect_media_pages_past_thousand_subfolders(monkeypatch):
    folders = {"announcements": [_folder(f"dir{i:04d}") for i in range(1001)]}
    for i in range(1001):
        folders[f"announcements/dir{i:04d}"] = [_file("img.jpg")]
    bucket = FakeBucket(folders)
    sb = _wire(monkeypatch, bucket)

    items = []
    media_router._collect_media(sb, "media", "announcements", items)

    assert len(items) == 1001
    assert len({i.path for i in items}) == 1001


def test_list_media_paginates_whole_folder(monkeypatch):
    bucket = FakeBucket({"announcements": [_file(f"f{i:04d}.jpg") for i in range(1001)]})
    _wire(monkeypatch, bucket)

    seen = []
    cursor = None
    pages = 0
    while True:
        resp = media_router.list_media(
            entity="announcement", entity_id=None, cursor=cursor, limit=200
        )
        seen.extend(i.path for i in resp.items)
        pages += 1
        cursor = resp.next_cursor
        if cursor is None:
            break

    assert pages == 6
    assert len(seen) == 1001
    assert len(set(seen)) == 1001


def test_list_media_propagates_root_storage_failure(monkeypatch):
    bucket = FakeBucket({}, failing={"announcements"})
    _wire(monkeypatch, bucket)

    with pytest.raises(HTTPException) as exc:
        media_router.list_media(entity="announcement", entity_id=None, cursor=None, limit=50)

    assert exc.value.status_code == 500
    assert exc.value.detail == "media_list_failed"


def test_list_media_propagates_nested_storage_failure(monkeypatch):
    bucket = FakeBucket(
        {
            "announcements": [_folder("entity-1"), _folder("entity-2")],
            "announcements/entity-1": [_file("ok.jpg")],
        },
        failing={"announcements/entity-2"},
    )
    _wire(monkeypatch, bucket)

    with pytest.raises(HTTPException) as exc:
        media_router.list_media(entity="announcement", entity_id=None, cursor=None, limit=50)

    assert exc.value.status_code == 500
    assert exc.value.detail == "media_list_failed"
