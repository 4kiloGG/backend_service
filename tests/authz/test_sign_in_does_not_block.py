"""A slow sign-in check must not hold up other requests.

Seam 2: the real current-user dependency runs; token decoding is stubbed with a
blocking 0.4 s wait, as a slow network call to Supabase would be. Three requests
sent together finish in about 0.4 s if the check runs off the event loop, and in
1.2 s or more if it blocks it.
"""

from __future__ import annotations

import asyncio
import time

import httpx
import pytest

import security.authz as authz
from main import app

SLOW = 0.4
STUDENTS = [{"id": f"s-{i}", "user_id": f"u-{i}", "role": "student", "account_verified": "active"} for i in range(3)]


@pytest.fixture
def db(fake_db, monkeypatch):
    db = fake_db("security.authz", "services.course_runs", "services.blog",
                 tables={"students": STUDENTS, "course_runs": [], "notifications": [], "blog_posts": []})
    from services.notifications.service import notification_service

    monkeypatch.setattr(notification_service, "supabase", db)

    def slow_extract(token: str) -> str:
        time.sleep(SLOW)
        return token.removeprefix("tok-")

    monkeypatch.setattr(authz, "extract_user_id", slow_extract)
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


async def _three_at_once(path: str) -> tuple[float, list[int]]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        start = time.perf_counter()
        responses = await asyncio.gather(*[
            client.get(path, headers={"Authorization": f"Bearer tok-u-{i}"}) for i in range(3)
        ])
        return time.perf_counter() - start, [r.status_code for r in responses]


@pytest.mark.parametrize("path", [
    "/course-runs/open",            # role check
    "/notifications/unread-count",  # signed-in user, notification service
    "/blog/posts",                  # optional sign-in
])
def test_slow_sign_in_checks_run_side_by_side(db, path):
    elapsed, statuses = asyncio.run(_three_at_once(path))
    assert statuses == [200, 200, 200]
    assert elapsed < SLOW * 2, f"three sign-in checks took {elapsed:.2f}s: they ran one after another"
