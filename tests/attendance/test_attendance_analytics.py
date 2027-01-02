"""Q30: Attendance analytics & scorecard (separate figures only; no combined score, no ranking)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import security.authz as authz
from main import app


@pytest.fixture
def analytics_db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "security.authz",
        "services.attendance_analytics",
        "services.attendance_history",
        tables={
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
                    "id": "s-cm",
                    "user_id": "u-cm",
                    "first_name": "Course",
                    "last_name": "Manager",
                    "role": "course_manager",
                    "account_verified": "active",
                    "batch_year": 2015,
                },
                {
                    "id": "s-zoe",
                    "user_id": "u-zoe",
                    "first_name": "Zoe",
                    "last_name": "Alpha",
                    "member_id": "GG-2016-0001",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2016,
                },
                {
                    "id": "s-abel",
                    "user_id": "u-abel",
                    "first_name": "Abel",
                    "last_name": "Beta",
                    "member_id": "GG-2016-0002",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2016,
                },
                {
                    "id": "s-grad",
                    "user_id": "u-grad",
                    "first_name": "Grad",
                    "last_name": "Past",
                    "member_id": "GG-2014-0001",
                    "role": "student",
                    "account_verified": "graduated",
                    "batch_year": 2014,
                },
                {
                    "id": "s-pend",
                    "user_id": "u-pend",
                    "first_name": "Pend",
                    "last_name": "User",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2019,
                },
            ],
            "courses": [
                {"id": "c-1", "code": "BIB101", "title": "Bible Basics"},
                {"id": "c-2", "code": "HIS201", "title": "Church History"},
            ],
            "course_runs": [
                {"id": "run-2018", "course_id": "c-1", "ec_year": 2018, "batch_year": 2016, "status": "completed"},
                {"id": "run-2019", "course_id": "c-2", "ec_year": 2019, "batch_year": 2016, "status": "open"},
            ],
            "course_offerings": [],
            "course_weeks": [],
            "course_enrollments": [
                {"id": "e-1", "run_id": "run-2018", "course_id": "c-1", "student_id": "s-zoe", "completed_at": "2026-01-10T09:00:00+00:00"},
                {"id": "e-2", "run_id": "run-2019", "course_id": "c-2", "student_id": "s-zoe", "completed_at": None},
                {"id": "e-3", "run_id": "run-2019", "course_id": "c-2", "student_id": "s-abel", "completed_at": None},
                {"id": "e-4", "run_id": "run-2018", "course_id": "c-1", "student_id": "s-grad", "completed_at": "2026-01-10T09:00:00+00:00"},
            ],
            "events": [
                {"id": "ev-2018", "title": "Past Retreat", "starts_at": "2026-02-01T09:00:00+00:00"},
                {"id": "ev-2019-1", "title": "Autumn Gathering", "starts_at": "2026-10-01T09:00:00+00:00"},
                {"id": "ev-2019-2", "title": "Winter Talk", "starts_at": "2026-11-15T09:00:00+00:00"},
                {"id": "ev-future", "title": "Future Event", "starts_at": "2027-02-01T09:00:00+00:00"},
            ],
            "attendance": [
                # Zoe: 1 session in run-2018, 2 sessions (+1 duplicate) in run-2019
                {"id": "a-1", "student_id": "s-zoe", "run_id": "run-2018", "week_number": 1, "timestamp": "2025-11-01T09:00:00+00:00", "method": "qr"},
                {"id": "a-2", "student_id": "s-zoe", "run_id": "run-2019", "week_number": 1, "timestamp": "2026-10-05T09:00:00+00:00", "method": "qr"},
                {"id": "a-2-dup", "student_id": "s-zoe", "run_id": "run-2019", "week_number": 1, "timestamp": "2026-10-05T09:05:00+00:00", "method": "qr"},
                {"id": "a-3", "student_id": "s-zoe", "run_id": "run-2019", "week_number": 2, "timestamp": "2026-10-12T09:00:00+00:00", "method": "manual"},
                # Abel: 1 session in run-2019 (week 1)
                {"id": "a-4", "student_id": "s-abel", "run_id": "run-2019", "week_number": 1, "timestamp": "2026-10-05T09:00:00+00:00", "method": "qr"},
                # Events (Zoe attended ev-2019-1 + duplicate, ev-2018; Abel attended ev-2019-1)
                {"id": "ae-1", "student_id": "s-zoe", "event_id": "ev-2018", "timestamp": "2026-02-01T09:30:00+00:00", "method": "qr"},
                {"id": "ae-2", "student_id": "s-zoe", "event_id": "ev-2019-1", "timestamp": "2026-10-01T09:30:00+00:00", "method": "qr"},
                {"id": "ae-2-dup", "student_id": "s-zoe", "event_id": "ev-2019-1", "timestamp": "2026-10-01T09:35:00+00:00", "method": "qr", "duplicate_of": "ae-2"},
                {"id": "ae-3", "student_id": "s-abel", "event_id": "ev-2019-1", "timestamp": "2026-10-01T09:30:00+00:00", "method": "qr"},
                {"id": "ae-4", "student_id": "s-grad", "event_id": "ev-2019-1", "timestamp": "2026-10-01T09:30:00+00:00", "method": "qr"},
            ],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _call(user_id: str, path: str, **kwargs):
    return TestClient(app).get(path, headers={"Authorization": f"Bearer tok-{user_id}"}, **kwargs)


def test_my_scorecard_separate_figures_and_access(analytics_db):
    resp = _call("u-zoe", "/attendance/scorecard/me")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["member_id"] == "GG-2016-0001"
    assert "score" not in body and "rank" not in body
    assert body["available_ec_years"] == [2019, 2018]
    assert body["course_attendance"]["courses_registered"] == 2
    assert body["course_attendance"]["courses_completed"] == 1
    assert body["course_attendance"]["sessions_present"] == 3
    assert body["course_attendance"]["sessions_held"] == 3
    assert body["course_attendance"]["attendance_rate_pct"] == 100.0
    assert body["event_attendance"]["events_attended"] == 2
    assert body["event_attendance"]["events_held"] == 3  # excludes future event
    assert body["event_attendance"]["attendance_rate_pct"] == 66.7

    # Year filter
    yr = _call("u-zoe", "/attendance/scorecard/me", params={"ec_year": 2019}).json()
    assert yr["course_attendance"]["courses_registered"] == 1
    assert yr["course_attendance"]["sessions_present"] == 2
    assert yr["event_attendance"]["events_attended"] == 1
    assert yr["event_attendance"]["events_held"] == 2

    # Graduated allowed; pending refused
    assert _call("u-grad", "/attendance/scorecard/me").status_code == 200
    pend = _call("u-pend", "/attendance/scorecard/me")
    assert pend.status_code == 403
    assert pend.json()["error"]["message"] == "account_not_active"


def test_staff_student_scorecard_and_rbac(analytics_db):
    assert _call("u-zoe", "/attendance/scorecard/students/s-abel").status_code == 403
    assert _call("u-cm", "/attendance/scorecard/students/s-abel").status_code == 200
    adm = _call("u-admin", "/attendance/scorecard/students/s-abel")
    assert adm.status_code == 200
    assert adm.json()["member_id"] == "GG-2016-0002"
    assert _call("u-admin", "/attendance/scorecard/students/missing").status_code == 404


def test_run_analytics_deduplicates_and_sorts_alphabetically(analytics_db):
    assert _call("u-zoe", "/attendance/analytics/runs/run-2019").status_code == 403
    resp = _call("u-cm", "/attendance/analytics/runs/run-2019")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["registered_count"] == 2
    assert body["held_weeks"] == 2
    assert body["total_checkins"] == 3  # duplicate ignored
    assert body["average_attendance_rate_pct"] == 75.0
    assert [(w["week_number"], w["present_count"]) for w in body["weeks"]] == [(1, 2), (2, 1)]
    # Alphabetical (Abel before Zoe), NOT ranked by attendance (Zoe had 2, Abel had 1)
    assert [s["student_name"] for s in body["students"]] == ["Abel Beta", "Zoe Alpha"]


def test_overview_separate_totals_and_batch_filter(analytics_db):
    assert _call("u-zoe", "/attendance/analytics/overview").status_code == 403
    resp = _call("u-admin", "/attendance/analytics/overview", params={"ec_year": 2019})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["active_student_count"] == 2  # excludes graduated & pending
    assert body["course_totals"] == {
        "total_runs": 1,
        "total_registrations": 2,
        "total_held_weeks": 2,
        "total_checkins": 3,
    }
    assert body["event_totals"] == {
        "total_events": 3,  # ev-2019-1, ev-2019-2, ev-future (all in E.C. 2019)
        "total_checkins": 3,  # s-zoe (dedup), s-abel, s-grad on ev-2019-1
    }

    # Filtered by batch 2016 excludes s-grad from event check-in count
    b2016 = _call("u-admin", "/attendance/analytics/overview", params={"ec_year": 2019, "batch_year": 2016}).json()
    assert b2016["active_student_count"] == 2
    assert b2016["event_totals"]["total_checkins"] == 2


def _add_big_run_2019(db, n):
    for i in range(n):
        sid = f"s-big{i:04d}"
        db.tables["students"].append({"id": sid, "user_id": f"u-big{i}", "first_name": "Big", "last_name": f"{i:04d}",
                                      "role": "student", "account_verified": "active", "batch_year": 2017})
        db.tables["course_enrollments"].append({"id": f"e-big{i}", "run_id": "run-2019", "course_id": "c-2",
                                                "student_id": sid, "completed_at": None})
        db.tables["attendance"].append({"id": f"a-big{i}", "student_id": sid, "run_id": "run-2019", "week_number": 1,
                                        "timestamp": "2026-10-05T09:00:00+00:00", "method": "qr"})


def test_run_analytics_counts_past_1000_rows(analytics_db, row_cap):
    before = _call("u-admin", "/attendance/analytics/runs/run-2019").json()
    _add_big_run_2019(analytics_db, 1200)

    after = _call("u-admin", "/attendance/analytics/runs/run-2019").json()

    assert after["registered_count"] == before["registered_count"] + 1200
    assert after["total_checkins"] == before["total_checkins"] + 1200
    assert len(after["students"]) == after["registered_count"]


def test_overview_counts_past_1000_rows(analytics_db, row_cap):
    before = _call("u-admin", "/attendance/analytics/overview").json()
    _add_big_run_2019(analytics_db, 1200)

    after = _call("u-admin", "/attendance/analytics/overview").json()

    assert after["active_student_count"] == before["active_student_count"] + 1200
    assert after["course_totals"]["total_checkins"] == before["course_totals"]["total_checkins"] + 1200


def test_overview_for_a_past_year_counts_graduates(analytics_db):
    data = _call("u-admin", "/attendance/analytics/overview?ec_year=2018").json()
    current = _call("u-admin", "/attendance/analytics/overview").json()

    assert data["active_student_count"] == current["active_student_count"] + 1


# Figures count from the day a student started (Q44) ------------------------------------------


@pytest.fixture
def late_db(analytics_db):
    """run-2019 held week 1 on 13 December and week 2 on 20 December. Abel registered in between."""
    t = analytics_db.tables
    t["course_offerings"].append({
        "id": "off-1", "course_id": "c-2", "run_id": "run-2019", "label": "Sunday", "cohort": None,
        "meeting_day": "sunday", "meeting_time": "12:00", "timezone": "Africa/Addis_Ababa",
        "attendance_window_minutes": 60, "release_offset_minutes": 30,
        "created_at": "2026-12-01T00:00:00+00:00", "updated_at": "2026-12-01T00:00:00+00:00",
    })
    for number, day in ((1, 13), (2, 20)):
        t["course_weeks"].append({
            "id": f"w-{number}", "offering_id": "off-1", "week_number": number, "title": f"Week {number}", "notes": None,
            "is_published": True, "released_at": f"2026-12-{day}T08:30:00+00:00", "created_at": "2026-12-01T00:00:00+00:00",
        })
    for row in t["course_enrollments"]:
        row["enrolled_at"] = "2026-12-15T09:00:00+00:00" if row["student_id"] == "s-abel" else "2025-10-01T09:00:00+00:00"
    t["attendance"] = [a for a in t["attendance"] if a["id"] not in ("a-4", "ae-3")]
    for student in t["students"]:
        student["created_at"] = "2026-11-01T09:00:00+00:00" if student["id"] == "s-abel" else "2025-09-15T09:00:00+00:00"
    return analytics_db


def test_run_analytics_count_each_student_from_registration(late_db):
    body = _call("u-cm", "/attendance/analytics/runs/run-2019").json()

    assert [(w["present_count"], w["registered_count"], w["attendance_rate_pct"]) for w in body["weeks"]] == [
        (1, 1, 100.0),
        (1, 2, 50.0),
    ]
    assert [(s["student_name"], s["present_count"], s["held_count"]) for s in body["students"]] == [
        ("Abel Beta", 0, 1),
        ("Zoe Alpha", 2, 2),
    ]
    assert (body["registered_count"], body["held_weeks"]) == (2, 2)
    assert body["average_attendance_rate_pct"] == 66.7


def test_the_scorecard_counts_classes_and_events_from_the_start(late_db):
    body = _call("u-abel", "/attendance/scorecard/me", params={"ec_year": 2019}).json()

    assert body["course_attendance"]["sessions_held"] == 1
    assert body["event_attendance"]["events_held"] == 1  # ev-2019-1 was before the account


def test_an_event_attended_before_the_account_still_counts(late_db):
    late_db.tables["attendance"].append({
        "id": "ae-9", "student_id": "s-abel", "event_id": "ev-2019-1",
        "timestamp": "2026-10-01T09:30:00+00:00", "method": "manual",
    })
    events = _call("u-abel", "/attendance/scorecard/me", params={"ec_year": 2019}).json()["event_attendance"]
    assert (events["events_attended"], events["events_held"]) == (1, 2)


def test_the_attendance_report_agrees_with_the_scorecard(late_db):
    from services.reports.data_sources import fetch_report_rows

    _, rows = fetch_report_rows(late_db, "attendance", None, {"ec_year": 2019})
    figures = {r["full_name"]: (r["course_meetings_held"], r["events_held"]) for r in rows}
    for user, name in (("u-abel", "Abel Beta"), ("u-zoe", "Zoe Alpha")):
        card = _call(user, "/attendance/scorecard/me", params={"ec_year": 2019}).json()
        assert figures[name] == (card["course_attendance"]["sessions_held"], card["event_attendance"]["events_held"])
    assert figures["Abel Beta"] == (1, 1)
