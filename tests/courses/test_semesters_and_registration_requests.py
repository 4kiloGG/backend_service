"""Q32 (semesters, semester-length runs, auto-completion) & Q29 (dispatch & registration requests)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

import routers.profile.router as profile_router_module
import services.course_registration_requests as reg_requests_module
import services.notifications.channels.telegram as telegram_module
from services.profile.profile_service import ProfileService

COURSE = "c0000000-0000-0000-0000-000000000010"


@pytest.fixture
def q29_db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.semesters",
        "services.course_runs",
        "services.course_registration_requests",
        tables={
            "semesters": [],
            "courses": [{"id": COURSE, "code": "THEO101", "title": "Foundations", "status": "active"}],
            "course_runs": [],
            "course_enrollments": [],
            "course_registration_requests": [],
            "students": [
                {
                    "id": "s-admin",
                    "user_id": "u-admin",
                    "first_name": "Admin",
                    "last_name": "User",
                    "role": "admin",
                    "account_verified": "active",
                    "batch_year": 2015,
                },
                {
                    "id": "s-2016-a",
                    "user_id": "u-2016-a",
                    "first_name": "Abel",
                    "last_name": "One",
                    "member_id": "GG-2016-0001",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2016,
                    "telegram_username": "abel_one",
                    "telegram_chat_id": "1001",
                },
                {
                    "id": "s-2016-b",
                    "user_id": "u-2016-b",
                    "first_name": "Betty",
                    "last_name": "Two",
                    "member_id": "GG-2016-0002",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2016,
                    "telegram_username": "betty_two",
                    "telegram_chat_id": None,
                },
                {
                    "id": "s-2016-grad",
                    "user_id": "u-2016-grad",
                    "first_name": "Grad",
                    "last_name": "Student",
                    "role": "student",
                    "account_verified": "graduated",
                    "batch_year": 2016,
                },
                {
                    "id": "s-2016-pend",
                    "user_id": "u-2016-pend",
                    "first_name": "Pend",
                    "last_name": "Student",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2016,
                },
                {
                    "id": "s-2018-a",
                    "user_id": "u-2018-a",
                    "first_name": "Other",
                    "last_name": "Batch",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2018,
                },
            ],
        },
    )
    db.unique("course_enrollments", "run_id", "student_id")
    db.unique(
        "course_registration_requests",
        "run_id",
        "student_id",
        where=lambda r: r.get("status") == "pending",
    )

    prof_svc = ProfileService()
    prof_svc.supabase = db
    monkeypatch.setattr(profile_router_module, "service", prof_svc)
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda token: token.removeprefix("tok-"))
    return db


def test_semesters_crud_overlap_and_run_dates(q29_db, login):
    admin = login("admin", "u-admin")

    # Non-admin refused
    assert login("student", "u-2016-a").put(
        "/admin/semesters/2019/1",
        json={"starts_on": "2026-09-15", "ends_on": "2027-01-31"},
    ).status_code == 403

    admin = login("admin", "u-admin")
    # ends_on <= starts_on rejected
    assert admin.put(
        "/admin/semesters/2019/1",
        json={"starts_on": "2027-01-31", "ends_on": "2026-09-15"},
    ).status_code == 422

    # Save Semester 1 and Semester 2
    s1 = admin.put(
        "/admin/semesters/2019/1",
        json={"name": "First Semester", "starts_on": "2026-09-15", "ends_on": "2027-01-31"},
    )
    assert s1.status_code == 200, s1.text
    s1_id = s1.json()["id"]

    # Overlapping Semester 2 rejected
    overlap = admin.put(
        "/admin/semesters/2019/2",
        json={"starts_on": "2027-01-20", "ends_on": "2027-06-30"},
    )
    assert overlap.status_code == 400
    assert overlap.json()["error"]["message"] == "semester_dates_overlap"

    s2 = admin.put(
        "/admin/semesters/2019/2",
        json={"name": "Second Semester", "starts_on": "2027-02-01", "ends_on": "2027-06-30"},
    )
    assert s2.status_code == 200, s2.text
    s2_id = s2.json()["id"]

    listed = login("student", "u-2016-a").get("/semesters", params={"ec_year": 2019})
    assert listed.status_code == 200
    assert [i["semester_number"] for i in listed.json()["items"]] == [1, 2]

    # Create Sem 1 run & Sem 2 run for same course+batch -> both succeed
    admin = login("admin", "u-admin")
    r1 = admin.post(f"/courses/{COURSE}/runs", json={"batch_year": 2016, "semester_id": s1_id})
    assert r1.status_code == 201, r1.text
    assert r1.json()["starts_on"] == "2026-09-15"
    assert r1.json()["ends_on"] == "2027-01-31"

    r2 = admin.post(f"/courses/{COURSE}/runs", json={"batch_year": 2016, "semester_id": s2_id})
    assert r2.status_code == 201, r2.text

    # Duplicate in same semester returns 409
    assert admin.post(f"/courses/{COURSE}/runs", json={"batch_year": 2016, "semester_id": s1_id}).status_code == 409

    # Full-year run spans Sem 1 start -> Sem 2 end
    rf = admin.post(f"/courses/{COURSE}/runs", json={"ec_year": 2019, "spans_full_year": True})
    assert rf.status_code == 201, rf.text
    assert rf.json()["starts_on"] == "2026-09-15"
    assert rf.json()["ends_on"] == "2027-06-30"


def test_auto_complete_and_extension(q29_db, login, clock):
    admin = login("admin", "u-admin")
    run_id = admin.post(
        f"/courses/{COURSE}/runs",
        json={"ec_year": 2019, "batch_year": 2016, "starts_on": "2026-12-01", "ends_on": "2026-12-31"},
    ).json()["id"]

    # Extend before ends_on passes
    ext = admin.patch(f"/course-runs/{run_id}", json={"extended_until": "2027-01-15"})
    assert ext.status_code == 200, ext.text
    assert ext.json()["extended_until"] == "2027-01-15"

    # Past original ends_on (2027-01-05) -> still open because extended
    clock.set(datetime(2027, 1, 5, 9, 0, tzinfo=timezone.utc))
    assert admin.post("/admin/course-runs/auto-complete").json()["completed_count"] == 0
    assert login("student", "u-2016-a").post("/course-runs/registrations", json={"run_id": run_id}).status_code == 201

    # Past extended_until (2027-01-20) -> auto-completes
    clock.set(datetime(2027, 1, 20, 9, 0, tzinfo=timezone.utc))
    auto = login("admin", "u-admin").post("/admin/course-runs/auto-complete")
    assert auto.status_code == 200
    assert auto.json()["completed_run_ids"] == [run_id]

    # Registration and dispatch refused on completed run
    assert login("student", "u-2016-b").post("/course-runs/registrations", json={"run_id": run_id}).status_code == 403
    assert login("admin", "u-admin").post(
        f"/course-runs/{run_id}/dispatch", json={"mode": "request_batch"}
    ).status_code == 409


def test_dispatch_modes_notifications_and_accept_decline(q29_db, login, monkeypatch):
    admin = login("admin", "u-admin")
    run_auto = admin.post(f"/courses/{COURSE}/runs", json={"ec_year": 2019, "batch_year": 2016}).json()["id"]

    # 1. auto_register_batch enrolls only active Batch 2016 students
    res_auto = admin.post(f"/course-runs/{run_auto}/dispatch", json={"mode": "auto_register_batch"})
    assert res_auto.status_code == 200, res_auto.text
    assert res_auto.json()["enrolled_count"] == 2
    enrolled = {e["student_id"] for e in q29_db.tables["course_enrollments"] if e["run_id"] == run_auto}
    assert enrolled == {"s-2016-a", "s-2016-b"}

    # 2. request_batch creates invitations, avoids duplicates, delivers push/email + Telegram
    s1 = admin.put(
        "/admin/semesters/2019/1",
        json={"starts_on": "2026-09-15", "ends_on": "2027-01-31"},
    ).json()["id"]
    run_req = admin.post(
        f"/courses/{COURSE}/runs",
        json={"ec_year": 2019, "batch_year": 2016, "semester_id": s1},
    ).json()["id"]

    delivered = []

    def fake_deliver(req):
        delivered.append(req)
        return SimpleNamespace(overall_status="completed", per_recipient={})

    tg_sent = []
    monkeypatch.setattr(reg_requests_module.notification_orchestrator, "deliver", fake_deliver)
    monkeypatch.setattr(
        telegram_module,
        "get_settings",
        lambda: SimpleNamespace(telegram_bot_token="bot-tok"),
    )
    monkeypatch.setattr(
        telegram_module,
        "_client",
        lambda: httpx.Client(transport=httpx.MockTransport(
            lambda request: (tg_sent.append(json.loads(request.content)), httpx.Response(200, json={"ok": True}))[1]
        )),
    )

    disp = admin.post(
        f"/course-runs/{run_req}/dispatch",
        json={"mode": "request_batch", "note": "Join this semester"},
    )
    assert disp.status_code == 200, disp.text
    assert disp.json()["invited_count"] == 2
    assert disp.json()["channel_summary"]["telegram"] == {"queued": 2}
    assert len(delivered) == 1
    assert set(delivered[0].recipients) == {"u-2016-a", "u-2016-b"}
    assert tg_sent == [{"chat_id": "1001", "text": tg_sent[0]["text"]}]

    # Repeating avoids duplicates
    disp_again = admin.post(f"/course-runs/{run_req}/dispatch", json={"mode": "request_batch"})
    assert disp_again.json()["invited_count"] == 0
    assert disp_again.json()["already_invited_count"] == 2

    # Student A lists and accepts
    stu_a = login("student", "u-2016-a")
    mine_a = stu_a.get("/course-runs/registration-requests/me").json()["items"]
    assert len(mine_a) == 1
    req_a_id = mine_a[0]["id"]
    acc = stu_a.post(f"/course-runs/registration-requests/{req_a_id}/respond", json={"decision": "accept"})
    assert acc.status_code == 200, acc.text
    assert acc.json()["enrolled"] is True
    assert acc.json()["request"]["status"] == "accepted"

    # Cannot respond twice
    assert stu_a.post(f"/course-runs/registration-requests/{req_a_id}/respond", json={"decision": "decline"}).status_code == 409

    # Student B declines
    stu_b = login("student", "u-2016-b")
    req_b_id = stu_b.get("/course-runs/registration-requests/me").json()["items"][0]["id"]
    dec = stu_b.post(f"/course-runs/registration-requests/{req_b_id}/respond", json={"decision": "decline"})
    assert dec.status_code == 200
    assert dec.json()["enrolled"] is False
    assert dec.json()["request"]["status"] == "declined"

    # Student A cannot respond to Student B's request
    assert stu_a.post(f"/course-runs/registration-requests/{req_b_id}/respond", json={"decision": "accept"}).status_code in (403, 409)

    # 3. request_students skips wrong-batch & graduated
    s2 = login("admin", "u-admin").put(
        "/admin/semesters/2019/2",
        json={"starts_on": "2027-02-01", "ends_on": "2027-06-30"},
    ).json()["id"]
    run_sel = login("admin", "u-admin").post(
        f"/courses/{COURSE}/runs",
        json={"ec_year": 2019, "batch_year": 2016, "semester_id": s2},
    ).json()["id"]
    sel = login("admin", "u-admin").post(
        f"/course-runs/{run_sel}/dispatch",
        json={"mode": "request_students", "student_ids": ["s-2016-a", "s-2016-grad", "s-2018-a"]},
    )
    assert sel.status_code == 200, sel.text
    assert sel.json()["invited_count"] == 1
    assert sel.json()["skipped_count"] == 2


def test_students_are_invited_by_the_member_id_staff_see(q29_db, login):
    next(s for s in q29_db.tables["students"] if s["id"] == "s-2016-a")["member_id"] = "GG-2016-0001"
    admin = login("admin", "u-admin")
    run = admin.post(f"/courses/{COURSE}/runs", json={"ec_year": 2019, "batch_year": 2016}).json()["id"]

    unknown = admin.post(f"/course-runs/{run}/dispatch", json={"mode": "request_students", "student_ids": ["GG-2016-0001", "GG-2016-9999"]})
    assert unknown.status_code == 404
    assert "GG-2016-9999" in unknown.text
    assert q29_db.tables["course_registration_requests"] == []

    sent = admin.post(f"/course-runs/{run}/dispatch", json={"mode": "request_students", "student_ids": ["gg-2016-0001"]})
    assert sent.status_code == 200, sent.text
    assert sent.json()["invited_count"] == 1
    assert q29_db.tables["course_registration_requests"][0]["student_id"] == "s-2016-a"


def test_profile_telegram_username_normalization(q29_db, login):
    ok = login("student", "u-2016-a").patch(
        "/profile/me",
        headers={"Authorization": "Bearer tok-u-2016-a"},
        json={"telegram_username": "@Abel_Gibi"},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["profile"]["telegram_username"] == "Abel_Gibi"

    bad = login("student", "u-2016-a").patch(
        "/profile/me",
        headers={"Authorization": "Bearer tok-u-2016-a"},
        json={"telegram_username": "a!"},
    )
    assert bad.status_code == 400


def test_auto_register_reaches_a_whole_batch_past_1000_students(q29_db, login, row_cap):
    q29_db.tables["students"].extend(
        {"id": f"s-big{i:04d}", "user_id": f"u-big{i}", "role": "student", "account_verified": "active",
         "batch_year": 2016, "first_name": "B", "last_name": str(i)}
        for i in range(1100)
    )
    admin = login("admin", "u-admin")
    run_id = admin.post(f"/courses/{COURSE}/runs", json={"ec_year": 2019, "batch_year": 2016}).json()["id"]

    first = admin.post(f"/course-runs/{run_id}/dispatch", json={"mode": "auto_register_batch"})
    again = admin.post(f"/course-runs/{run_id}/dispatch", json={"mode": "auto_register_batch"})

    assert first.json()["enrolled_count"] == 1102
    assert again.json()["enrolled_count"] == 0
    assert again.json()["already_enrolled_count"] == 1102
