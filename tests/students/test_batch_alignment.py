"""Consistency tests ensuring batch_year and year_of_study work across auth, families, and courses."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from schemas.auth.auth import AuthLoginRequest
from schemas.family import ShufflePreviewRequest
from services.auth import auth_service as auth_module
from services.families import auto_shuffle, shuffle
from services.profile.profile_service import ProfileService
from tests.fakes.supabase import FakeSupabase


def _stub_auth_client(user_id="u-1"):
    session = {"access_token": "A1", "refresh_token": "R1"}
    user = {"id": user_id, "user_metadata": {"role": "student"}}
    return SimpleNamespace(
        auth=SimpleNamespace(
            sign_in_with_password=lambda _creds: {"session": session, "user": user},
            refresh_session=lambda _tok: {"session": session, "user": user, "error": None},
        )
    )


def test_auth_login_and_refresh_mark_batch_year_profile_complete(monkeypatch):
    db = FakeSupabase({
        "students": [{
            "id": "s-1",
            "user_id": "u-1",
            "phone": "+251911000000",
            "department": "CS",
            "academic_year": None,
            "batch_year": 2016,
            "gender": "female",
            "language": "amharic",
            "profile_image_path": "u/1.jpg",
            "account_verified": "active",
            "role": "student",
        }]
    })
    monkeypatch.setattr(auth_module, "get_supabase_client", lambda: db)
    monkeypatch.setattr(auth_module, "get_auth_client", lambda: _stub_auth_client("u-1"))

    svc = auth_module.AuthService()
    login_res = svc.login(AuthLoginRequest(email="a@example.com", password="secret"))
    refresh_res = svc.refresh("R1")

    assert login_res["profile_complete"] is True
    assert refresh_res["profile_complete"] is True


def test_sign_in_and_profile_agree_that_a_missing_photo_is_incomplete(monkeypatch):
    student = {
        "id": "s-1", "user_id": "u-1", "phone": "+251911000000", "department": "CS", "batch_year": 2016,
        "gender": "female", "language": "amharic", "profile_image_path": None,
        "account_verified": "active", "role": "student",
    }
    monkeypatch.setattr(auth_module, "get_supabase_client", lambda: FakeSupabase({"students": [student]}))
    monkeypatch.setattr(auth_module, "get_auth_client", lambda: _stub_auth_client("u-1"))

    svc = auth_module.AuthService()

    assert svc.login(AuthLoginRequest(email="a@example.com", password="secret"))["profile_complete"] is False
    assert svc.refresh("R1")["profile_complete"] is False
    assert ProfileService.is_complete(student) is False


def test_auto_shuffle_uses_batch_year_and_ignores_departed_members(fake_db, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    fake_db(
        auto_shuffle,
        tables={
            "students": [
                {"id": "new-1", "department": "CS", "batch_year": 2019, "academic_year": None, "gender": "male"},
                {"id": "left-1", "department": "CS", "batch_year": 2019, "academic_year": None, "gender": "female"},
                {"id": "assigned-1", "department": "CS", "batch_year": 2019, "academic_year": None, "gender": "male"},
                {"id": "older-1", "department": "CS", "batch_year": 2017, "academic_year": None, "gender": "male"},
                {"id": "mum-1", "department": "Math", "batch_year": 2017, "academic_year": None, "gender": "female"},
                {"id": "dad-1", "department": "Math", "batch_year": 2017, "academic_year": None, "gender": "male"},
            ],
            "leader_candidate_submissions": [
                {"student_id": "mum-1", "type": "mother"},
                {"student_id": "dad-1", "type": "father"},
            ],
            "family_members": [
                {"student_id": "assigned-1", "role": "member", "left_at": None},
                {"student_id": "left-1", "role": "member", "left_at": "2026-10-01T00:00:00+00:00"},
                {"student_id": "mum-1", "role": "mother", "left_at": "2026-10-01T00:00:00+00:00"},
            ],
        },
    )

    preview = auto_shuffle.auto_shuffle_preview(seed="batch-seed")
    assert len(preview.families_preview) == 1
    fam = preview.families_preview[0]
    assert sorted(fam.member_ids) == ["left-1", "new-1"]
    assert fam.academic_year_mix == {"Batch 2019": 2}


def test_shuffle_preview_groups_by_batch_label(fake_db, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    fake_db(
        shuffle,
        "services.families.utils",
        "services.families.core",
        tables={
            "students": [
                {"id": "mum-1", "department": "Math", "batch_year": 2017, "academic_year": None},
                {"id": "dad-1", "department": "Math", "batch_year": 2017, "academic_year": None},
                {"id": "stu-1", "department": "CS", "batch_year": 2018, "academic_year": None},
                {"id": "stu-2", "department": "CS", "batch_year": 2019, "academic_year": None},
            ],
            "families": [],
        },
    )

    preview = shuffle.preview_shuffle(
        ShufflePreviewRequest(mother_ids=["mum-1"], father_ids=["dad-1"], apostle_ids=[], seed="s1")
    )
    assert preview.families_preview[0].academic_year_mix == {"Batch 2018": 1, "Batch 2019": 1}


def test_course_enrollments_and_candidates_expose_and_filter_by_batch(fake_db, login, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    fake_db(
        "services.courses",
        tables={
            "courses": [{"id": "c-1", "code": "BIB101", "title": "Bible"}],
            "course_enrollments": [
                {"id": "e-1", "course_id": "c-1", "student_id": "s-1", "enrolled_at": "2026-12-01T00:00:00+00:00"},
                {"id": "e-2", "course_id": "c-1", "student_id": "s-2", "enrolled_at": "2026-12-02T00:00:00+00:00"},
            ],
            "students": [
                {"id": "s-1", "first_name": "One", "last_name": "A", "department": "CS", "batch_year": 2016, "academic_year": None},
                {"id": "s-2", "first_name": "Two", "last_name": "B", "department": "CS", "batch_year": None, "academic_year": "freshman"},
                {"id": "s-3", "first_name": "Three", "last_name": "C", "department": "CS", "batch_year": 2016, "academic_year": None},
                {"id": "s-4", "first_name": "Four", "last_name": "D", "department": "CS", "batch_year": 2018, "academic_year": None},
            ],
        },
    )

    admin = login("admin")

    all_enr = admin.get("/courses/c-1/enrollments")
    assert all_enr.status_code == 200, all_enr.text
    by_id = {i["student_id"]: i for i in all_enr.json()["items"]}
    assert by_id["s-1"]["batch_year"] == 2016 and by_id["s-1"]["year_of_study"] == 4
    assert by_id["s-2"]["batch_year"] == 2019 and by_id["s-2"]["year_of_study"] == 1

    by_batch = admin.get("/courses/c-1/enrollments", params={"batch": "2016"})
    assert [i["student_id"] for i in by_batch.json()["items"]] == ["s-1"]

    by_legacy = admin.get("/courses/c-1/enrollments", params={"batch": "freshman"})
    assert [i["student_id"] for i in by_legacy.json()["items"]] == ["s-2"]

    cands = admin.get("/courses/c-1/enrollment-candidates", params={"batch": "2016"})
    assert cands.status_code == 200, cands.text
    assert len(cands.json()["items"]) == 1
    assert cands.json()["items"][0]["student_id"] == "s-3"
    assert cands.json()["items"][0]["batch_year"] == 2016
    assert cands.json()["items"][0]["year_of_study"] == 4
