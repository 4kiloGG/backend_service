import sys, os
from pathlib import Path

# Ensure project root and backend package are in path when running tests from subdirectory
ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'backend'
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# Default: enable authz unless overridden per-test
os.environ.setdefault("ENABLE_AUTHZ", "true")

import pytest


@pytest.fixture(autouse=True)
def _fresh_settings():
    """get_settings() is cached: clear it around every test so an env change in one test
    (e.g. ENABLE_AUTHZ=false) can't leak into the tests that run after it."""
    from core.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# Shared route-test fixtures ---------------------------------------------------
# Route tests drive the real HTTP routes with FastAPI's TestClient, an in-memory
# Supabase (tests/fakes/supabase.py) and a signed-in user set through the
# current-user dependency override. See tests/courses/test_course_runs_api.py.

import importlib
from datetime import datetime, timedelta, timezone
from types import ModuleType
from typing import Any, Dict, List, Optional, Union


@pytest.fixture
def fake_db(monkeypatch):
    """Make an in-memory Supabase and patch it over ``get_supabase_client`` in each module.

    Usage: ``db = fake_db("services.course_runs", tables={"courses": [...]})``.
    Patch every module whose code the route reaches; modules that imported
    ``get_supabase_client`` by name each hold their own reference.
    """
    from tests.fakes.supabase import FakeSupabase

    def make(*modules: Union[str, ModuleType], tables: Optional[Dict[str, List[Dict[str, Any]]]] = None):
        db = FakeSupabase(tables)
        for module in modules:
            mod = importlib.import_module(module) if isinstance(module, str) else module
            monkeypatch.setattr(mod, "get_supabase_client", lambda: db)
        return db

    return make


@pytest.fixture
def login():
    """Return a TestClient signed in as ``role`` (and ``user_id``) via the dependency override."""
    from fastapi.testclient import TestClient

    from main import app
    from security.authz import UserContext, get_current_user

    def sign_in(role: str = "student", user_id: Optional[str] = None) -> TestClient:
        uid = user_id or f"u-{role}"
        app.dependency_overrides[get_current_user] = lambda: UserContext(user_id=uid, role=role)
        return TestClient(app)

    yield sign_in
    app.dependency_overrides.pop(get_current_user, None)


class FakeClock:
    """A clock tests can set and move; patched over ``core.clock.now``."""

    def __init__(self, start: datetime):
        self.current = start

    def now(self) -> datetime:
        return self.current

    def set(self, when: datetime) -> None:
        self.current = when if when.tzinfo else when.replace(tzinfo=timezone.utc)

    def advance(self, **delta: float) -> None:
        self.current = self.current + timedelta(**delta)


@pytest.fixture
def clock(monkeypatch):
    """Freeze ``core.clock.now`` at 2026-12-20 09:00 UTC (a Sunday); move it with set()/advance()."""
    from core import clock as clock_module

    fake = FakeClock(datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc))
    monkeypatch.setattr(clock_module, "now", fake.now)
    return fake


@pytest.fixture
def announcements_db(fake_db, monkeypatch):
    """In-memory announcements table (``updated_at`` defaults to now, as in the database), notifications off."""
    import services.announcements as announcements_module

    db = fake_db(announcements_module, tables={"announcements": [], "students": []})
    db.defaults("announcements", updated_at=lambda: datetime.now(timezone.utc).isoformat())
    monkeypatch.setattr(announcements_module.notification_orchestrator, "notify_new_announcement", lambda **_k: None)
    return db


@pytest.fixture
def row_cap(monkeypatch):
    """Make the in-memory database return at most 1,000 rows per request, like PostgREST."""
    from tests.fakes.supabase import FakeQuery

    real_execute = FakeQuery.execute

    def capped(self):
        resp = real_execute(self)
        if isinstance(resp.data, list) and len(resp.data) > 1000:
            resp.data = resp.data[:1000]
        return resp

    monkeypatch.setattr(FakeQuery, "execute", capped)


@pytest.fixture
def after_next_read(monkeypatch):
    """Run ``change()`` right after the next select on ``table``: what a parallel request does between a read and a write."""
    from tests.fakes.supabase import FakeQuery

    real_execute = FakeQuery.execute
    waiting = {}

    def execute(self):
        resp = real_execute(self)
        if self._op == "select" and self._table in waiting:
            waiting.pop(self._table)()
        return resp

    monkeypatch.setattr(FakeQuery, "execute", execute)
    return waiting.__setitem__
