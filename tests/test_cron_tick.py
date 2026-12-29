"""Tests for POST /internal/cron/tick (GitHub Actions scheduled jobs runner)."""

from __future__ import annotations

from types import SimpleNamespace

from fastapi.testclient import TestClient

from core.config import get_settings
from main import app
import services.course_runs as course_runs_service
import services.events as events_service
import services.reports.service as reports_service

client = TestClient(app)


def test_cron_tick_requires_configured_secret(monkeypatch):
    monkeypatch.delenv("CRON_SECRET", raising=False)
    get_settings.cache_clear()
    try:
        resp = client.post("/internal/cron/tick", headers={"X-Cron-Secret": "anything"})
        assert resp.status_code == 503
        assert resp.json()["error"]["message"] == "cron_not_configured"
    finally:
        get_settings.cache_clear()


def test_cron_tick_rejects_missing_or_wrong_secret(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "top-secret-value")
    get_settings.cache_clear()
    try:
        r_missing = client.post("/internal/cron/tick")
        assert r_missing.status_code == 401
        assert r_missing.json()["error"]["message"] == "invalid_cron_secret"

        r_wrong = client.post("/internal/cron/tick", headers={"X-Cron-Secret": "wrong"})
        assert r_wrong.status_code == 401
        assert r_wrong.json()["error"]["message"] == "invalid_cron_secret"
    finally:
        get_settings.cache_clear()


def test_cron_tick_runs_all_three_jobs(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "top-secret-value")
    get_settings.cache_clear()
    monkeypatch.setattr(
        course_runs_service,
        "complete_expired_runs",
        lambda: SimpleNamespace(completed_count=2),
    )
    monkeypatch.setattr(
        reports_service,
        "run_scheduled_reports",
        lambda: SimpleNamespace(executed_count=1),
    )
    monkeypatch.setattr(
        events_service,
        "send_due_event_reminders",
        lambda: SimpleNamespace(sent_count=3),
    )
    try:
        resp = client.post("/internal/cron/tick", headers={"X-Cron-Secret": "top-secret-value"})
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "ok": True,
            "course_runs": {"status": "ok", "completed_count": 2},
            "reports": {"status": "ok", "executed_count": 1},
            "event_reminders": {"status": "ok", "sent_count": 3},
        }
    finally:
        get_settings.cache_clear()


def test_cron_tick_partial_failure_still_runs_other_jobs(monkeypatch):
    monkeypatch.setenv("CRON_SECRET", "top-secret-value")
    get_settings.cache_clear()

    def boom():
        raise RuntimeError("reports db hiccup")

    monkeypatch.setattr(
        course_runs_service,
        "complete_expired_runs",
        lambda: SimpleNamespace(completed_count=1),
    )
    monkeypatch.setattr(reports_service, "run_scheduled_reports", boom)
    monkeypatch.setattr(
        events_service,
        "send_due_event_reminders",
        lambda: SimpleNamespace(sent_count=4),
    )
    try:
        resp = client.post("/internal/cron/tick", headers={"X-Cron-Secret": "top-secret-value"})
        assert resp.status_code == 500
        body = resp.json()
        assert body["ok"] is False
        assert body["course_runs"] == {"status": "ok", "completed_count": 1}
        assert body["reports"]["status"] == "error"
        assert "reports db hiccup" in body["reports"]["error"]
        assert body["event_reminders"] == {"status": "ok", "sent_count": 4}
    finally:
        get_settings.cache_clear()
