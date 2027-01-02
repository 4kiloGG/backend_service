"""Password reset: a code goes to the account's email, and the code sets a new password.

Seam 1: HTTP routes. Supabase Auth is a small stand-in that answers as the real one does
(checked against the local stack): unknown emails look accepted, and a code works once.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from supabase import AuthApiError, AuthRetryableError, AuthWeakPasswordError

import services.auth.password_reset as reset_module
from main import app

EMAIL = "abel@aau.edu.et"
CODE = "482913"


class FakeAuth:
    def __init__(self):
        self.codes, self.passwords, self.sent = {}, {"u-1": "old-password"}, []
        self.fail_send = self.fail_verify = self.fail_update = None
        self.admin = SimpleNamespace(update_user_by_id=self._update)

    def reset_password_for_email(self, email):
        if self.fail_send:
            raise self.fail_send
        self.sent.append(email)
        if email == EMAIL:
            self.codes[email] = CODE

    def verify_otp(self, params):
        assert params["type"] == "recovery"
        if self.fail_verify:
            raise self.fail_verify
        if self.codes.get(params["email"]) != params["token"]:
            raise AuthApiError("Token has expired or is invalid", 403, "otp_expired")
        del self.codes[params["email"]]
        return SimpleNamespace(user=SimpleNamespace(id="u-1"))

    def _update(self, user_id, attributes):
        if self.fail_update:
            raise self.fail_update
        self.passwords[user_id] = attributes["password"]


@pytest.fixture
def auth(monkeypatch, clock):
    fake = FakeAuth()
    client = SimpleNamespace(auth=fake)
    monkeypatch.setattr(reset_module, "get_auth_client", lambda: client)
    monkeypatch.setattr(reset_module, "get_supabase_client", lambda: client)
    reset_module._wrong_codes.clear()
    yield fake
    reset_module._wrong_codes.clear()


http = TestClient(app)


def ask(email=EMAIL):
    return http.post("/auth/password-reset", json={"email": email})


def confirm(code=CODE, password="new-password", email=EMAIL):
    return http.post("/auth/password-reset/confirm", json={"email": email, "code": code, "new_password": password})


def test_the_emailed_code_sets_a_new_password_once(auth):
    assert ask().status_code == 202
    assert confirm().status_code == 200
    assert auth.passwords["u-1"] == "new-password"

    assert confirm(password="another-one").status_code == 400
    assert auth.passwords["u-1"] == "new-password"


def test_the_answer_does_not_say_whether_an_account_exists(auth):
    known, unknown = ask(), ask("nobody@aau.edu.et")
    # Supabase limits how often it emails, but only for accounts that exist
    auth.fail_send = AuthApiError("only request this after 50 seconds", 429, "over_email_send_rate_limit")
    limited = ask()

    assert {r.status_code for r in (known, unknown, limited)} == {202}
    assert known.json() == unknown.json() == limited.json()


def test_the_email_may_be_typed_with_capitals_and_spaces(auth):
    assert ask(" Abel@AAU.edu.et ").status_code == 202
    assert auth.sent == [EMAIL]
    assert confirm(email="ABEL@aau.edu.et").status_code == 200


def test_a_code_may_be_pasted_with_spaces(auth):
    ask()
    assert confirm(code=" 482 913 ").status_code == 200


def test_a_wrong_code_changes_nothing(auth):
    ask()
    resp = confirm(code="000000")
    assert resp.status_code == 400
    assert "code" in resp.json()["error"]["message"].lower()
    assert auth.passwords["u-1"] == "old-password"


def test_five_wrong_codes_lock_that_email_for_fifteen_minutes(auth, clock):
    from datetime import timedelta

    ask()
    assert [confirm(code=f"00000{i}").status_code for i in range(6)] == [400] * 5 + [429]
    assert confirm().status_code == 429, "even the right code waits"
    assert confirm(code="111111", email="other@aau.edu.et").status_code == 400, "others are not locked"

    clock.set(clock.now() + timedelta(minutes=16))
    assert confirm().status_code == 200


def test_a_short_password_is_refused_before_the_code_is_used(auth):
    ask()
    assert confirm(password="12345").status_code == 422
    assert confirm().status_code == 200


def test_a_password_supabase_calls_weak_says_so(auth):
    ask()
    auth.fail_update = AuthWeakPasswordError("Password is known to be weak", 422, ["pwned"])
    resp = confirm()
    assert resp.status_code == 400
    assert "weak" in resp.json()["error"]["message"].lower()


@pytest.mark.parametrize("step", ["fail_send", "fail_verify", "fail_update"])
def test_an_outage_says_try_later_and_is_not_a_wrong_code(auth, step):
    ask()
    setattr(auth, step, AuthRetryableError("connection refused", 503))
    resp = ask() if step == "fail_send" else confirm()
    assert resp.status_code == 503
    assert not reset_module._wrong_codes
