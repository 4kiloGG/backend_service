"""Tests for Q36 reporting system (templates, 5 data sources, PDF/CSV/XLSX with Amharic + stamp footer, scheduling, RBAC)."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import security.authz as authz
from main import app
from services.notifications.tasks import run_scheduled_reports as celery_run_scheduled_reports

NOW = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
STAMP = NOW.isoformat()


@pytest.fixture
def reports_db(fake_db, clock, monkeypatch):
    clock.set(NOW)
    db = fake_db(
        "security.authz",
        "services.reports.service",
        "services.attendance_analytics",
        tables={
            "students": [
                {
                    "id": "s-admin",
                    "user_id": "u-admin",
                    "role": "admin",
                    "account_verified": "active",
                    "first_name": "Dawit",
                    "last_name": "Tesfaye",
                    "member_id": "GG-2016-0001",
                    "batch_year": 2016,
                    "joined_on": "2023-10-01",
                    "department": "CS",
                },
                {
                    "id": "s-abebe",
                    "user_id": "u-abebe",
                    "role": "student",
                    "account_verified": "active",
                    "first_name": "አበበ",
                    "last_name": "ከበደ",
                    "member_id": "GG-2017-0002",
                    "batch_year": 2017,
                    "joined_on": "2024-10-01",
                    "department": "SE",
                    "telegram_username": "@abebe_k",
                },
                {
                    "id": "s-selam",
                    "user_id": "u-selam",
                    "role": "student",
                    "account_verified": "active",
                    "first_name": "Selam",
                    "last_name": "Bekele",
                    "member_id": "GG-2017-0003",
                    "batch_year": 2017,
                    "joined_on": "2024-10-01",
                    "department": "EE",
                },
                {
                    "id": "s-grad",
                    "user_id": "u-grad",
                    "role": "student",
                    "account_verified": "graduated",
                    "first_name": "Yonas",
                    "last_name": "Alemu",
                    "member_id": "GG-2014-0004",
                    "batch_year": 2014,
                    "joined_on": "2021-10-01",
                    "graduated_ec_year": 2018,
                    "department": "CE",
                },
            ],
            "courses": [
                {"id": "c-1", "code": "GG-101", "title": "መሠረተ ሃይማኖት (Doctrine)"},
            ],
            "course_runs": [
                {
                    "id": "r-1",
                    "course_id": "c-1",
                    "ec_year": 2019,
                    "batch_year": 2017,
                    "starts_on": "2026-09-15",
                    "ends_on": "2027-01-30",
                    "extended_until": None,
                    "status": "open",
                }
            ],
            "course_enrollments": [
                {"id": "en-1", "run_id": "r-1", "course_id": "c-1", "student_id": "s-abebe", "completed_at": None},
                {"id": "en-2", "run_id": "r-1", "course_id": "c-1", "student_id": "s-selam", "completed_at": STAMP},
            ],
            "course_offerings": [
                {
                    "id": "off-1",
                    "run_id": "r-1",
                    "course_id": "c-1",
                    "label": "Morning",
                    "meeting_day": "thursday",
                    "meeting_time": "08:00:00",
                    "timezone": "Africa/Addis_Ababa",
                    "attendance_window_minutes": 60,
                    "release_offset_minutes": 0,
                    "created_at": STAMP,
                    "updated_at": STAMP,
                }
            ],
            "course_weeks": [
                {
                    "id": "wk-1",
                    "offering_id": "off-1",
                    "week_number": 1,
                    "title": "Week 1",
                    "released_at": "2026-10-01T08:00:00+00:00",
                    "is_published": True,
                    "created_at": STAMP,
                },
            ],
            "event_types": [
                {"id": "et-1", "slug": "fellowship", "name": "Fellowship", "active": True},
            ],
            "events": [
                {
                    "id": "ev-1",
                    "title": "ጊቢ ጉባኤ Opening",
                    "event_type_id": "et-1",
                    "starts_at": "2026-10-10T10:00:00+00:00",
                    "ends_at": "2026-10-10T12:00:00+00:00",
                    "location": "Main Hall",
                }
            ],
            "attendance": [
                {
                    "id": "att-1",
                    "student_id": "s-abebe",
                    "run_id": "r-1",
                    "offering_id": "off-1",
                    "week_number": 1,
                    "timestamp": "2026-10-01T09:00:00+00:00",
                    "method": "qr",
                },
                {
                    "id": "att-2",
                    "student_id": "s-abebe",
                    "event_id": "ev-1",
                    "timestamp": "2026-10-10T10:15:00+00:00",
                    "method": "qr",
                },
            ],
            "families": [
                {"id": "fam-1", "code": "F-01", "name": "ቅዱስ ጊዮርጊስ", "active": True},
            ],
            "family_members": [
                {"id": "fm-1", "family_id": "fam-1", "student_id": "s-abebe", "role": "father", "left_at": None},
                {"id": "fm-2", "family_id": "fam-1", "student_id": "s-selam", "role": "mother", "left_at": None},
                {"id": "fm-3", "family_id": "fam-1", "student_id": "s-grad", "role": "member", "left_at": STAMP},
            ],
            "report_templates": [],
            "report_archives": [],
        },
    )
    monkeypatch.setattr(authz, "extract_user_id", lambda token: token.removeprefix("tok-"))
    authz._CACHE.clear()
    app.dependency_overrides.clear()
    yield db
    authz._CACHE.clear()


def _req(method: str, path: str, user_id: str | None = "u-admin", **kwargs):
    client = TestClient(app)
    headers = dict(kwargs.pop("headers", {}))
    if user_id:
        headers["Authorization"] = f"Bearer tok-{user_id}"
    return client.request(method, path, headers=headers, **kwargs)


def test_rbac_and_data_sources(reports_db):
    assert _req("GET", "/admin/reports/data-sources", user_id=None).status_code == 401
    assert _req("GET", "/admin/reports/data-sources", user_id="u-abebe").status_code == 403
    assert _req("GET", "/admin/reports/templates", user_id="u-abebe").status_code == 403
    assert _req("GET", "/admin/reports/archives", user_id="u-abebe").status_code == 403

    resp = _req("GET", "/admin/reports/data-sources")
    assert resp.status_code == 200
    sources = {s["key"]: s for s in resp.json()}
    assert set(sources.keys()) == {"attendance", "students", "courses", "families", "events"}

    # Q30: attendance source must keep separate figures (no combined score / rank)
    att_cols = {c["key"] for c in sources["attendance"]["columns"]}
    assert "course_attendance_rate_pct" in att_cols
    assert "event_attendance_rate_pct" in att_cols
    assert "score" not in att_cols
    assert "combined_score" not in att_cols
    assert "rank" not in att_cols


def test_template_crud_and_validation(reports_db):
    # schedule_enabled without frequency -> 422
    bad_sched = _req(
        "POST",
        "/admin/reports/templates",
        json={"name": "Bad", "data_source": "students", "schedule_enabled": True},
    )
    assert bad_sched.status_code == 422

    # unknown column -> 422
    bad_col = _req(
        "POST",
        "/admin/reports/templates",
        json={"name": "Bad Col", "data_source": "students", "columns": ["nonexistent_col"]},
    )
    assert bad_col.status_code == 422

    created = _req(
        "POST",
        "/admin/reports/templates",
        json={
            "name": "የአቴንዳንስ ሪፖርት",
            "data_source": "attendance",
            "columns": ["member_id", "full_name", "course_meetings_attended", "events_attended"],
            "filters": {"ec_year": 2019},
            "default_format": "pdf",
            "include_stamp_footer": True,
            "footer_organization": "ጊቢ ጉባኤ",
            "footer_prepared_by": "Dawit",
            "footer_approved_by": "Admin",
            "schedule_frequency": "weekly",
            "schedule_enabled": True,
        },
    )
    assert created.status_code == 201
    tpl = created.json()
    assert tpl["next_run_at"] is not None

    listed = _req("GET", "/admin/reports/templates")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = _req(
        "PATCH",
        f"/admin/reports/templates/{tpl['id']}",
        json={"default_format": "xlsx", "schedule_enabled": False},
    )
    assert patched.status_code == 200
    assert patched.json()["default_format"] == "xlsx"
    assert patched.json()["next_run_at"] is None

    deleted = _req("DELETE", f"/admin/reports/templates/{tpl['id']}")
    assert deleted.status_code == 204
    assert _req("GET", "/admin/reports/templates").json() == []


@pytest.mark.parametrize("source", ["attendance", "students", "courses", "families", "events"])
@pytest.mark.parametrize("fmt", ["csv", "xlsx", "pdf"])
def test_generate_and_download_all_sources_and_formats(reports_db, source, fmt):
    gen = _req(
        "POST",
        "/admin/reports/generate",
        json={
            "title": f"ጊቢ ጉባኤ {source} report",
            "data_source": source,
            "format": fmt,
            "include_stamp_footer": True,
            "footer_organization": "Gibi Gubae — ጊቢ ጉባኤ",
            "footer_prepared_by": "አበበ ከበደ",
            "footer_approved_by": "Dawit",
        },
    )
    assert gen.status_code == 201, gen.text
    archive = gen.json()
    assert archive["data_source"] == source
    assert archive["format"] == fmt
    assert archive["include_stamp_footer"] is True
    assert archive["trigger_source"] == "manual"
    assert archive["row_count"] >= 1
    assert "content_base64" not in archive

    dl = _req("GET", f"/admin/reports/archives/{archive['id']}/download")
    assert dl.status_code == 200
    raw = dl.content
    actual_sha = hashlib.sha256(raw).hexdigest()
    assert dl.headers["x-report-sha256"] == actual_sha == archive["sha256"]
    assert len(raw) == archive["byte_size"]

    if fmt == "csv":
        assert raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        assert "ጊቢ ጉባኤ" in text
        assert "Official Stamp" in text
        assert "አበበ ከበደ" in text
    elif fmt == "xlsx":
        wb = load_workbook(io.BytesIO(raw))
        ws = wb.active
        values = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value is not None]
        joined = "\n".join(values)
        assert "ጊቢ ጉባኤ" in joined
        assert "Official Stamp" in joined
    elif fmt == "pdf":
        assert raw.startswith(b"%PDF-")
        assert b"NotoSansEthiopic" in raw


def test_families_counts_only_active_and_attendance_excludes_graduated(reports_db):
    # Families CSV must show 2 active members (not 3 including left_at row)
    fam_gen = _req("POST", "/admin/reports/generate", json={"data_source": "families", "format": "csv"})
    assert fam_gen.status_code == 201
    fam_csv = _req("GET", f"/admin/reports/archives/{fam_gen.json()['id']}/download").content.decode("utf-8-sig")
    assert "ቅዱስ ጊዮርጊስ" in fam_csv
    assert ",Yes,2," in fam_csv
    assert "አበበ ከበደ" in fam_csv
    assert "Selam Bekele" in fam_csv

    # Attendance CSV excludes graduated student Yonas Alemu & keeps separate figures
    att_gen = _req("POST", "/admin/reports/generate", json={"data_source": "attendance", "format": "csv"})
    assert att_gen.status_code == 201
    att_csv = _req("GET", f"/admin/reports/archives/{att_gen.json()['id']}/download").content.decode("utf-8-sig")
    assert "Yonas Alemu" not in att_csv
    assert "Selam Bekele" in att_csv
    assert "አበበ ከበደ" in att_csv
    assert "Course Rate (%)" in att_csv
    assert "Event Rate (%)" in att_csv


def test_scheduled_reports_execution(reports_db, clock):
    created = _req(
        "POST",
        "/admin/reports/templates",
        json={
            "name": "Daily Attendance Snapshot",
            "data_source": "attendance",
            "default_format": "csv",
            "schedule_frequency": "daily",
            "schedule_enabled": True,
        },
    ).json()
    # Force next_run_at into the past so it is due now
    reports_db.table("report_templates").update({"next_run_at": "2026-12-24T09:00:00+00:00"}).eq("id", created["id"]).execute()

    first = _req("POST", "/admin/reports/run-scheduled")
    assert first.status_code == 200
    body = first.json()
    assert body["executed_count"] == 1
    assert body["archives"][0]["trigger_source"] == "scheduled"
    assert body["archives"][0]["template_id"] == created["id"]

    # Immediate re-run executes 0 because next_run_at was advanced
    second = celery_run_scheduled_reports()
    assert second["executed_count"] == 0

    # Confirm archive list & single detail endpoint
    archives = _req("GET", "/admin/reports/archives?data_source=attendance").json()
    assert len(archives) == 1
    detail = _req("GET", f"/admin/reports/archives/{archives[0]['id']}")
    assert detail.status_code == 200
    assert detail.json()["sha256"] == body["archives"][0]["sha256"]


# --- Attendance source: graduate option, bulk queries, more than 1,000 students ---------------

from services.reports.data_sources import fetch_report_rows  # noqa: E402
from tests.fakes.supabase import FakeSupabase  # noqa: E402


def _attendance_rows(db, **filters):
    _, rows = fetch_report_rows(db, "attendance", None, filters)
    return {r["full_name"]: r for r in rows}


def test_attendance_figures_match_the_student_history(reports_db):
    rows = _attendance_rows(reports_db)
    abebe, selam = rows["አበበ ከበደ"], rows["Selam Bekele"]
    assert (abebe["course_runs_enrolled"], abebe["course_meetings_held"], abebe["course_meetings_attended"]) == (1, 1, 1)
    assert (abebe["events_held"], abebe["events_attended"], abebe["event_attendance_rate_pct"]) == (1, 1, 100.0)
    assert (selam["course_meetings_held"], selam["course_meetings_attended"], selam["course_attendance_rate_pct"]) == (1, 0, 0.0)


def test_graduates_are_counted_for_past_years_and_optional_otherwise(reports_db):
    assert "Yonas Alemu" in _attendance_rows(reports_db, ec_year=2018)
    assert "Yonas Alemu" not in _attendance_rows(reports_db, ec_year=2018, include_graduated=False)
    assert "Yonas Alemu" not in _attendance_rows(reports_db)
    assert "Yonas Alemu" in _attendance_rows(reports_db, include_graduated=True)


def test_attendance_uses_the_same_few_queries_for_any_number_of_students(reports_db, monkeypatch):
    calls = []
    real_table = FakeSupabase.table
    monkeypatch.setattr(FakeSupabase, "table", lambda self, name: calls.append(name) or real_table(self, name))

    _attendance_rows(reports_db)
    few = len(calls)
    reports_db.tables["students"].extend(
        {"id": f"s-x{i}", "user_id": f"u-x{i}", "role": "student", "account_verified": "active",
         "first_name": "X", "last_name": str(i), "batch_year": 2017}
        for i in range(300)
    )
    calls.clear()
    _attendance_rows(reports_db)

    assert len(calls) == few


def test_more_than_1000_students_are_all_reported(reports_db, row_cap):
    reports_db.tables["students"].extend(
        {"id": f"s-y{i:04d}", "user_id": f"u-y{i}", "role": "student", "account_verified": "active",
         "first_name": "Y", "last_name": f"{i:04d}", "batch_year": 2017}
        for i in range(1100)
    )

    assert len(_attendance_rows(reports_db)) == 1100 + 3


def _weekly_template(db, next_run_at=None):
    created = _req("POST", "/admin/reports/templates", json={
        "name": "Weekly", "data_source": "students", "default_format": "csv",
        "schedule_frequency": "weekly", "schedule_enabled": True,
    })
    assert created.status_code == 201, created.text
    row = next(t for t in db.tables["report_templates"] if t["id"] == created.json()["id"])
    row["next_run_at"] = next_run_at
    return row


@pytest.mark.parametrize("next_run_at", [None, STAMP])
def test_overlapping_scheduled_runs_archive_a_report_once(reports_db, after_next_read, next_run_at):
    _weekly_template(reports_db, next_run_at)
    after_next_read("report_templates", celery_run_scheduled_reports)

    second = _req("POST", "/admin/reports/run-scheduled")

    assert second.json()["executed_count"] == 0
    assert len(reports_db.tables["report_archives"]) == 1


def test_a_scheduled_report_that_failed_stays_due(reports_db, monkeypatch):
    import services.reports.service as reports_service

    row = _weekly_template(reports_db, STAMP)

    def broken(*_args, **_kwargs):
        raise RuntimeError("font missing")

    with monkeypatch.context() as patch:
        patch.setattr(reports_service, "render_report", broken)
        with pytest.raises(RuntimeError):
            reports_service.run_scheduled_reports()

    assert row["next_run_at"] == STAMP
    assert reports_service.run_scheduled_reports().executed_count == 1
