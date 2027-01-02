"""The page a student lands on after opening the sign-up link (Supabase's Site URL).

Supabase redirects to it with its answer after the "#", which a browser never sends to the server, so the
page itself has to read it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.fixture
def page():
    return TestClient(app).get("/auth/confirm")


def test_the_page_opens_without_a_token_in_the_query(page):
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")


def test_it_never_claims_success_or_failure_before_reading_the_link(page):
    visible = page.text.split("<script>")[0]
    assert "log in" in visible
    assert "confirmed!" not in visible and "expired" not in visible


def test_it_reads_the_answer_in_the_browser_and_removes_the_token_from_the_address(page):
    script = page.text.split("<script>")[1]
    assert "location.hash" in script and "replaceState" in script


def test_a_token_of_another_kind_in_the_query_is_still_refused():
    assert TestClient(app).get("/auth/confirm?access_token=x&type=recovery").status_code == 400
