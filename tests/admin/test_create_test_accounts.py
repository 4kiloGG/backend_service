"""scripts/create_test_accounts.py, driving the real routes."""
import csv
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

import services.registration.registration_service as registration_module
from scripts.create_test_accounts import Stop, create_accounts, plan_accounts, sign_in

API = "https://api.example"
TODAY = date(2027, 1, 2)


@pytest.fixture
def db(fake_db, clock, monkeypatch):
    clock.set(datetime(2027, 1, 2, 9, 0, tzinfo=timezone.utc))
    db = fake_db(registration_module, "services.students", "services.admin.accounts", tables={
        "students": [{"id": "00000000-0000-0000-0000-000000000001", "user_id": "boss", "first_name": "Boss", "last_name": "Admin",
                      "email": "boss@example.com", "role": "admin", "account_verified": "active", "batch_year": 2015}],
        "account_changes": [], "family_members": [],
    })
    made = []

    def create_user(attrs):
        made.append(attrs)
        return SimpleNamespace(user=SimpleNamespace(id=f"u-{len(made)}"))

    db.auth = SimpleNamespace(admin=SimpleNamespace(create_user=create_user, delete_user=lambda uid: None))
    monkeypatch.setattr(registration_module, "ensure_member_id", lambda *args: None)
    db.made = made
    return db


def saved(path):
    with open(path, newline="") as f:
        return {r["email"]: r for r in csv.DictReader(f)}


def test_it_creates_every_account_and_a_second_run_only_restores(db, login, tmp_path):
    api, out = login("admin", user_id="boss"), tmp_path / "accounts.csv"
    plan = lambda: plan_accounts("me.ugr-1326-16@aau.edu.et", 2, TODAY, "Chief@gmail.com", "Chief Person")  # noqa: E731

    create_accounts(api, API, plan(), out)

    people = {r["email"]: r for r in db.tables["students"] if r["user_id"] != "boss"}
    assert {e: r["role"] for e, r in people.items()} == {
        "chief@gmail.com": "admin",
        "me.ugr-1326-16+gg-manager@aau.edu.et": "course_manager",
        "me.ugr-1326-16+gg-moderator@aau.edu.et": "qr-moderator",
        "me.ugr-1326-16+gg-student1@aau.edu.et": "student",
        "me.ugr-1326-16+gg-student2@aau.edu.et": "student",
    }
    assert all(r["account_verified"] == "active" for r in people.values())
    first = saved(out)
    assert {e: r["password"] for e, r in first.items()} == {a["email"]: a["password"] for a in db.made}
    assert len({r["password"] for r in first.values()}) == 5
    assert out.stat().st_mode & 0o077 == 0

    people["me.ugr-1326-16+gg-manager@aau.edu.et"].update(role="student", account_verified="disabled")
    create_accounts(api, API, plan(), out)

    manager = next(r for r in db.tables["students"] if r["email"] == "me.ugr-1326-16+gg-manager@aau.edu.et")
    assert (manager["role"], manager["account_verified"]) == ("course_manager", "active")
    assert len(db.made) == 5
    assert saved(out) == first


def test_only_an_admin_can_run_it():
    answer = SimpleNamespace(status_code=200, json=lambda: {"role": "course_manager", "access_token": "t"})
    api = SimpleNamespace(request=lambda *a, **k: answer, headers={})
    with pytest.raises(Stop, match="not an admin"):
        sign_in(api, "m@example.com", "pw")
    assert api.headers == {}


@pytest.mark.parametrize("bad", ["nobody", "a+b@gmail.com", "@gmail.com", "a@gmail"])
def test_the_mailbox_must_be_a_plain_address(bad):
    with pytest.raises(Stop):
        plan_accounts(bad, 2, TODAY)


def test_a_named_admin_needs_a_full_name():
    with pytest.raises(Stop):
        plan_accounts("a@gmail.com", 2, TODAY, "chief@gmail.com", "Chief")
