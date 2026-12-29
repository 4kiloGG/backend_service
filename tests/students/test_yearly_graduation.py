"""Automatic graduation runs once a year, from the last day of Sene (Sene 30 = 7 July)."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient

from core.config import get_settings
from main import app
from utils.ethiopian_calendar import ethiopian_to_gregorian

SECRET = "top-secret-value"


def student(i, batch, status="active"):
    return {"id": f"s-{i}", "user_id": f"u-{i}", "role": "student",
            "account_verified": status, "batch_year": batch}


@pytest.fixture
def db(fake_db, clock, monkeypatch):
    monkeypatch.setenv("CRON_SECRET", SECRET)
    get_settings.cache_clear()
    yield fake_db(
        "services.graduation",
        "security.authz",
        tables={
            "fellowship_settings": [{"key": "program_length_years", "value": 5}],
            # E.C. 2019: Batch 2015 is in its 5th year, Batch 2016 in its 4th.
            "students": [student(1, 2015), student(2, 2015), student(3, 2016), student(4, 2015, "pending")],
        },
    )
    get_settings.cache_clear()


def run(clock, day):
    clock.set(datetime(day.year, day.month, day.day, 3, 0, tzinfo=timezone.utc))
    return TestClient(app).post("/internal/cron/graduation", headers={"X-Cron-Secret": SECRET})


def status(db):
    return {s["id"]: s["account_verified"] for s in db.tables["students"]}


def test_sene_30_is_7_july_every_year():
    assert [ethiopian_to_gregorian(ec, 10, 30) for ec in (2019, 2020, 2021)] == [
        date(2027, 7, 7), date(2028, 7, 7), date(2029, 7, 7),
    ]
    assert ethiopian_to_gregorian(2020, 1, 1) == date(2027, 9, 12)


def test_before_the_end_of_sene_nobody_graduates(db, clock):
    resp = run(clock, date(2027, 7, 6))

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "not_due"
    assert set(status(db).values()) == {"active", "pending"}


def test_from_sene_30_fifth_years_graduate_once(db, clock):
    resp = run(clock, date(2027, 7, 7))

    assert resp.json()["status"] == "graduated"
    assert resp.json()["graduated_count"] == 2
    assert status(db) == {"s-1": "graduated", "s-2": "graduated", "s-3": "active", "s-4": "pending"}
    assert next(s for s in db.tables["students"] if s["id"] == "s-1")["graduated_ec_year"] == 2019

    db.tables["students"].append(student(5, 2015))
    again = run(clock, date(2027, 7, 8))
    assert again.json()["status"] == "already_done"
    assert status(db)["s-5"] == "active"


def test_a_missed_day_is_caught_up_later_in_the_window(db, clock):
    assert run(clock, date(2027, 7, 20)).json()["graduated_count"] == 2


def test_the_cron_secret_is_required(db, clock):
    clock.set(datetime(2027, 7, 7, 3, 0, tzinfo=timezone.utc))
    assert TestClient(app).post("/internal/cron/graduation").status_code == 401
