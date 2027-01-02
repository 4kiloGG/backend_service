"""Admins change a person's role and disable or enable accounts (Q43)."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from security import authz


def person(pid, role="student", status="active", **extra):
    return {"id": pid, "user_id": f"u-{pid}", "first_name": pid.title(), "last_name": "Test", "email": f"{pid}@aau.edu.et",
            "role": role, "account_verified": status, "batch_year": 2018, "member_id": None,
            "graduated_at": None, "graduated_ec_year": None, **extra}


@pytest.fixture
def db(fake_db, clock):
    clock.set(datetime(2027, 1, 2, 9, 0, tzinfo=timezone.utc))
    return fake_db("services.admin.accounts", "services.students", tables={
        "students": [
            person("admin", role="admin"),
            person("second", role="admin"),
            person("abel"),
            person("off", role="course_manager", status="disabled"),
            person("waiting", status="pending"),
            person("refused", status="rejected"),
            person("grad", status="graduated", graduated_ec_year=2018),
        ],
        "account_changes": [],
    })


@pytest.fixture
def admin(db, login):
    return login("admin")


def row(db, pid):
    return next(s for s in db.tables["students"] if s["id"] == pid)


def message(resp):
    return resp.json()["error"]["message"]


def test_an_admin_changes_a_role_and_it_is_logged(admin, db):
    resp = admin.patch("/admin/students/abel/role", json={"role": "course_manager", "reason": "Runs the Friday group"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["role"], body["account_status"], body["full_name"]) == ("course_manager", "active", "Abel Test")
    assert row(db, "abel")["role"] == "course_manager"
    [change] = body["changes"]
    assert (change["from_role"], change["to_role"], change["from_status"], change["to_status"]) == ("student", "course_manager", "active", "active")
    assert (change["reason"], change["changed_by_name"]) == ("Runs the Friday group", "Admin Test")
    assert change["created_at"].startswith("2027-01-02T09:00")


def test_disabling_and_enabling(admin, db, clock):
    resp = admin.post("/admin/students/second/disable", json={"reason": "Left the team"})
    assert resp.status_code == 200, resp.text
    assert (resp.json()["account_status"], resp.json()["role"]) == ("disabled", "admin")

    clock.advance(minutes=5)
    resp = admin.post("/admin/students/second/enable")
    assert resp.json()["account_status"] == "active"
    assert [c["to_status"] for c in resp.json()["changes"]] == ["active", "disabled"]  # newest first


def test_a_graduate_is_a_graduate_again_after_enabling(admin, db):
    assert admin.post("/admin/students/grad/disable").json()["account_status"] == "disabled"
    assert admin.post("/admin/students/grad/enable").json()["account_status"] == "graduated"


def test_the_change_works_on_the_persons_next_request(admin, db, monkeypatch):
    authz._CACHE["u-abel"] = ("student", "active", authz._now())
    admin.post("/admin/students/abel/disable")
    assert "u-abel" not in authz._CACHE


def test_old_access_ends_even_when_reading_the_account_back_fails(admin, db, monkeypatch):
    authz._CACHE["u-abel"] = ("student", "active", authz._now())

    def unavailable(*_):
        raise HTTPException(status_code=503, detail="database_unavailable")

    monkeypatch.setattr("services.admin.accounts.get_account", unavailable)
    assert admin.post("/admin/students/abel/disable").status_code == 503
    assert row(db, "abel")["account_verified"] == "disabled"
    assert "u-abel" not in authz._CACHE


def test_asking_for_what_is_already_so_changes_and_logs_nothing(admin, db):
    assert admin.patch("/admin/students/abel/role", json={"role": "student"}).status_code == 200
    assert admin.post("/admin/students/abel/enable").status_code == 200
    assert admin.post("/admin/students/off/disable").status_code == 200
    assert db.tables["account_changes"] == []


@pytest.mark.parametrize("call", [
    lambda c: c.patch("/admin/students/admin/role", json={"role": "student"}),
    lambda c: c.post("/admin/students/admin/disable"),
])
def test_nobody_changes_their_own_account_so_an_admin_always_remains(admin, db, call):
    resp = call(admin)
    assert (resp.status_code, message(resp)) == (409, "cannot_change_own_account")
    assert row(db, "admin")["role"] == "admin" and row(db, "admin")["account_verified"] == "active"


def test_an_admin_who_was_just_demoted_can_change_nobody(admin, db):
    row(db, "admin")["role"] = "student"  # the API may still remember the old role for a few minutes
    resp = admin.patch("/admin/students/second/role", json={"role": "student"})
    assert (resp.status_code, message(resp)) == (403, "insufficient_role")
    assert row(db, "second")["role"] == "admin"


@pytest.mark.parametrize("pid", ["off", "waiting", "refused", "grad"])
def test_only_an_active_person_gets_another_role(admin, db, pid):
    resp = admin.patch(f"/admin/students/{pid}/role", json={"role": "qr-moderator"})
    assert (resp.status_code, message(resp)) == (409, "role_needs_active_account")


@pytest.mark.parametrize("pid", ["waiting", "refused"])
@pytest.mark.parametrize("action", ["disable", "enable"])
def test_an_account_that_was_never_approved_goes_through_approval(admin, db, pid, action):
    before = row(db, pid)["account_verified"]
    resp = admin.post(f"/admin/students/{pid}/{action}")
    assert (resp.status_code, message(resp)) == (409, "account_not_approved_yet")
    assert row(db, pid)["account_verified"] == before


def test_unknown_people_and_roles(admin, db):
    assert admin.get("/admin/students/nobody/account").status_code == 404
    assert admin.post("/admin/students/nobody/disable").status_code == 404
    assert admin.patch("/admin/students/abel/role", json={"role": "superadmin"}).status_code == 422
    assert admin.post("/admin/students/abel/disable", json={"reason": "x" * 301}).status_code == 422


def test_reading_an_account(admin, db):
    body = admin.get("/admin/students/off/account").json()
    assert (body["email"], body["role"], body["account_status"], body["is_self"], body["changes"]) == (
        "off@aau.edu.et", "course_manager", "disabled", False, [])
    assert admin.get("/admin/students/admin/account").json()["is_self"] is True


@pytest.mark.parametrize("role", ["student", "course_manager", "qr-moderator"])
def test_only_admins(db, login, role):
    client = login(role)
    assert client.get("/admin/students/abel/account").status_code == 403
    assert client.patch("/admin/students/abel/role", json={"role": "admin"}).status_code == 403
    assert client.post("/admin/students/abel/disable").status_code == 403
    assert client.post("/admin/students/off/enable").status_code == 403


def test_the_student_list_shows_and_filters_by_role_and_status(admin, db):
    items = admin.get("/students/", params={"role": "admin"}).json()["items"]
    assert sorted(i["id"] for i in items) == ["admin", "second"] and {i["role"] for i in items} == {"admin"}
    assert [i["id"] for i in admin.get("/students/", params={"account_status": "disabled"}).json()["items"]] == ["off"]
    assert admin.get("/students/", params={"role": "king"}).status_code == 422
