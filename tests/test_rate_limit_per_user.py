"""The admin rate limit counts each user separately.

Real tokens all start with the same encoded JWT header, so the limiter must key
on the verified user id, not on a slice of the token.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import middleware.audit as audit

HEADER = "eyJhbGciOiJFUzI1NiIsImtpZCI6ImVjLTEiLCJ0eXAiOiJKV1QifQ"
TOKENS = {f"{HEADER}.payload-a.sig": "u-a", f"{HEADER}.payload-b.sig": "u-b"}


@pytest.fixture
def client(monkeypatch):
    def extract(token):
        if token not in TOKENS:
            raise audit.JWTError("bad token")
        return TOKENS[token]

    monkeypatch.setattr(audit, "extract_user_id", extract)
    audit._rate_buckets.clear()
    app = FastAPI()
    app.add_middleware(audit.AuditLogMiddleware, burst=2, window_seconds=60)

    @app.post("/events/")
    def create_event():
        return {"ok": True}

    yield TestClient(app)
    audit._rate_buckets.clear()


def post(client, token):
    return client.post("/events/", headers={"Authorization": f"Bearer {token}"}).status_code


def test_each_user_has_their_own_allowance(client):
    a, b = list(TOKENS)
    assert [post(client, a) for _ in range(3)] == [200, 200, 429]
    assert post(client, b) == 200


def test_an_invalid_token_uses_nobodys_allowance(client):
    a, _ = list(TOKENS)
    for _ in range(5):
        post(client, f"{HEADER}.forged.sig")
    assert post(client, a) == 200
