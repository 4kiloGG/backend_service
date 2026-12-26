"""Attendance QR codes are signed and live for one 20-second slot (plus the one before).

Seam 1: HTTP routes, the in-memory database, a signed-in test user and the patched clock.
The offering's window is stubbed open on week 1; the check-in rules are tested in
test_course_check_in.py.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

import services.attendance as attendance_module

OFFERING = "11111111-1111-4111-8111-111111111111"
EVENT = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def db(fake_db, monkeypatch, clock):
    db = fake_db(
        attendance_module,
        tables={
            "course_offerings": [{"id": OFFERING, "course_id": "course-1", "run_id": "run-1"}],
            "course_runs": [{"id": "run-1", "status": "open"}],
            "course_enrollments": [{"id": "e-1", "run_id": "run-1", "student_id": "s-1"}],
            # Live now (the clock is 2026-12-20 09:00 UTC): window 22:00 the day before to 12:00.
            "events": [{"id": EVENT, "starts_at": "2026-12-20T10:00:00+00:00", "ends_at": "2026-12-20T12:00:00+00:00",
                        "qr_opens_at": "2026-12-19T22:00:00+00:00", "qr_closes_at": "2026-12-20T12:00:00+00:00"}],
            "attendance": [],
        },
    )
    monkeypatch.setattr(attendance_module, "get_student_id_by_userid", lambda _uid: "s-1")
    monkeypatch.setattr(
        attendance_module,
        "get_current_session_window",
        lambda *_a, **_k: SimpleNamespace(
            window_open=True,
            window_starts_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            week=SimpleNamespace(week=SimpleNamespace(id="w-1", week_number=1)),
        ),
    )
    return db


def show(login, kind="offering", target=OFFERING, role="qr-moderator"):
    return login(role).get(f"/attendance/qr/{kind}/{target}")


def scan(login, code, **extra):
    return login("student").post("/attendance/qr", json={"qr_code": code, **extra})


def error(resp):
    return resp.json()["error"]["message"]


@pytest.mark.parametrize("role", ["admin", "qr-moderator", "course_manager"])
def test_staff_show_a_signed_offering_qr_with_its_expiry(db, login, clock, role):
    resp = show(login, role=role)
    assert resp.status_code == 200
    body = resp.json()
    kind_and_target = body["payload"].split(".")[:3]
    assert kind_and_target == ["att1", "offering", OFFERING]
    assert body["qr_code"]  # base64 PNG
    # 09:00:00 is the start of a 20-second slot, so this code expires at 09:00:20.
    assert datetime.fromisoformat(body["expires_at"]) == datetime(2026, 12, 20, 9, 0, 20, tzinfo=timezone.utc)


def test_students_cannot_show_a_qr(db, login):
    assert show(login, role="student").status_code == 403


def test_course_managers_cannot_show_an_event_qr(db, login):
    assert show(login, "event", EVENT, role="course_manager").status_code == 403


def test_qr_for_an_unknown_offering_is_404(db, login):
    resp = show(login, target="33333333-3333-4333-8333-333333333333")
    assert resp.status_code == 404
    assert error(resp) == "offering_not_found"


def test_the_qr_changes_every_slot(db, login, clock):
    first = show(login).json()["payload"]
    clock.advance(seconds=20)
    assert show(login).json()["payload"] != first


def test_scanning_the_live_offering_qr_records_attendance(db, login):
    resp = scan(login, show(login).json()["payload"])
    assert resp.status_code == 200
    assert resp.json()["course_offering_id"] == OFFERING
    assert resp.json()["student_id"] == "s-1"
    assert len(db.tables["attendance"]) == 1


def test_scanning_the_live_event_qr_records_attendance(db, login):
    resp = scan(login, show(login, "event", EVENT).json()["payload"])
    assert resp.status_code == 200
    assert resp.json()["event_id"] == EVENT


def test_the_previous_slot_is_still_accepted(db, login, clock):
    code = show(login).json()["payload"]
    clock.advance(seconds=39)  # 09:00:39: one slot later
    assert scan(login, code).status_code == 200


def test_an_older_slot_is_expired(db, login, clock):
    code = show(login).json()["payload"]
    clock.advance(seconds=40)  # 09:00:40: two slots later
    resp = scan(login, code)
    assert resp.status_code == 400
    assert error(resp) == "qr_expired"
    assert db.tables["attendance"] == []


def tamper(code: str) -> str:
    head, sig = code.rsplit(".", 1)
    return f"{head}.{'A' if sig[0] != 'A' else 'B'}{sig[1:]}"


@pytest.mark.parametrize(
    "make_code",
    [
        lambda live: tamper(live),  # bad signature
        lambda live: live.replace(OFFERING, "33333333-3333-4333-8333-333333333333"),  # signed for another offering
        lambda live: live.replace("att1.offering", "att1.event"),  # signed for another kind
        lambda live: f"offering:{OFFERING}",  # old permanent offering code
        lambda live: f"event:{EVENT}",  # old permanent event code
        lambda live: "att1.offering.x",  # wrong shape
        lambda live: "hello",
        lambda live: "",
    ],
)
def test_anything_not_signed_by_us_is_invalid(db, login, make_code):
    resp = scan(login, make_code(show(login).json()["payload"]))
    assert resp.status_code in (400, 422)
    if resp.status_code == 400:
        assert error(resp) == "qr_invalid"
    assert db.tables["attendance"] == []


def test_a_code_from_the_future_is_invalid(db, login, clock):
    clock.advance(seconds=60)
    code = show(login).json()["payload"]
    clock.advance(seconds=-60)
    assert error(scan(login, code)) == "qr_invalid"


@pytest.mark.parametrize("code", ["course:course-1", "run:run-1"])
def test_registration_codes_point_to_registration(db, login, code):
    resp = scan(login, code)
    assert resp.status_code == 400
    assert error(resp) == "course_qr_is_for_registration"


@pytest.mark.parametrize("extra", [{}, {"student_id": ""}, {"student_id": "someone-else"}])
def test_the_student_is_always_the_caller(db, login, extra):
    resp = scan(login, show(login).json()["payload"], **extra)
    assert resp.status_code == 200
    assert resp.json()["student_id"] == "s-1"


@pytest.mark.parametrize("env", ["production", "Production", " PRODUCTION "])
def test_production_refuses_to_start_without_a_qr_secret(monkeypatch, env):
    from pydantic import ValidationError

    from core.config import Settings

    monkeypatch.setenv("SUPABASE_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "x")
    monkeypatch.setenv("ENV", env)
    monkeypatch.delenv("ATTENDANCE_QR_SECRET", raising=False)
    with pytest.raises(ValidationError, match="ATTENDANCE_QR_SECRET"):
        Settings(_env_file=None)
    monkeypatch.setenv("ATTENDANCE_QR_SECRET", "s3cret")
    assert Settings(_env_file=None).effective_attendance_qr_secret == "s3cret"
