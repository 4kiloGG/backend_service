from __future__ import annotations

from datetime import datetime, timezone, timedelta

import pytest
from fastapi.testclient import TestClient

from main import app
import routers.courses.courses_router as router_module
from schemas.course_curriculum import (
    ChapterSessionUpdateRequest,
    CourseChapterSessionSummary,
    SessionBlock,
    SessionBlockUpdateRequest,
    SessionResource,
    SessionResourceUpdateRequest,
    CurrentSessionWindowResponse,
)
from security.authz import get_current_user, UserContext


NOW = datetime(2025, 11, 6, 13, 0, tzinfo=timezone.utc)
SESSION_ID = "session-abc"
BLOCK_ID = "block-abc"
RESOURCE_ID = "resource-abc"


@pytest.fixture(autouse=True)
def override_user():
    app.dependency_overrides[get_current_user] = lambda: UserContext(user_id="user-123", role="admin")
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def _chapter_session_summary(title: str = "Session") -> CourseChapterSessionSummary:
    return CourseChapterSessionSummary(
        id=SESSION_ID,
        chapter_id="chapter-1",
        week_id="week-1",
        sequence_in_week=1,
        continuation_of=None,
        session_title=title,
        session_overview=None,
        is_final_segment=False,
        created_at=NOW,
    )


def _session_block() -> SessionBlock:
    resource = SessionResource(
        id=RESOURCE_ID,
        block_id=BLOCK_ID,
        resource_type="link",
        title="Agenda",
        description=None,
        url="https://example.com",
        storage_path=None,
        metadata={},
    )
    return SessionBlock(
        id=BLOCK_ID,
        session_id=SESSION_ID,
        block_type="summary",
        heading="Heading",
        content={"text": "Body"},
        sequence=1,
        resources=[resource],
    )


def test_update_session_route_dispatches(monkeypatch):
    captured = {}

    def fake_update(session_id: str, payload: ChapterSessionUpdateRequest):
        captured["session_id"] = session_id
        captured["payload"] = payload
        return _chapter_session_summary(title=payload.session_title or "Session")

    monkeypatch.setattr(router_module, "update_chapter_session", fake_update)

    client = TestClient(app)
    response = client.patch(
        f"/courses/sessions/{SESSION_ID}",
        json={"session_title": "Updated Title", "sequence_in_week": 2},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["session_title"] == "Updated Title"
    assert captured["session_id"] == SESSION_ID
    assert isinstance(captured["payload"], ChapterSessionUpdateRequest)
    assert captured["payload"].sequence_in_week == 2


def test_delete_session_route_returns_204(monkeypatch):
    called = {}

    def fake_delete(session_id: str):
        called["session_id"] = session_id

    monkeypatch.setattr(router_module, "delete_chapter_session", fake_delete)

    client = TestClient(app)
    response = client.delete(f"/courses/sessions/{SESSION_ID}")

    assert response.status_code == 204
    assert called["session_id"] == SESSION_ID


def test_update_block_route_returns_block(monkeypatch):
    captured = {}

    def fake_update(block_id: str, payload: SessionBlockUpdateRequest):
        captured["block_id"] = block_id
        captured["payload"] = payload
        return _session_block()

    monkeypatch.setattr(router_module, "update_session_block", fake_update)

    client = TestClient(app)
    response = client.patch(
        f"/courses/blocks/{BLOCK_ID}",
        json={"heading": "New Heading", "sequence": 3},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["id"] == BLOCK_ID
    assert captured["payload"].sequence == 3


def test_delete_block_route_returns_204(monkeypatch):
    called = {}

    def fake_delete(block_id: str):
        called["block_id"] = block_id

    monkeypatch.setattr(router_module, "delete_session_block", fake_delete)

    client = TestClient(app)
    response = client.delete(f"/courses/blocks/{BLOCK_ID}")

    assert response.status_code == 204
    assert called["block_id"] == BLOCK_ID


def test_update_resource_route_returns_resource(monkeypatch):
    captured = {}

    def fake_update(resource_id: str, payload: SessionResourceUpdateRequest):
        captured["resource_id"] = resource_id
        captured["payload"] = payload
        return SessionResource(
            id=RESOURCE_ID,
            block_id=BLOCK_ID,
            resource_type="link",
            title=payload.title or "Updated",
            description=None,
            url="https://example.com",
            storage_path=None,
            metadata=payload.metadata or {},
        )

    monkeypatch.setattr(router_module, "update_session_resource", fake_update)

    client = TestClient(app)
    response = client.patch(
        f"/courses/resources/{RESOURCE_ID}",
        json={"title": "Updated Agenda", "metadata": {"version": 2}},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["title"] == "Updated Agenda"
    assert captured["payload"].metadata == {"version": 2}


def test_delete_resource_route_returns_204(monkeypatch):
    called = {}

    def fake_delete(resource_id: str):
        called["resource_id"] = resource_id

    monkeypatch.setattr(router_module, "delete_session_resource", fake_delete)

    client = TestClient(app)
    response = client.delete(f"/courses/resources/{RESOURCE_ID}")

    assert response.status_code == 204
    assert called["resource_id"] == RESOURCE_ID


def test_get_current_session_route_returns_payload(monkeypatch):
    payload = CurrentSessionWindowResponse(
        offering_id="offering-xyz",
        window_open=False,
        window_starts_at=NOW,
        window_ends_at=NOW + timedelta(minutes=30),
        timezone="UTC",
        week=None,
    )

    monkeypatch.setattr(router_module, "get_current_session_window", lambda *args, **kwargs: payload)

    client = TestClient(app)
    response = client.get("/courses/offerings/offering-xyz/sessions/current")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["offering_id"] == "offering-xyz"
    assert data["window_open"] is False
