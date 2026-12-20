"""GET /media/list lists the files under an entity's folders, the way Supabase Storage returns them.

Storage lists one level at a time: folders come back with no id and no metadata.
"""

from __future__ import annotations

import pytest

import routers.media.media_router as media_router
import services.media as media

TREE = {
    "announcements": [{"name": "a1", "id": None, "metadata": None}, {"name": "a2", "id": None, "metadata": None}],
    "announcements/a1": [
        {"name": "x.png", "id": "f1", "metadata": {"size": 70, "mimetype": "image/png"}},
        {"name": "y.jpg", "id": "f2", "metadata": {"size": 90, "mimetype": "image/jpeg"}},
    ],
    "announcements/a2": [{"name": "z.png", "id": "f3", "metadata": {"size": 10, "mimetype": "image/png"}}],
    "events": [],
}


class FakeBucket:
    def list(self, path="", options=None):
        return TREE.get(path, [])


class FakeClient:
    class storage:  # noqa: N801 - mimics the client attribute
        @staticmethod
        def from_(_bucket):
            return FakeBucket()


@pytest.fixture
def admin(monkeypatch, login):
    monkeypatch.setattr(media_router, "get_supabase_client", lambda: FakeClient())
    monkeypatch.setattr(media, "_ensured_buckets", {"media"})
    return login("admin")


def paths(resp):
    return [i["path"] for i in resp.json()["items"]]


def test_lists_every_file_of_an_entity_type(admin):
    resp = admin.get("/media/list", params={"entity": "announcement"})
    assert resp.status_code == 200
    assert paths(resp) == ["announcements/a1/x.png", "announcements/a1/y.jpg", "announcements/a2/z.png"]
    first = resp.json()["items"][0]
    assert (first["size"], first["content_type"]) == (70, "image/png")
    assert first["url"]


def test_lists_one_entitys_files(admin):
    assert paths(admin.get("/media/list", params={"entity": "announcement", "entity_id": "a2"})) == ["announcements/a2/z.png"]


def test_pages_by_path(admin):
    first = admin.get("/media/list", params={"entity": "announcement", "limit": 2}).json()
    assert first["next_cursor"] == "announcements/a1/y.jpg"
    rest = admin.get("/media/list", params={"entity": "announcement", "limit": 2, "cursor": first["next_cursor"]})
    assert paths(rest) == ["announcements/a2/z.png"]
    assert rest.json()["next_cursor"] is None


def test_an_empty_entity_type_is_an_empty_list(admin):
    resp = admin.get("/media/list", params={"entity": "event"})
    assert resp.status_code == 200
    assert resp.json()["items"] == []
