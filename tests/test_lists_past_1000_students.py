"""Lists that cover every student keep working past PostgREST's 1,000 rows per request.

Seam 1: HTTP routes, the in-memory database capped at 1,000 rows (``row_cap``) and a
signed-in admin. Each test has 1,205 students.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

import services.notifications.orchestrator as orchestrator
from services.notifications.broadcast.service import broadcast_service

N = 1205
STAMP = "2026-09-11T00:00:00+00:00"
COURSE = "c0000000-0000-0000-0000-000000000001"
NOTIFIED = ("services.announcements", "services.blog", "services.events")


def sid(n):
    return f"00000000-0000-0000-0000-{n:012d}"


def students(n=N):
    return [{"id": sid(i), "user_id": f"u-{i}", "first_name": "Student", "last_name": f"No{i:05d}", "role": "student",
             "department": "cs", "batch_year": 2019, "gender": "male" if i % 2 else "female",
             "account_verified": "active", "created_at": STAMP} for i in range(1, n + 1)]


pytestmark = pytest.mark.usefixtures("row_cap", "clock")


# Who gets notified ------------------------------------------------------------


@pytest.fixture
def notified(fake_db, monkeypatch):
    """Recipients of each notification, by the orchestrator method that sent it."""
    db = fake_db(*NOTIFIED, tables={"students": students(), "announcements": [], "blog_posts": [], "events": [],
                                    "event_types": [], "event_reminder_logs": []})
    db.defaults("announcements", updated_at=STAMP)
    db.defaults("blog_posts", updated_at=STAMP)
    sent = {}
    for method in ("notify_new_announcement", "notify_event_reminder"):
        monkeypatch.setattr(orchestrator.notification_orchestrator, method,
                            lambda _m=method, **kw: sent.__setitem__(_m, kw["user_ids"]))
    return sent


def test_an_announcement_reaches_every_active_student(notified, login):
    resp = login("admin").post("/announcements/", json={"title": "Fasting starts", "body": "Body"})
    assert resp.status_code == 200, resp.text
    assert len(set(notified["notify_new_announcement"])) == N


def test_an_event_notice_and_its_scheduled_reminder_reach_every_active_student(notified, login, clock):
    admin = login("admin")
    start = clock.now() + timedelta(hours=30)
    resp = admin.post("/events/", json={"title": "Timket", "starts_at": start.isoformat(),
                                        "ends_at": (start + timedelta(hours=2)).isoformat()})
    assert resp.status_code == 200, resp.text
    assert len(set(notified.pop("notify_event_reminder"))) == N

    clock.advance(hours=6, minutes=1)  # the default reminder, one day before, is now due
    assert admin.post("/events/reminders/run").status_code == 200
    assert len(set(notified["notify_event_reminder"])) == N


@pytest.mark.parametrize("target", ["all_users", "students"])
def test_a_broadcast_reaches_every_active_student(fake_db, monkeypatch, target):
    db = fake_db(tables={"students": students()})
    monkeypatch.setattr(broadcast_service, "supabase", db)
    assert len(set(broadcast_service.get_target_user_ids(target))) == N


def test_blog_notices_reach_every_active_student(fake_db):
    from services.blog import _collect_active_user_ids

    db = fake_db(tables={"students": students()})
    assert len(_collect_active_user_ids(db, exclude="u-7")) == N - 1


# Families ---------------------------------------------------------------------


FAMILY_MODULES = ("services.families.auto_shuffle", "services.families.shuffle", "services.families.utils",
                  "services.families.core", "services.families.allocation")


def family_tables(**extra):
    return {"students": students(), "families": [], "family_members": [], "leader_candidate_submissions": [], **extra}


def current_member(n, family_id="f-1", role="member"):
    return {"id": sid(n), "family_id": family_id, "student_id": sid(n), "role": role, "joined_at": STAMP, "left_at": None}


def placed(resp):
    assert resp.status_code == 200, resp.text
    return [s for fam in resp.json()["families_preview"] for s in fam["member_ids"]]


def test_the_yearly_shuffle_places_every_unassigned_first_year(fake_db, login):
    leaders = [{"id": sid(9001), "student_id": sid(1), "type": "mother"}, {"id": sid(9002), "student_id": sid(2), "type": "father"}]
    fake_db(*FAMILY_MODULES, tables=family_tables(leader_candidate_submissions=leaders))
    assert len(set(placed(login("admin").post("/families/auto-shuffle/preview", json={"seed": "s"})))) == N


def test_the_yearly_shuffle_skips_everyone_already_in_a_family(fake_db, login):
    leaders = [{"id": sid(9001), "student_id": sid(1204), "type": "mother"}, {"id": sid(9002), "student_id": sid(1205), "type": "father"}]
    fake_db(*FAMILY_MODULES, tables=family_tables(
        leader_candidate_submissions=leaders, family_members=[current_member(n) for n in range(1, 1203)]))
    assert sorted(placed(login("admin").post("/families/auto-shuffle/preview", json={"seed": "s"}))) == [sid(1203), sid(1204), sid(1205)]


def test_the_manual_shuffle_pool_holds_every_active_student(fake_db, login):
    fake_db(*FAMILY_MODULES, tables=family_tables())
    resp = login("admin").post("/families/shuffle/preview", json={"mother_ids": [sid(1)], "father_ids": [sid(2)], "apostle_ids": []})
    assert len(set(placed(resp))) == N - 2


def test_allocation_counts_every_current_member(fake_db, login):
    fake_db(*FAMILY_MODULES, tables=family_tables(
        families=[{"id": "f-1", "code": "F01", "apostle_id": None, "active": True}],
        family_members=[current_member(n) for n in range(1, 1204)]))
    resp = login("admin").post("/families/allocation/preview", json={
        "freshmen_ids": [sid(n) for n in range(1, N + 1)], "mother_ids": [], "father_ids": [], "apostle_ids": [],
        "allow_new_families": False})
    assert resp.status_code == 200, resp.text
    [family] = resp.json()["families_preview"]
    assert family["current_size_before"] == 1203
    assert sorted(family["added_freshmen_ids"]) == [sid(1204), sid(1205)]


# Courses and approvals ---------------------------------------------------------


def test_enrollment_candidates_search_every_student_and_skip_every_enrolled_one(fake_db, login):
    fake_db("services.courses", tables={
        "students": students(),
        "course_enrollments": [{"id": sid(n), "course_id": COURSE, "student_id": sid(n)} for n in range(1, 1204)],
    })
    admin = login("admin")

    def found(**params):
        resp = admin.get(f"/courses/{COURSE}/enrollment-candidates", params=params)
        assert resp.status_code == 200, resp.text
        return [item["student_id"] for item in resp.json()["items"]]

    assert found() == [sid(1204), sid(1205)]
    assert found(search="No01205") == [sid(1205)]
    assert found(search="No01203") == []  # enrolled


def test_a_course_roster_lists_every_enrollment_newest_first(fake_db, login):
    enrollments = [{"id": sid(n), "course_id": COURSE, "student_id": sid(n), "completed_at": None,
                    "enrolled_at": (datetime(2026, 9, 1, tzinfo=timezone.utc) + timedelta(minutes=n)).isoformat()}
                   for n in range(1, N + 1)]
    fake_db("services.courses", tables={"students": students(), "course_enrollments": enrollments})
    resp = login("admin").get(f"/courses/{COURSE}/enrollments")
    assert resp.status_code == 200, resp.text
    assert [item["student_id"] for item in resp.json()["items"]] == [sid(n) for n in range(N, 0, -1)]


# Scheduled jobs ---------------------------------------------------------------


def test_every_expired_run_is_completed(fake_db, clock):
    from services.course_runs import complete_expired_runs

    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))
    fake_db("services.course_runs", tables={"course_runs": [
        {"id": sid(i), "course_id": COURSE, "status": "open", "ends_on": "2026-12-01"} for i in range(1, N + 1)
    ]})
    assert complete_expired_runs().completed_count == N


def test_reminders_reach_events_past_the_first_1000(fake_db, clock, monkeypatch):
    import services.events as events_service

    now = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    clock.set(now)
    past, soon = (now - timedelta(days=30)).isoformat(), (now + timedelta(hours=3)).isoformat()
    fake_db("services.events", tables={
        "events": [{"id": sid(i), "title": "Old", "starts_at": past} for i in range(1, N)]
        + [{"id": sid(N), "title": "Soon", "starts_at": soon, "reminder_offsets_minutes": [1440]}],
        "students": students(1),
        "event_reminder_logs": [],
    })
    sent = []
    monkeypatch.setattr(events_service.notification_orchestrator, "notify_event_reminder", lambda **kw: sent.append(kw["event_id"]))
    events_service.send_due_event_reminders()
    assert sent == [sid(N)]


def test_scheduled_reports_past_the_first_1000_run(fake_db, clock):
    from services.reports.service import run_scheduled_reports

    now = datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc)
    clock.set(now)
    template = {"name": "R", "data_source": "students", "columns": [], "filters": {}, "default_format": "csv",
                "schedule_enabled": True, "schedule_frequency": "weekly", "include_stamp_footer": False}
    later = (now + timedelta(days=3)).isoformat()
    fake_db("services.reports.service", tables={
        "report_templates": [{**template, "id": sid(i), "next_run_at": later if i < N else None} for i in range(1, N + 1)],
        "report_archives": [], "students": students(1),
    })
    assert run_scheduled_reports().executed_count == 1
