"""Q31: Permanent Member IDs (`GG-<joining batch>-<number>`)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

import routers.admin.router as admin_router_module
import routers.profile.router as profile_router_module
import services.admin.admin_approve as admin_approve_module
from services.profile.profile_service import ProfileService


@pytest.fixture
def member_db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.batch",
        "services.repeat_requests",
        "services.students",
        "services.courses",
        "services.graduation",
        "services.attendance_history",
        "services.utils",
        tables={
            "member_id_sequences": [],
            "student_batch_history": [],
            "repeat_year_requests": [],
            "fellowship_settings": [{"key": "program_length_years", "value": 5}],
            "students": [
                {
                    "id": "s-p1",
                    "user_id": "u-p1",
                    "first_name": "One",
                    "last_name": "Pending",
                    "email": "p1@example.com",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2018,  # mistaken batch; admin will confirm 2016
                    "member_id": None,
                },
                {
                    "id": "s-p2",
                    "user_id": "u-p2",
                    "first_name": "Two",
                    "last_name": "Pending",
                    "email": "p2@example.com",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2016,
                    "member_id": None,
                },
                {
                    "id": "s-p3",
                    "user_id": "u-p3",
                    "first_name": "Three",
                    "last_name": "Pending",
                    "email": "p3@example.com",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2017,
                    "member_id": None,
                },
                {
                    "id": "s-nobatch-active",
                    "user_id": "u-nobatch-active",
                    "first_name": "Active",
                    "last_name": "NoBatch",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": None,
                    "member_id": None,
                },
                {
                    "id": "s-nobatch-pending",
                    "user_id": "u-nobatch-pending",
                    "first_name": "Pending",
                    "last_name": "NoBatch",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": None,
                    "member_id": None,
                },
                {
                    "id": "s-senior-noid",
                    "user_id": "u-senior-noid",
                    "first_name": "Legacy",
                    "last_name": "Senior",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2015,
                    "member_id": None,
                },
            ],
            "courses": [{"id": "c-1", "code": "BIB101", "title": "Bible Basics"}],
            "course_runs": [{"id": "r-1", "course_id": "c-1", "ec_year": 2019, "batch_year": None, "status": "open"}],
            "course_offerings": [],
            "course_weeks": [],
            "course_enrollments": [{"id": "e-1", "course_id": "c-1", "run_id": "r-1", "student_id": "s-p1"}],
            "attendance": [],
            "events": [],
            "families": [],
            "family_members": [],
        },
    )

    service = admin_router_module.service
    monkeypatch.setattr(service, "supabase", db)
    monkeypatch.setattr(
        service,
        "notification_service",
        type("N", (), {"create_notification_sync": lambda *a, **k: None})(),
    )
    monkeypatch.setattr(
        admin_approve_module,
        "email_service",
        type("E", (), {"send_approval_email": lambda *a: None, "send_rejection_email": lambda *a: None})(),
    )
    monkeypatch.setattr(
        admin_approve_module.expo_push_service,
        "send_push_notification",
        lambda **_k: {"message": "skipped"},
    )

    prof_svc = ProfileService()
    prof_svc.supabase = db
    monkeypatch.setattr(profile_router_module, "service", prof_svc)
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda token: token.removeprefix("tok-"))
    return db


def test_approval_issues_sequential_ids_using_confirmed_batch(member_db, login):
    admin = login("admin", "u-admin")

    # Admin corrects batch from 2018 -> 2016 on approval: ID uses confirmed batch 2016
    r1 = admin.post("/admin/users/u-p1/approve", json={"batch_year": 2016})
    assert r1.status_code == 200, r1.text
    assert r1.json()["member_id"] == "GG-2016-0001"

    # Second student in batch 2016 gets 0002
    r2 = admin.post("/admin/users/u-p2/approve", json={})
    assert r2.status_code == 200, r2.text
    assert r2.json()["member_id"] == "GG-2016-0002"

    # Different batch starts its own sequence at 0001
    r3 = admin.post("/admin/users/u-p3/approve", json={})
    assert r3.status_code == 200, r3.text
    assert r3.json()["member_id"] == "GG-2017-0001"


def test_repeater_keeps_member_id_and_search_surfaces_match(member_db, login):
    admin = login("admin", "u-admin")
    assert admin.post("/admin/users/u-p1/approve", json={"batch_year": 2016}).json()["member_id"] == "GG-2016-0001"

    # Request and approve repeat year (2016 -> 2017)
    stu = login("student", "u-p1")
    req = stu.post("/repeat-requests", json={"reason": "Repeating"})
    assert req.status_code == 200, req.text
    assert req.json()["member_id"] == "GG-2016-0001"
    req_id = req.json()["id"]

    admin = login("admin", "u-admin")
    dec = admin.post(f"/admin/repeat-requests/{req_id}/decide", json={"decision": "approve"})
    assert dec.status_code == 200, dec.text
    assert dec.json()["batch_year"] == 2017
    assert dec.json()["request"]["member_id"] == "GG-2016-0001"

    # Verify /profile/me, /repeat-requests/me, /profile/me/yearly-wrap
    prof = login("student", "u-p1").get("/profile/me", headers={"Authorization": "Bearer tok-u-p1"})
    assert prof.status_code == 200
    assert prof.json()["profile"]["member_id"] == "GG-2016-0001"
    assert prof.json()["profile"]["batch_year"] == 2017

    wrap = login("student", "u-p1").get("/profile/me/yearly-wrap")
    assert wrap.status_code == 200
    assert wrap.json()["member_id"] == "GG-2016-0001"
    assert wrap.json()["batch_year"] == 2017

    # Search by member_id across admin list, enrollments, and enrollment candidates
    admin = login("admin", "u-admin")
    stu_list = admin.get("/students/", params={"search": "GG-2016-0001"})
    assert stu_list.status_code == 200
    assert [i["id"] for i in stu_list.json()["items"]] == ["s-p1"]
    assert stu_list.json()["items"][0]["member_id"] == "GG-2016-0001"

    enr = admin.get("/courses/c-1/enrollments", params={"search": "GG-2016-0001"})
    assert enr.status_code == 200
    assert [i["student_id"] for i in enr.json()["items"]] == ["s-p1"]
    assert enr.json()["items"][0]["member_id"] == "GG-2016-0001"

    # Give s-p2 a member ID and confirm it appears in enrollment candidates search
    assert admin.post("/admin/users/u-p2/approve", json={}).json()["member_id"] == "GG-2016-0002"
    cands = admin.get("/courses/c-1/enrollment-candidates", params={"search": "GG-2016-0002"})
    assert cands.status_code == 200
    assert [i["student_id"] for i in cands.json()["items"]] == ["s-p2"]
    assert cands.json()["items"][0]["member_id"] == "GG-2016-0002"


def test_self_selected_batch_and_admin_correction_rules(member_db, login):
    # Active student setting batch for the first time gets a member ID immediately
    active_patch = login("student", "u-nobatch-active").patch(
        "/profile/me",
        headers={"Authorization": "Bearer tok-u-nobatch-active"},
        json={"batch_year": 2016},
    )
    assert active_patch.status_code == 200, active_patch.text
    assert active_patch.json()["profile"]["member_id"] == "GG-2016-0001"

    # Pending student setting batch does NOT get a member ID yet
    pending_patch = login("student", "u-nobatch-pending").patch(
        "/profile/me",
        headers={"Authorization": "Bearer tok-u-nobatch-pending"},
        json={"batch_year": 2016},
    )
    assert pending_patch.status_code == 200, pending_patch.text
    assert pending_patch.json()["profile"]["member_id"] is None

    # Admin batch correction preserves existing member_id
    admin = login("admin", "u-admin")
    corr = admin.patch("/admin/students/s-nobatch-active/batch", json={"batch_year": 2017, "note": "Fix"})
    assert corr.status_code == 200, corr.text
    row_active = next(s for s in member_db.tables["students"] if s["id"] == "s-nobatch-active")
    assert row_active["member_id"] == "GG-2016-0001"

    # Admin batch correction issues member_id if active student had none
    corr2 = admin.patch("/admin/students/s-senior-noid/batch", json={"batch_year": 2015, "note": "Set batch"})
    assert corr2.status_code == 200, corr2.text
    row_senior = next(s for s in member_db.tables["students"] if s["id"] == "s-senior-noid")
    assert row_senior["member_id"] == "GG-2015-0001"

    # Eligible graduation list exposes member_id
    elig = admin.get("/admin/graduation/eligible")
    assert elig.status_code == 200
    assert elig.json()["items"][0]["member_id"] == "GG-2015-0001"
