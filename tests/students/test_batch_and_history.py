"""Q25: Batch on the student, joined_on, computed year_of_study, and batch history (seam 1)."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

import routers.admin.router as admin_router_module
import routers.profile.router as profile_router_module
from main import app
from schemas.registration.student import StudentRegistrationRequest
from services.admin import admin_approve as admin_approve_module
from services.profile.profile_service import ProfileService
from services.registration import registration_service as reg_module
from tests.fakes.supabase import FakeSupabase


def _reg_service(monkeypatch, db):
    class FakeAuth:
        def sign_up(self, _creds):
            return {"user": {"id": "u-new"}, "session": {"access_token": "t"}}

    monkeypatch.setattr(reg_module, "get_supabase_client", lambda: db)
    monkeypatch.setattr(reg_module, "get_auth_client", lambda: SimpleNamespace(auth=FakeAuth()))
    return reg_module.RegistrationService()


def test_registration_stores_batch_year_and_joined_on(monkeypatch, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = FakeSupabase({"students": []})
    svc = _reg_service(monkeypatch, db)
    payload = StudentRegistrationRequest(
        first_name="A",
        last_name="B",
        email="a.ugr-1001-16@aau.edu.et",
        password="Password#1",
        phone="+251911000000",
        department="CS",
        batch_year=2017,
    )

    svc.register_student(payload)

    assert len(db.tables["students"]) == 1
    row = db.tables["students"][0]
    assert row["batch_year"] == 2017
    assert row["joined_on"] == "2026-12-23"


def test_registration_derives_batch_year_from_legacy_academic_year(monkeypatch, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = FakeSupabase({"students": []})
    svc = _reg_service(monkeypatch, db)
    payload = StudentRegistrationRequest(
        first_name="A",
        last_name="B",
        email="b.ugr-1001-16@aau.edu.et",
        password="Password#1",
        phone="+251911000000",
        department="CS",
        academic_year="senior",
    )

    svc.register_student(payload)

    assert db.tables["students"][0]["batch_year"] == 2016
    assert db.tables["students"][0]["joined_on"] == "2026-12-23"


def test_registration_rejects_future_batch_year(monkeypatch, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = FakeSupabase({"students": []})
    svc = _reg_service(monkeypatch, db)
    payload = StudentRegistrationRequest(
        first_name="A",
        last_name="B",
        email="c.ugr-1001-16@aau.edu.et",
        password="Password#1",
        batch_year=2020,
    )

    with pytest.raises(ValueError, match="batch_year_in_future"):
        svc.register_student(payload)


def test_profile_me_computes_year_of_study_across_meskerem_1(monkeypatch, fake_db, clock):
    from utils import jwt as jwt_module

    db = fake_db(
        "services.batch",
        tables={
            "students": [
                {
                    "id": "stu-1",
                    "user_id": "u-1",
                    "phone": "+251911000000",
                    "department": "CS",
                    "gender": "male",
                    "language": "english",
                    "profile_image_path": "profiles/u-1/p.jpg",
                    "batch_year": 2016,
                    "joined_on": "2023-09-12",
                    "account_verified": "active",
                    "role": "student",
                }
            ],
            "student_batch_history": [],
        },
    )
    svc = ProfileService()
    svc.supabase = db
    monkeypatch.setattr(profile_router_module, "service", svc)
    monkeypatch.setattr(jwt_module, "extract_user_id", lambda _t: "u-1")
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda _t: "u-1")
    client = TestClient(app)

    clock.set(datetime(2026, 9, 10, 9, 0, tzinfo=timezone.utc))  # E.C. 2018
    r1 = client.get("/profile/me", headers={"Authorization": "Bearer tok"})
    assert r1.status_code == 200, r1.text
    assert r1.json()["profile"]["year_of_study"] == 3
    assert r1.json()["profile_complete"] is True

    clock.set(datetime(2026, 9, 11, 9, 0, tzinfo=timezone.utc))  # E.C. 2019 (Meskerem 1)
    r2 = client.get("/profile/me", headers={"Authorization": "Bearer tok"})
    assert r2.status_code == 200, r2.text
    assert r2.json()["profile"]["year_of_study"] == 4


def test_profile_patch_allows_setting_batch_once_and_blocks_changes(monkeypatch, fake_db, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.batch",
        tables={
            "students": [
                {
                    "id": "stu-2",
                    "user_id": "u-2",
                    "phone": "+251911000000",
                    "department": "CS",
                    "gender": "female",
                    "language": "amharic",
                    "profile_image_path": "profiles/u-2/p.jpg",
                    "academic_year": "graduate",
                    "batch_year": None,
                    "joined_on": None,
                    "account_verified": "active",
                    "role": "student",
                }
            ],
            "student_batch_history": [],
        },
    )
    svc = ProfileService()
    svc.supabase = db
    monkeypatch.setattr(profile_router_module, "service", svc)
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda _t: "u-2")
    client = TestClient(app)

    # First selection allowed when batch_year is empty
    r1 = client.patch("/profile/me", headers={"Authorization": "Bearer tok"}, json={"batch_year": 2016})
    assert r1.status_code == 200, r1.text
    assert r1.json()["profile"]["batch_year"] == 2016
    assert r1.json()["profile"]["joined_on"] == "2026-12-23"
    assert r1.json()["profile"]["year_of_study"] == 4
    assert len(db.tables["student_batch_history"]) == 1
    assert db.tables["student_batch_history"][0]["reason"] == "self_selected"

    # Subsequent change rejected with 403
    r2 = client.patch("/profile/me", headers={"Authorization": "Bearer tok"}, json={"batch_year": 2017})
    assert r2.status_code == 403
    assert r2.json()["error"]["message"] == "batch_change_requires_admin_or_repeat"

    # Student can read their own batch history
    rh = client.get("/profile/me/batch-history", headers={"Authorization": "Bearer tok"})
    assert rh.status_code == 200, rh.text
    assert [i["to_batch_year"] for i in rh.json()["items"]] == [2016]


def test_admin_pending_and_approve_confirms_batch_and_records_history(monkeypatch, fake_db, login, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.batch",
        tables={
            "students": [
                {
                    "id": "stu-p",
                    "user_id": "u-p",
                    "first_name": "Abebe",
                    "last_name": "Kebede",
                    "email": "abebe@example.com",
                    "phone": "+251911000001",
                    "department": "SE",
                    "academic_year": "junior",
                    "batch_year": 2017,
                    "joined_on": None,
                    "account_verified": "pending",
                    "role": "student",
                }
            ],
            "student_batch_history": [],
        },
    )
    monkeypatch.setattr(admin_approve_module.email_service, "send_approval_email", lambda *a, **k: None)
    monkeypatch.setattr(admin_approve_module.expo_push_service, "send_push_notification", lambda *a, **k: {"message": "ok"})

    svc = admin_approve_module.AdminApprove()
    svc.supabase = db
    svc.notification_service = SimpleNamespace(create_notification_sync=lambda **_k: None)
    monkeypatch.setattr(admin_router_module, "service", svc)

    client = login("admin", "u-admin")

    pend = client.get("/admin/users/pending")
    assert pend.status_code == 200, pend.text
    assert pend.json()[0]["batch_year"] == 2017
    assert pend.json()[0]["year_of_study"] == 3

    appr = client.post("/admin/users/u-p/approve", json={"batch_year": 2018, "joined_on": "2025-09-12"})
    assert appr.status_code == 200, appr.text
    student = db.tables["students"][0]
    assert student["account_verified"] == "active"
    assert student["batch_year"] == 2018
    assert student["joined_on"] == "2025-09-12"
    hist = db.tables["student_batch_history"]
    assert len(hist) == 1
    assert hist[0]["reason"] == "initial"
    assert hist[0]["from_batch_year"] == 2017
    assert hist[0]["to_batch_year"] == 2018
    assert hist[0]["changed_by"] == "u-admin"


def test_admin_update_student_batch_and_history_permissions(fake_db, login, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.batch",
        tables={
            "students": [{"id": "stu-9", "user_id": "u-9", "batch_year": 2016, "joined_on": "2023-09-12"}],
            "student_batch_history": [],
        },
    )

    assert login("student").patch("/admin/students/stu-9/batch", json={"batch_year": 2017}).status_code == 403
    assert login("student").get("/admin/students/stu-9/batch-history").status_code == 403

    admin = login("admin", "u-admin")
    assert admin.patch("/admin/students/stu-9/batch", json={"batch_year": 2020}).status_code == 400
    assert admin.patch("/admin/students/missing/batch", json={"batch_year": 2017}).status_code == 404

    upd = admin.patch("/admin/students/stu-9/batch", json={"batch_year": 2017, "note": "Correction"})
    assert upd.status_code == 200, upd.text
    assert upd.json() == {
        "student_id": "stu-9",
        "batch_year": 2017,
        "joined_on": "2023-09-12",
        "year_of_study": 3,
    }

    hist = admin.get("/admin/students/stu-9/batch-history")
    assert hist.status_code == 200, hist.text
    item = hist.json()["items"][0]
    assert item["from_batch_year"] == 2016
    assert item["to_batch_year"] == 2017
    assert item["reason"] == "admin_correction"
    assert item["note"] == "Correction"


def test_students_list_filters_by_batch_year(fake_db, login, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    fake_db(
        "services.students",
        tables={
            "students": [
                {"id": "s-1", "first_name": "One", "last_name": "A", "department": "CS", "batch_year": 2016, "joined_on": "2023-09-12"},
                {"id": "s-2", "first_name": "Two", "last_name": "B", "department": "CS", "batch_year": 2018, "joined_on": "2025-09-12"},
            ]
        },
    )

    resp = login("admin").get("/students/", params={"batch_year": 2016})
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == "s-1"
    assert items[0]["batch_year"] == 2016
    assert items[0]["joined_on"] == "2023-09-12"
    assert items[0]["year_of_study"] == 4


def test_registration_refuses_a_batch_older_than_the_program(monkeypatch, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019: Years 1-5 are Batches 2019-2015
    db = FakeSupabase({"students": []})
    svc = _reg_service(monkeypatch, db)
    oldest = StudentRegistrationRequest(first_name="A", last_name="B", email="d.ugr-1001-16@aau.edu.et", password="Password#1", batch_year=2015)
    too_old = StudentRegistrationRequest(first_name="A", last_name="B", email="e.ugr-1001-16@aau.edu.et", password="Password#1", batch_year=2014)

    svc.register_student(oldest)
    with pytest.raises(ValueError, match="batch_year_too_old"):
        svc.register_student(too_old)

    assert [r["batch_year"] for r in db.tables["students"]] == [2015]


def test_admin_created_student_may_have_an_older_batch(monkeypatch, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))
    db = FakeSupabase({"students": []})
    svc = _reg_service(monkeypatch, db)
    monkeypatch.setattr(reg_module, "ensure_member_id", lambda *a, **k: None)
    db.auth = SimpleNamespace(admin=SimpleNamespace(create_user=lambda _p: {"user": {"id": "u-adm"}}))
    svc.supabase = db

    from schemas.registration.student import AdminStudentCreateRequest

    svc.admin_create_student(AdminStudentCreateRequest(first_name="A", last_name="B", email="x@gmail.com", password="Password#1", batch_year=2010))

    assert db.tables["students"][0]["batch_year"] == 2010


def test_profile_batch_selection_only_offers_the_program_years(monkeypatch, fake_db, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db("services.batch", tables={
        "students": [{"id": "stu-3", "user_id": "u-3", "batch_year": None, "joined_on": None,
                      "account_verified": "active", "role": "student"}],
        "student_batch_history": [],
        "fellowship_settings": [],
    })
    svc = ProfileService()
    svc.supabase = db
    monkeypatch.setattr(profile_router_module, "service", svc)
    monkeypatch.setattr(profile_router_module, "extract_user_id", lambda _t: "u-3")
    client = TestClient(app)

    too_old = client.patch("/profile/me", headers={"Authorization": "Bearer tok"}, json={"batch_year": 2000})
    oldest = client.patch("/profile/me", headers={"Authorization": "Bearer tok"}, json={"batch_year": 2015})

    assert too_old.status_code == 400
    assert too_old.json()["error"]["message"] == "batch_year_too_old"
    assert oldest.status_code == 200, oldest.text
    assert db.tables["students"][0]["batch_year"] == 2015
