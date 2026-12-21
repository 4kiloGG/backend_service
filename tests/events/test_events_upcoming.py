import pytest
from fastapi.testclient import TestClient
from main import app
from datetime import datetime, timedelta
from core.supabase.client import get_supabase_client
import pytest

# Needs a live Supabase: CI skips it with -m "not live_supabase".
pytestmark = pytest.mark.live_supabase

@pytest.fixture(scope="module", autouse=True)
def seed_admin_for_events():
    sb = get_supabase_client()
    sb.table("students").upsert({
        "id": "88888888-0000-0000-0000-000000000888",
        "user_id": "bbbbbbbb-0000-0000-0000-000000000888",
        "role": "admin",
        "first_name": "Admin",
        "last_name": "Evt"
    }).execute()

client = TestClient(app)

@pytest.fixture
def cleanup_events():
    sb = get_supabase_client()
    # Remove any events in our synthetic time window titles starting with 'TEST_EVT_'
    sb.table("events").delete().like("title", "TEST_EVT_%").execute()
    yield
    sb.table("events").delete().like("title", "TEST_EVT_%").execute()


def insert_event(title: str, starts_at: datetime, ends_at=None):
    sb = get_supabase_client()
    row = {
        "title": title,
        "description": None,
        "starts_at": starts_at.isoformat(),
        "ends_at": ends_at.isoformat() if ends_at else None,
        "location": None,
    }
    resp = sb.table("events").insert(row).execute()
    assert resp.data, f"Insert failed for {title}: {resp}"
    return resp.data[0]


def test_upcoming_basic_ordering_and_bounds(cleanup_events):
    now = datetime.utcnow()
    # events: past (excluded), inside window, at upper boundary (excluded because < upper), beyond window
    past = insert_event("TEST_EVT_past", now - timedelta(days=1))
    in1 = insert_event("TEST_EVT_in1", now + timedelta(days=1))
    in2 = insert_event("TEST_EVT_in2", now + timedelta(days=2))
    boundary = insert_event("TEST_EVT_boundary", now + timedelta(days=31))
    beyond = insert_event("TEST_EVT_beyond", now + timedelta(days=40))

    resp = client.get("/events/upcoming?days=30")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    titles = [e["title"] for e in data["items"]]
    assert "TEST_EVT_past" not in titles
    assert "TEST_EVT_in1" in titles and "TEST_EVT_in2" in titles
    assert "TEST_EVT_boundary" not in titles  # >= upper excluded (we used < upper)
    assert "TEST_EVT_beyond" not in titles
    # ascending by starts_at
    idxs = [titles.index(t) for t in ["TEST_EVT_in1", "TEST_EVT_in2"]]
    assert idxs == sorted(idxs)


def test_upcoming_limit_and_days_clamp(cleanup_events):
    now = datetime.utcnow()
    # Insert 5 future events
    for i in range(5):
        insert_event(f"TEST_EVT_many_{i}", now + timedelta(days=i+1))
    # request overly large days & small limit
    resp = client.get("/events/upcoming?days=999&limit=2")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 2


def test_upcoming_empty_list(cleanup_events):
    resp = client.get("/events/upcoming?days=10")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "next_cursor": None}
