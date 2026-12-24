"""Course invitations by Telegram go out after the admin's reply, and each invitation keeps its result.

Seam 1: HTTP routes, the in-memory database and a signed-in admin. Telegram is faked at
the HTTP transport. FastAPI's TestClient runs background work before it returns, so the
saved results can be checked right after the dispatch call.
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

import services.course_registration_requests as reg_requests_module
import services.notifications.channels.telegram as telegram_module

COURSE = "c0000000-0000-0000-0000-000000000077"


def student(sid, chat_id):
    return {"id": sid, "user_id": f"u-{sid}", "first_name": sid, "last_name": "Student", "role": "student",
            "account_verified": "active", "batch_year": 2016, "telegram_username": f"user_{sid}",
            "telegram_chat_id": chat_id}


@pytest.fixture
def invites(fake_db, clock, monkeypatch, login):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.semesters", "services.course_runs", "services.course_registration_requests",
        tables={
            "semesters": [], "course_runs": [], "course_enrollments": [], "course_registration_requests": [],
            "courses": [{"id": COURSE, "code": "THEO201", "title": "Psalms", "status": "active"}],
            "students": [student("linked", "1001"), student("unlinked", None), student("blocked", "1003")],
        },
    )
    monkeypatch.setattr(reg_requests_module.notification_orchestrator, "deliver",
                        lambda req: SimpleNamespace(overall_status="completed", per_recipient={}))
    monkeypatch.setattr(telegram_module, "get_settings", lambda: SimpleNamespace(telegram_bot_token="bot-tok"))
    admin = login("admin", "u-admin")
    semester = admin.put("/admin/semesters/2019/1", json={"starts_on": "2026-09-15", "ends_on": "2027-01-31"})
    run = admin.post(f"/courses/{COURSE}/runs", json={"ec_year": 2019, "batch_year": 2016,
                                                      "semester_id": semester.json()["id"]})
    assert run.status_code in (200, 201), run.text
    return SimpleNamespace(db=db, admin=admin, run_id=run.json()["id"])


def fake_telegram(monkeypatch, handler):
    monkeypatch.setattr(telegram_module, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def telegram_replies(request):
    chat = json.loads(request.content)["chat_id"]
    if chat == "1003":
        return httpx.Response(403, json={"ok": False, "description": "Forbidden: bot was blocked by the user"})
    return httpx.Response(200, json={"ok": True})


def test_dispatch_replies_with_queued_and_each_invitation_keeps_its_telegram_result(invites, monkeypatch):
    fake_telegram(monkeypatch, telegram_replies)

    res = invites.admin.post(f"/course-runs/{invites.run_id}/dispatch",
                             json={"mode": "request_batch", "channels": ["telegram"]})

    assert res.status_code == 200, res.text
    assert res.json()["invited_count"] == 3
    assert res.json()["channel_summary"]["telegram"] == {"queued": 3}

    listed = invites.admin.get(f"/course-runs/{invites.run_id}/registration-requests").json()
    by_student = {i["student_id"]: i for i in listed["items"]}
    assert by_student["linked"]["telegram_status"] == "sent"
    assert by_student["linked"]["telegram_sent_at"] is not None
    assert (by_student["unlinked"]["telegram_status"], by_student["unlinked"]["telegram_error"]) == (
        "skipped", "telegram_chat_not_linked")
    assert (by_student["blocked"]["telegram_status"], by_student["blocked"]["telegram_error"]) == (
        "failed", "telegram_http_403")
    assert listed["telegram_counts"] == {"queued": 0, "sent": 1, "failed": 1, "skipped": 1}


def test_invitations_without_telegram_have_no_telegram_result(invites, monkeypatch):
    fake_telegram(monkeypatch, lambda request: pytest.fail("Telegram must not be called"))

    res = invites.admin.post(f"/course-runs/{invites.run_id}/dispatch",
                             json={"mode": "request_batch", "channels": ["in_app"]})

    assert res.status_code == 200, res.text
    assert "telegram" not in res.json()["channel_summary"]
    listed = invites.admin.get(f"/course-runs/{invites.run_id}/registration-requests").json()
    assert {i["telegram_status"] for i in listed["items"]} == {None}
    assert listed["telegram_counts"] == {"queued": 0, "sent": 0, "failed": 0, "skipped": 0}


# The sender itself -----------------------------------------------------------


def recipients(n):
    return [{"user_id": f"u-{i}", "telegram_chat_id": str(5000 + i)} for i in range(n)]


def test_messages_go_out_in_parallel_but_no_faster_than_the_rate_limit(monkeypatch):
    monkeypatch.setattr(telegram_module, "get_settings", lambda: SimpleNamespace(telegram_bot_token="bot-tok"))
    monkeypatch.setattr(telegram_module, "MESSAGES_PER_SECOND", 50)
    starts, lock = [], threading.Lock()

    def slow_telegram(request):
        with lock:
            starts.append(time.monotonic())
        time.sleep(0.2)  # Telegram's response time
        return httpx.Response(200, json={"ok": True})

    fake_telegram(monkeypatch, slow_telegram)
    began = time.monotonic()
    results = telegram_module.send_telegram_messages(recipients(20), "hello")
    elapsed = time.monotonic() - began

    assert all(r["success"] for r in results.values()) and len(results) == 20
    assert elapsed < 2.0  # one at a time would take 20 x 0.2 = 4 seconds
    gaps = [b - a for a, b in zip(sorted(starts), sorted(starts)[1:])]
    assert min(gaps) >= (1 / 50) * 0.8  # spaced to the rate limit


def test_telegram_asking_to_slow_down_is_waited_out_and_retried(monkeypatch):
    monkeypatch.setattr(telegram_module, "get_settings", lambda: SimpleNamespace(telegram_bot_token="bot-tok"))
    waits = []
    monkeypatch.setattr(telegram_module, "_sleep", waits.append)
    calls = []

    def busy_once(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, json={"ok": False, "parameters": {"retry_after": 3}})
        return httpx.Response(200, json={"ok": True})

    fake_telegram(monkeypatch, busy_once)
    results = telegram_module.send_telegram_messages(recipients(1), "hello")

    assert results["u-0"] == {"success": True}
    assert len(calls) == 2
    assert 3 in waits
