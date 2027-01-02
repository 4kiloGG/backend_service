"""GET /app/version: what the app compares itself with. No sign-in needed."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from core.config import get_settings
from main import app

LINK = "https://t.me/gibi/42"


def version(monkeypatch, latest, link):
    monkeypatch.setenv("APP_LATEST_VERSION", latest)
    monkeypatch.setenv("APP_DOWNLOAD_URL", link)
    get_settings.cache_clear()
    return TestClient(app).get("/app/version").json()


def test_the_newest_version_and_its_link(monkeypatch):
    assert version(monkeypatch, "1.1.0", LINK) == {"latest_version": "1.1.0", "download_url": LINK}


def test_empty_settings_mean_nothing_to_announce(monkeypatch):
    assert version(monkeypatch, "", "") == {"latest_version": None, "download_url": None}


@pytest.mark.parametrize("latest, link", [("v1.1", LINK), ("1.1.0", "http://t.me/x"), ("1.1.0", "javascript:x")])
def test_a_mistyped_setting_is_ignored_and_the_server_still_starts(monkeypatch, latest, link):
    found = version(monkeypatch, latest, link)
    assert None in found.values()
