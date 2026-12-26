"""Q26: Repeat-year requests, approval, history, family preservation, and course-run eligibility (seam 1)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest


@pytest.fixture
def repeat_db(fake_db, clock):
    clock.set(datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc))  # E.C. 2019
    db = fake_db(
        "services.repeat_requests",
        "services.batch",
        "services.course_runs",
        tables={
            "students": [
                {
                    "id": "stu-1",
                    "user_id": "u-student",
                    "first_name": "Abebe",
                    "last_name": "Kebede",
                    "batch_year": 2016,
                    "joined_on": "2023-09-12",
                    "academic_year": None,
                },
                {
                    "id": "stu-curr",
                    "user_id": "u-curr",
                    "first_name": "Fresh",
                    "last_name": "Man",
                    "batch_year": 2019,
                    "joined_on": "2026-09-12",
                },
                {
                    "id": "stu-nobatch",
                    "user_id": "u-nobatch",
                    "first_name": "No",
                    "last_name": "Batch",
                    "batch_year": None,
                    "joined_on": None,
                },
            ],
            "repeat_year_requests": [],
            "student_batch_history": [],
            "family_members": [
                {"id": "fm-1", "family_id": "fam-1", "student_id": "stu-1", "role": "member", "left_at": None}
            ],
            "course_runs": [
                {"id": "run-2016", "course_id": "c-1", "ec_year": 2019, "batch_year": 2016, "status": "open"},
                {"id": "run-2017", "course_id": "c-1", "ec_year": 2019, "batch_year": 2017, "status": "open"},
            ],
            "course_enrollments": [],
            "courses": [{"id": "c-1", "code": "BIB101", "title": "Bible Basics"}],
        },
    )
    db.unique("repeat_year_requests", "student_id", where=lambda r: r.get("status") == "pending")
    return db


def test_create_list_cancel_and_validations(repeat_db, login):
    # Cannot request without batch_year
    assert login("student", "u-nobatch").post("/repeat-requests", json={"reason": "need"}).status_code == 400
    # Cannot repeat current-year batch (2019 -> 2020 is in the future)
    assert login("student", "u-curr").post("/repeat-requests", json={"reason": "hard"}).status_code == 400

    stu = login("student", "u-student")
    created = stu.post("/repeat-requests", json={"reason": "Missed semester"})
    assert created.status_code == 200, created.text
    req_id = created.json()["id"]
    assert created.json()["from_batch_year"] == 2016
    assert created.json()["to_batch_year"] == 2017
    assert created.json()["status"] == "pending"

    # Duplicate pending refused
    assert stu.post("/repeat-requests", json={"reason": "again"}).status_code == 409

    # List mine
    mine = stu.get("/repeat-requests/me")
    assert mine.status_code == 200
    assert [i["id"] for i in mine.json()["items"]] == [req_id]

    # Another student cannot cancel
    assert login("student", "u-curr").post(f"/repeat-requests/{req_id}/cancel").status_code == 403

    # Owner cancels
    stu = login("student", "u-student")
    cancelled = stu.post(f"/repeat-requests/{req_id}/cancel")
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"

    # Cannot cancel again
    assert stu.post(f"/repeat-requests/{req_id}/cancel").status_code == 409


def test_admin_reject_leaves_batch_and_history_unchanged(repeat_db, login):
    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "x"}).json()["id"]

    # Non-admin refused
    assert login("student", "u-student").get("/admin/repeat-requests").status_code == 403
    assert login("student", "u-student").post(
        f"/admin/repeat-requests/{req_id}/decide", json={"decision": "reject"}
    ).status_code == 403

    admin = login("admin", "u-admin")
    listing = admin.get("/admin/repeat-requests", params={"status": "pending"})
    assert listing.status_code == 200
    assert len(listing.json()["items"]) == 1
    assert listing.json()["items"][0]["student_name"] == "Abebe Kebede"

    res = admin.post(
        f"/admin/repeat-requests/{req_id}/decide",
        json={"decision": "reject", "note": "Not eligible"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["request"]["status"] == "rejected"
    assert res.json()["batch_year"] == 2016
    assert repeat_db.tables["students"][0]["batch_year"] == 2016
    assert repeat_db.tables["student_batch_history"] == []

    # Re-deciding refused
    assert admin.post(
        f"/admin/repeat-requests/{req_id}/decide", json={"decision": "approve"}
    ).status_code == 409


def test_admin_approve_moves_batch_keeps_family_and_updates_course_run_eligibility(repeat_db, login):
    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "Retaking year"}).json()["id"]

    res = login("admin", "u-admin").post(
        f"/admin/repeat-requests/{req_id}/decide",
        json={"decision": "approve", "note": "Approved"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["request"]["status"] == "approved"
    assert body["batch_year"] == 2017
    assert body["joined_on"] == "2026-12-23"
    assert body["year_of_study"] == 3

    # History recorded with reason='repeat'
    hist = repeat_db.tables["student_batch_history"]
    assert len(hist) == 1
    assert hist[0]["from_batch_year"] == 2016
    assert hist[0]["to_batch_year"] == 2017
    assert hist[0]["reason"] == "repeat"
    assert hist[0]["changed_by"] == "u-admin"

    # Family membership preserved untouched
    fm = repeat_db.tables["family_members"][0]
    assert fm["family_id"] == "fam-1"
    assert fm["left_at"] is None

    # Immediate course-run registration eligibility switched to Batch 2017
    stu = login("student", "u-student")
    old_run = stu.post("/course-runs/registrations", json={"run_id": "run-2016"})
    assert old_run.status_code == 403
    assert old_run.json()["error"]["message"] == "wrong_batch"

    new_run = stu.post("/course-runs/registrations", json={"run_id": "run-2017"})
    assert new_run.status_code in (200, 201), new_run.text


def test_approving_a_request_whose_batch_has_since_changed_is_refused(repeat_db, login):
    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "x"}).json()["id"]
    repeat_db.tables["students"][0]["batch_year"] = 2017  # an admin corrected the batch meanwhile

    res = login("admin", "u-admin").post(f"/admin/repeat-requests/{req_id}/decide", json={"decision": "approve"})

    assert res.status_code == 409
    assert res.json()["error"]["message"] == "batch_changed_since_request"
    assert repeat_db.tables["students"][0]["batch_year"] == 2017
    assert repeat_db.tables["student_batch_history"] == []


@pytest.mark.parametrize("path,user,body", [
    ("/admin/repeat-requests/{}/decide", ("admin", "u-admin"), {"decision": "reject"}),
    ("/repeat-requests/{}/cancel", ("student", "u-student"), None),
])
def test_a_request_approved_meanwhile_is_not_overwritten(repeat_db, login, after_next_read, path, user, body):
    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "Missed"}).json()["id"]
    row = repeat_db.tables["repeat_year_requests"][0]
    after_next_read("repeat_year_requests", lambda: row.update(status="approved"))

    resp = login(*user).post(path.format(req_id), json=body)

    assert resp.status_code == 409, resp.text
    assert row["status"] == "approved"


def test_approving_a_request_rejected_meanwhile_does_not_move_the_student(repeat_db, login, after_next_read):
    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "Missed"}).json()["id"]
    row = repeat_db.tables["repeat_year_requests"][0]
    after_next_read("repeat_year_requests", lambda: row.update(status="rejected"))

    resp = login("admin", "u-admin").post(f"/admin/repeat-requests/{req_id}/decide", json={"decision": "approve"})

    assert resp.status_code == 409, resp.text
    assert row["status"] == "rejected"
    assert repeat_db.tables["students"][0]["batch_year"] == 2016
    assert repeat_db.tables["student_batch_history"] == []


def test_a_failed_approval_leaves_the_request_pending(repeat_db, login, monkeypatch):
    import services.repeat_requests as repeat_requests

    req_id = login("student", "u-student").post("/repeat-requests", json={"reason": "Missed"}).json()["id"]

    def broken(*_args, **_kwargs):
        raise RuntimeError("database down")

    monkeypatch.setattr(repeat_requests, "record_batch_change", broken)
    with pytest.raises(RuntimeError):
        login("admin", "u-admin").post(f"/admin/repeat-requests/{req_id}/decide", json={"decision": "approve"})

    assert repeat_db.tables["repeat_year_requests"][0]["status"] == "pending"
    assert repeat_db.tables["students"][0]["batch_year"] == 2016
