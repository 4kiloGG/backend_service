"""Seam 3: tests against the local Supabase stack (`npx supabase start`).

For behaviour only real Postgres or PostgREST shows (filter syntax, triggers,
constraints). Skipped unless LOCAL_SUPABASE_URL and LOCAL_SUPABASE_SERVICE_ROLE_KEY
are set, and refused for any URL that isn't on this machine. Each test removes
the rows it creates.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

import pytest

LOCAL_HOSTS = {"127.0.0.1", "localhost", "host.docker.internal"}


@pytest.fixture
def local_db():
    url = os.environ.get("LOCAL_SUPABASE_URL")
    key = os.environ.get("LOCAL_SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        pytest.skip("set LOCAL_SUPABASE_URL and LOCAL_SUPABASE_SERVICE_ROLE_KEY to run local-stack tests")
    if urlparse(url).hostname not in LOCAL_HOSTS:
        pytest.fail(f"local-stack tests only run against this machine, not {url}")
    from supabase import create_client

    return create_client(url, key)
