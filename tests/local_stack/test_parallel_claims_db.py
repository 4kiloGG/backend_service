"""Overlapping cron runs and repeated webhook deliveries each act once (real Postgres, real threads).

Nothing is sent: the notifier, the report generator and the Telegram reply are replaced.
The jobs only see this test's rows, so other local data is left alone.
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

import services.events as events_service
import services.reports.service as reports_service
import services.telegram_link as telegram_link

WORKERS = 4


@pytest.fixture
def client_per_thread(local_db, monkeypatch):
    from supabase import create_client

    held = threading.local()

    def get_client():
        if not hasattr(held, "client"):
            held.client = create_client(os.environ["LOCAL_SUPABASE_URL"], os.environ["LOCAL_SUPABASE_SERVICE_ROLE_KEY"])
        return held.client

    for module in (events_service, reports_service, telegram_link):
        monkeypatch.setattr(module, "get_supabase_client", get_client)


def together(monkeypatch, module, reader, rows, job):
    """Run ``job`` in parallel; every run has read ``rows`` before any of them writes."""
    barrier = threading.Barrier(WORKERS)

    def read(*_args, **_kwargs):
        barrier.wait(timeout=20)
        return rows

    monkeypatch.setattr(module, reader, read)
    with ThreadPoolExecutor(WORKERS) as pool:
        return [f.result() for f in [pool.submit(job) for _ in range(WORKERS)]]


def test_a_reminder_is_sent_once(local_db, client_per_thread, monkeypatch):
    start = datetime.now(timezone.utc) + timedelta(hours=3)
    event = local_db.table("events").insert({
        "title": "Parallel claim", "starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=1)).isoformat(),
    }).execute().data[0]
    sent = []
    monkeypatch.setattr(events_service, "active_user_ids", lambda _sb: ["u-1"])
    monkeypatch.setattr(events_service, "read_all_in", lambda *_args: [])
    monkeypatch.setattr(events_service.notification_orchestrator, "notify_event_reminder", lambda **kw: sent.append(kw))
    try:
        results = together(monkeypatch, events_service, "read_all", [event], events_service.send_due_event_reminders)
        assert len(sent) == 1
        assert sum(r.sent_count for r in results) == 1
    finally:
        local_db.table("events").delete().eq("id", event["id"]).execute()


@pytest.mark.parametrize("due", [None, "2026-12-01T09:00:00.123456+00:00"])
def test_a_scheduled_report_is_made_once(local_db, client_per_thread, monkeypatch, due):
    template = local_db.table("report_templates").insert({
        "name": "Parallel claim", "data_source": "students", "schedule_enabled": True,
        "schedule_frequency": "weekly", "next_run_at": due,
    }).execute().data[0]
    made = []
    monkeypatch.setattr(reports_service, "generate_report", lambda *_args, **_kw: made.append(1))
    monkeypatch.setattr(reports_service, "ScheduledRunResult", lambda executed_count, archives: executed_count)
    try:
        counts = together(monkeypatch, reports_service, "read_all", [template], reports_service.run_scheduled_reports)
        assert len(made) == sum(counts) == 1
        row = local_db.table("report_templates").select("*").eq("id", template["id"]).execute().data[0]
        assert row["last_run_at"] and datetime.fromisoformat(row["next_run_at"]) > datetime.now(timezone.utc)
    finally:
        local_db.table("report_templates").delete().eq("id", template["id"]).execute()


def test_a_telegram_code_links_one_chat(local_db, client_per_thread, monkeypatch):
    student = local_db.table("students").insert({
        "user_id": str(uuid4()), "role": "student", "department": "Claim test", "batch_year": 2016,
        "account_verified": "active",
    }).execute().data[0]
    code = uuid4().hex
    expires = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    local_db.table("telegram_link_codes").insert(
        {"student_id": student["id"], "code_hash": telegram_link._hash(code), "expires_at": expires}
    ).execute()
    replies = []
    monkeypatch.setattr(telegram_link, "_reply", lambda chat_id, text: replies.append((chat_id, text)))
    base = uuid4().int % 10**12
    try:
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(
                lambda n: telegram_link.handle_update({"message": {"text": f"/start {code}", "chat": {"id": base + n}}}),
                range(WORKERS),
            ))
        [linked] = [chat for chat, text in replies if text.startswith("Telegram is linked")]
        row = local_db.table("students").select("telegram_chat_id").eq("id", student["id"]).execute().data[0]
        assert row["telegram_chat_id"] == str(linked)
    finally:
        local_db.table("telegram_link_codes").delete().eq("student_id", student["id"]).execute()
        local_db.table("students").delete().eq("id", student["id"]).execute()
