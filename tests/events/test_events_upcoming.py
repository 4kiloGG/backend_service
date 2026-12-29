"""`GET /events/upcoming` lists events starting within the next `days`, soonest first.

Seam 1: HTTP routes, the in-memory database and the frozen clock.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

import services.events as events_module
from main import app

client = TestClient(app)


@pytest.fixture
def events(fake_db, clock):
    db = fake_db(events_module, tables={"events": []})

    def add(title: str, starts_in: timedelta):
        starts_at = clock.now() + starts_in
        db.tables["events"].append({
            "id": f"ev-{title}", "title": title, "description": None, "location": None,
            "starts_at": starts_at.isoformat(), "ends_at": (starts_at + timedelta(hours=2)).isoformat(),
            "image_path": None, "image_alt": None, "created_at": clock.now().isoformat(),
        })

    return add


def titles(resp):
    assert resp.status_code == 200, resp.text
    return [e["title"] for e in resp.json()["items"]]


def test_upcoming_basic_ordering_and_bounds(events):
    events("past", -timedelta(days=1))
    events("in2", timedelta(days=2))
    events("in1", timedelta(days=1))
    events("boundary", timedelta(days=31))
    events("beyond", timedelta(days=40))

    assert titles(client.get("/events/upcoming?days=30")) == ["in1", "in2"]


def test_upcoming_limit_pages_the_rest(events):
    for i in range(5):
        events(f"many_{i}", timedelta(days=i + 1))

    resp = client.get("/events/upcoming?days=90&limit=2")

    assert titles(resp) == ["many_0", "many_1"]
    assert resp.json()["next_cursor"]


def test_upcoming_days_above_90_is_refused(events):
    resp = client.get("/events/upcoming?days=999")

    assert resp.status_code == 422
    assert resp.json()["error"]["fields"][0]["field"] == "days"


def test_upcoming_empty_list(events):
    resp = client.get("/events/upcoming?days=10")

    assert resp.status_code == 200
    assert resp.json() == {"items": [], "next_cursor": None}
