"""Library resources: a song needs a media URL and lyrics; other types carry neither.

The refusal names the field instead of "A value violates a database rule".
"""

from __future__ import annotations

import pytest

STAMP = "2026-12-01T08:00:00+00:00"
SONG = {"type": "song", "title": "Song", "media_url": "https://example.com/s.mp3", "lyrics_text": "words"}


@pytest.fixture
def admin(fake_db, login):
    fake_db(
        "services.resources",
        tables={
            "resources": [{"id": "book-1", "type": "spiritual_book", "title": "Book", "created_at": STAMP, "media_url": None, "lyrics_text": None},
                          {"id": "song-1", **SONG, "created_at": STAMP}],
            "resource_assets": [],
            "academic_meta": [],
        },
    )
    return login("admin")


@pytest.mark.parametrize(
    "body, field",
    [
        ({**SONG, "media_url": None}, "media_url"),
        ({**SONG, "media_url": "ftp://example.com/s.mp3"}, "media_url"),
        ({**SONG, "lyrics_text": "   "}, "lyrics_text"),
        ({"type": "spiritual_book", "title": "Book", "media_url": "https://example.com"}, "media_url"),
        ({"type": "academic", "title": "Notes", "lyrics_text": "words"}, "lyrics_text"),
    ],
)
def test_create_refuses_fields_that_do_not_fit_the_type(admin, body, field):
    resp = admin.post("/resources", json=body)
    assert resp.status_code == 422
    assert field in resp.text


def test_a_complete_song_is_created(admin):
    assert admin.post("/resources", json=SONG).status_code in (200, 201)


@pytest.mark.parametrize(
    "resource, body, field",
    [
        ("book-1", {"media_url": "https://example.com"}, "media_url"),
        ("song-1", {"lyrics_text": " "}, "lyrics_text"),
    ],
)
def test_update_refuses_fields_that_do_not_fit_the_stored_type(admin, resource, body, field):
    resp = admin.put(f"/resources/{resource}", json=body)
    assert resp.status_code == 422
    assert field in resp.text


def test_a_song_update_that_fits_is_saved(admin):
    assert admin.put("/resources/song-1", json={"lyrics_text": "new words"}).status_code == 200
