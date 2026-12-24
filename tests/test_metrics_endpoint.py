"""Tests for Q-b: /metrics is disabled in production."""

from __future__ import annotations

from fastapi.testclient import TestClient

from core.config import get_settings
from main import app

client = TestClient(app)


def test_metrics_available_in_non_production(monkeypatch):
    monkeypatch.setenv("ENV", "development")
    get_settings.cache_clear()
    try:
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert "app_uptime_seconds" in resp.text
    finally:
        get_settings.cache_clear()


def test_metrics_disabled_in_production(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("ATTENDANCE_QR_SECRET", "prod-test-secret")
    get_settings.cache_clear()
    try:
        resp = client.get("/metrics")
        assert resp.status_code == 404
        assert "app_uptime_seconds" not in resp.text
        assert "custom_events_total" not in resp.text
    finally:
        get_settings.cache_clear()
