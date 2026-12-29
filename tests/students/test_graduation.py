"""Q27 / Q28: Graduation, read-only graduate status, yearly wrap, and cross-backend exclusions."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import routers.auth.router as auth_router_module
import routers.profile.router as profile_router_module
import security.authz as authz
from main import app
from schemas.notification import BroadcastTargetType
from services.auth.auth_service import AuthService
from services.courses import list_enrollment_candidates
from services.families import allocation, auto_shuffle, members, shuffle
from services.notifications.broadcast.service import BroadcastService
from services.profile.profile_service import ProfileService


@pytest.fixture
def grad_db(fake_db, clock, monkeypatch):
    clock.set(datetime(2026, 12, 24, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "security.authz",
        "services.graduation",
        "services.attendance_history",
        "services.utils",
        "services.course_runs",
        "services.courses",
        "services.students",
        "services.repeat_requests",
        "services.families.auto_shuffle",
        "services.families.utils",
        "services.families.allocation",
        "services.families.core",
        "services.families.members",
        "services.families.shuffle",
        "services.admin.stats",
        tables={
            "fellowship_settings": [{"key": "program_length_years", "value": 5}],
            "students": [
                {
                    "id": "s-admin",
                    "user_id": "u-admin",
                    "first_name": "Admin",
                    "last_name": "User",
                    "role": "admin",
                    "account_verified": "active",
                    "batch_year": 2015,
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-senior",
                    "user_id": "u-senior",
                    "first_name": "Dawit",
                    "last_name": "Senior",
                    "email": "senior@example.com",
                    "department": "engineering",
                    "gender": "male",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2015,  # Year 5 in E.C. 2019 -> eligible at default 5
                    "joined_on": "2022-09-12",
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-fourth",
                    "user_id": "u-fourth",
                    "first_name": "Hana",
                    "last_name": "Fourth",
                    "email": "fourth@example.com",
                    "department": "science",
                    "gender": "female",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2016,  # Year 4 in E.C. 2019
                    "joined_on": "2023-09-12",
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-fresh",
                    "user_id": "u-fresh",
                    "first_name": "Selam",
                    "last_name": "Fresh",
                    "department": "science",
                    "gender": "female",
                    "role": "student",
                    "account_verified": "active",
                    "batch_year": 2019,  # Year 1 in E.C. 2019
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-grad",
                    "user_id": "u-grad",
                    "first_name": "Abel",
                    "last_name": "Grad",
                    "email": "grad@example.com",
                    "phone": "+251911000000",
                    "department": "engineering",
                    "gender": "male",
                    "role": "student",
                    "account_verified": "graduated",
                    "batch_year": 2014,
                    "joined_on": "2021-09-12",
                    "graduated_at": "2026-07-01T10:00:00+00:00",
                    "graduated_ec_year": 2018,
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-pending",
                    "user_id": "u-pending",
                    "first_name": "P",
                    "last_name": "User",
                    "role": "student",
                    "account_verified": "pending",
                    "batch_year": 2019,
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
                {
                    "id": "s-grad-fresh",
                    "user_id": "u-grad-fresh",
                    "first_name": "Old",
                    "last_name": "Grad",
                    "department": "engineering",
                    "gender": "male",
                    "role": "student",
                    "account_verified": "graduated",
                    "batch_year": 2019,  # edge case: marked graduated despite year 1
                    "updated_at": "2026-12-20T09:00:00+00:00",
                },
            ],
            "courses": [
                {"id": "c-1", "code": "BIB101", "title": "Bible Basics"},
                {"id": "c-2", "code": "HIS201", "title": "Church History"},
            ],
            "course_runs": [
                {"id": "run-1", "course_id": "c-1", "ec_year": 2018, "batch_year": 2014, "status": "completed"},
                {"id": "run-2", "course_id": "c-2", "ec_year": 2019, "batch_year": None, "status": "open"},
            ],
            "course_offerings": [
                {
                    "id": "off-1",
                    "course_id": "c-1",
                    "run_id": "run-1",
                    "label": "Sun",
                    "meeting_day": "sunday",
                    "meeting_time": "09:00:00",
                    "timezone": "UTC",
                    "attendance_window_minutes": 120,
                    "release_offset_minutes": 0,
                    "created_at": "2025-10-01T08:00:00+00:00",
                    "updated_at": "2025-10-01T08:00:00+00:00",
                }
            ],
            "course_weeks": [],
            "course_enrollments": [
                {
                    "id": "en-1",
                    "course_id": "c-1",
                    "run_id": "run-1",
                    "student_id": "s-grad",
                    "enrolled_at": "2025-10-01T09:00:00+00:00",
                    "completed_at": "2026-01-15T09:00:00+00:00",
                },
                {
                    "id": "en-2",
                    "course_id": "c-2",
                    "run_id": "run-2",
                    "student_id": "s-grad",
                    "enrolled_at": "2026-10-01T09:00:00+00:00",
                    "completed_at": None,
                },
            ],
            "attendance": [
                {
                    "id": "att-1",
                    "student_id": "s-grad",
                    "run_id": "run-1",
                    "course_offering_id": "off-1",
                    "week_number": 1,
                    "timestamp": "2025-10-12T09:30:00+00:00",
                    "method": "qr",
                },
                {
                    "id": "att-2",
                    "student_id": "s-grad",
                    "event_id": "ev-1",
                    "timestamp": "2026-11-01T14:00:00+00:00",
                    "method": "qr",
                },
            ],
            "events": [
                {"id": "ev-1", "title": "Autumn Fellowship", "starts_at": "2026-11-01T13:00:00+00:00"}
            ],
            "families": [
                {"id": "fam-old", "code": "F01", "name": "Old Family", "active": True},
                {"id": "fam-new", "code": "F02", "name": "New Family", "active": True},
            ],
            "family_members": [
                {
                    "id": "fm-1",
                    "family_id": "fam-old",
                    "student_id": "s-grad",
                    "role": "member",
                    "joined_at": "2022-01-01T00:00:00+00:00",
                    "left_at": "2024-01-01T00:00:00+00:00",
                },
                {
                    "id": "fm-2",
                    "family_id": "fam-new",
                    "student_id": "s-grad",
                    "role": "member",
                    "joined_at": "2024-01-02T00:00:00+00:00",
                    "left_at": None,
                },
            ],
            "leader_candidate_submissions": [
                {"id": "lc-1", "student_id": "s-fourth", "type": "mother"},
                {"id": "lc-2", "student_id": "s-senior", "type": "father"},
                {"id": "lc-3", "student_id": "s-grad", "type": "father"},
            ],
            "student_batch_history": [
                {
                    "id": "bh-1",
                    "student_id": "s-grad",
                    "from_batch_year": None,
                    "to_batch_year": 2014,
                    "joined_on": "2021-09-12",
                    "reason": "backfill",
                    "changed_by": None,
                    "note": None,
                    "created_at": "2026-12-01T00:00:00+00:00",
                }
            ],
            "repeat_year_requests": [],
            "announcements": [],
            "blog_posts": [],
            "leave_requests": [],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _call(user_id: str, method: str, path: str, **kwargs):
    return getattr(TestClient(app), method)(
        path,
        headers={"Authorization": f"Bearer tok-{user_id}"},
        **kwargs,
    )


def test_login_allows_graduated_and_still_refuses_inactive(grad_db, monkeypatch):
    class FakeAuth:
        def __init__(self, uid):
            self.uid = uid

        def sign_in_with_password(self, _creds):
            return SimpleNamespace(
                session=SimpleNamespace(access_token="ACCESS", refresh_token="REFRESH"),
                user=SimpleNamespace(id=self.uid, user_metadata={}),
            )

    orig = auth_router_module.service
    try:
        svc = AuthService.__new__(AuthService)
        svc.supabase = grad_db
        svc.auth_client = SimpleNamespace(auth=FakeAuth("u-grad"))
        auth_router_module.service = svc

        resp = TestClient(app).post("/auth/login", json={"email": "grad@example.com", "password": "pw"})
        assert resp.status_code == 200, resp.text
        assert resp.json()["account_status"] == "graduated"

        svc.auth_client = SimpleNamespace(auth=FakeAuth("u-pending"))
        resp_p = TestClient(app).post("/auth/login", json={"email": "p@example.com", "password": "pw"})
        assert resp_p.status_code == 403
    finally:
        auth_router_module.service = orig


def test_graduated_read_only_enforcement(grad_db, monkeypatch):
    # Allowed reads
    for path in (
        "/attendance/me",
        "/courses/my",
        "/families/me",
        "/profile/me/yearly-wrap",
        "/repeat-requests/me",
        "/announcements/",
        "/events/",
    ):
        resp = _call("u-grad", "get", path)
        assert resp.status_code != 403, f"expected read allowed on {path}, got {resp.status_code}: {resp.text}"

    # Refused open registration list and all writes
    blocked = [
        ("get", "/course-runs/open", {}),
        ("post", "/course-runs/registrations", {"json": {"run_id": "run-2"}}),
        ("post", "/attendance/qr", {"json": {"qr_code": "tok"}}),
        ("post", "/forum/posts", {"json": {"title": "Hi", "body": "Text"}}),
        ("post", "/repeat-requests", {"json": {"reason": "Again"}}),
        ("post", "/families/leave_requests", {"json": {"description": "bye"}}),
    ]
    for method, path, kwargs in blocked:
        resp = _call("u-grad", method, path, **kwargs)
        assert resp.status_code == 403, f"expected 403 on {method} {path}, got {resp.status_code}: {resp.text}"
        assert resp.json()["error"]["message"] == "account_graduated"

    # Defense-in-depth on ProfileService.update_profile (since /profile/me bypasses authz dependency)
    prof_svc = ProfileService()
    prof_svc.supabase = grad_db
    monkeypatch.setattr(profile_router_module, "service", prof_svc)
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda token: token.removeprefix("tok-"))
    patch_resp = _call("u-grad", "patch", "/profile/me", json={"first_name": "Nope"})
    assert patch_resp.status_code == 403
    assert patch_resp.json()["error"]["message"] == "account_graduated"

    # Pending account still refused on yearly-wrap
    pending_wrap = _call("u-pending", "get", "/profile/me/yearly-wrap")
    assert pending_wrap.status_code == 403
    assert pending_wrap.json()["error"]["message"] == "account_not_active"


def test_admin_settings_eligible_run_graduate_and_reinstate(grad_db):
    # Default program length is 5
    settings = _call("u-admin", "get", "/admin/graduation/settings")
    assert settings.status_code == 200
    assert settings.json()["program_length_years"] == 5

    # Validation bounds
    assert _call("u-admin", "patch", "/admin/graduation/settings", json={"program_length_years": 0}).status_code == 422
    assert _call("u-admin", "patch", "/admin/graduation/settings", json={"program_length_years": 11}).status_code == 422

    # At default 5, only s-senior (batch 2015, year 5 in E.C. 2019) is eligible
    elig = _call("u-admin", "get", "/admin/graduation/eligible")
    assert elig.status_code == 200
    assert [i["student_id"] for i in elig.json()["items"]] == ["s-senior"]

    # Update program length to 4 -> s-fourth joins eligible list
    upd = _call("u-admin", "patch", "/admin/graduation/settings", json={"program_length_years": 4})
    assert upd.status_code == 200
    assert upd.json()["program_length_years"] == 4
    elig4 = _call("u-admin", "get", "/admin/graduation/eligible")
    assert {i["student_id"] for i in elig4.json()["items"]} == {"s-senior", "s-fourth"}

    # Optional batch filter
    elig_batch = _call("u-admin", "get", "/admin/graduation/eligible", params={"batch_year": 2016})
    assert [i["student_id"] for i in elig_batch.json()["items"]] == ["s-fourth"]

    # Populate authz cache for u-senior as active
    assert _call("u-senior", "get", "/course-runs/open").status_code == 200

    # Run graduation for s-senior and confirm cache invalidated immediately
    run_resp = _call("u-admin", "post", "/admin/graduation/run", json={"student_ids": ["s-senior", "s-grad", "missing"]})
    assert run_resp.status_code == 200, run_resp.text
    assert run_resp.json()["graduated_student_ids"] == ["s-senior"]
    assert run_resp.json()["skipped_student_ids"] == ["s-grad", "missing"]

    after_grad = _call("u-senior", "get", "/course-runs/open")
    assert after_grad.status_code == 403
    assert after_grad.json()["error"]["message"] == "account_graduated"

    # Individual graduate 409 on already graduated
    assert _call("u-admin", "post", "/admin/students/s-senior/graduate").status_code == 409

    # Reinstate restores active access immediately
    reinstate = _call("u-admin", "post", "/admin/students/s-senior/reinstate")
    assert reinstate.status_code == 200
    assert reinstate.json()["account_status"] == "active"
    assert _call("u-senior", "get", "/course-runs/open").status_code == 200


def test_yearly_wrap_returns_separate_figures_and_history(grad_db):
    wrap = _call("u-grad", "get", "/profile/me/yearly-wrap")
    assert wrap.status_code == 200, wrap.text
    body = wrap.json()
    assert body["account_status"] == "graduated"
    assert body["graduated_ec_year"] == 2018
    assert body["totals"] == {
        "courses_taken": 2,
        "courses_completed": 1,
        "course_sessions_present": 1,
        "events_attended": 1,
    }
    assert body["available_ec_years"] == [2019, 2018]
    assert len(body["families"]) == 2
    assert len(body["batch_history"]) == 1

    # Filtered by single E.C. year
    wrap_2018 = _call("u-grad", "get", "/profile/me/yearly-wrap", params={"ec_year": 2018})
    assert wrap_2018.status_code == 200
    assert [y["ec_year"] for y in wrap_2018.json()["years"]] == [2018]
    assert wrap_2018.json()["years"][0]["courses_completed"] == 1
    assert wrap_2018.json()["years"][0]["events_attended"] == 0


def test_cross_backend_exclusions_and_student_filter(grad_db):
    # 1. auto_shuffle_preview excludes graduated freshmen & graduated leader candidates
    auto_prev = auto_shuffle.auto_shuffle_preview(seed="grad-seed")
    member_ids = [sid for f in auto_prev.families_preview for sid in f.member_ids]
    father_ids = [f.father_id for f in auto_prev.families_preview]
    assert "s-fresh" in member_ids
    assert "s-grad-fresh" not in member_ids
    assert "s-grad" not in father_ids

    # 2. preview_shuffle excludes graduated students from pool
    shuf_prev = shuffle.preview_shuffle(
        shuffle.ShufflePreviewRequest(mother_ids=["s-fourth"], father_ids=["s-senior"], seed="grad-seed")
    )
    shuf_members = {sid for f in shuf_prev.families_preview for sid in f.member_ids}
    assert "s-grad" not in shuf_members
    assert "s-grad-fresh" not in shuf_members
    assert "s-fresh" in shuf_members

    # 3. preview_allocation excludes graduated student with warning
    alloc_prev = allocation.preview_allocation(
        allocation.AllocationPreviewRequest(freshmen_ids=["s-fresh", "s-grad-fresh"], seed="grad-seed")
    )
    added = [sid for f in alloc_prev.families_preview for sid in f.added_freshmen_ids]
    assert "s-fresh" in added
    assert "s-grad-fresh" not in added
    assert any("graduated" in w for w in alloc_prev.warnings)

    # 4. assign_new_student refuses graduated student with 409
    with pytest.raises(HTTPException) as exc:
        members.assign_new_student(members.AssignNewStudentRequest(student_id="s-grad-fresh"))
    assert exc.value.status_code == 409
    assert exc.value.detail == "student_graduated"

    # 5. Enrollment candidates exclude graduated students
    cands = list_enrollment_candidates("c-1", "admin")
    cand_ids = {c.student_id for c in cands.items}
    assert "s-senior" in cand_ids
    assert "s-grad" not in cand_ids
    assert "s-grad-fresh" not in cand_ids

    # 6. Broadcast targets exclude graduated users across target types
    b_svc = BroadcastService()
    b_svc.supabase = grad_db
    for target in (
        BroadcastTargetType.ALL_USERS,
        BroadcastTargetType.STUDENTS,
        BroadcastTargetType.ACTIVE_USERS,
    ):
        ids = b_svc.get_target_user_ids(target)
        assert "u-grad" not in ids
        assert "u-grad-fresh" not in ids
        assert "u-senior" in ids

    spec_ids = b_svc.get_target_user_ids(BroadcastTargetType.SPECIFIC_USERS, ["u-senior", "u-grad"])
    assert spec_ids == ["u-senior"]

    # 7. Admin stats excludes graduated students from active_students
    stats_resp = _call("u-admin", "get", "/admin/stats")
    assert stats_resp.status_code == 200
    assert stats_resp.json()["active_students"] == 3  # s-senior, s-fourth, s-fresh

    # 8. Students list supports account_status filter and returns account_status/graduated_ec_year
    list_resp = _call("u-admin", "get", "/students/", params={"account_status": "graduated"})
    assert list_resp.status_code == 200
    items = list_resp.json()["items"]
    assert {i["id"] for i in items} == {"s-grad", "s-grad-fresh"}
    by_id = {i["id"]: i for i in items}
    assert by_id["s-grad"]["account_status"] == "graduated"
    assert by_id["s-grad"]["graduated_ec_year"] == 2018


def test_only_students_can_be_graduated(grad_db):
    run = _call("u-admin", "post", "/admin/graduation/run", json={"student_ids": ["s-admin", "s-senior"]})
    assert run.status_code == 200, run.text
    assert run.json()["graduated_student_ids"] == ["s-senior"]
    assert run.json()["skipped_student_ids"] == ["s-admin"]

    one = _call("u-admin", "post", "/admin/students/s-admin/graduate")
    assert one.status_code == 409, one.text
    assert next(s for s in grad_db.tables["students"] if s["id"] == "s-admin")["account_verified"] == "active"
