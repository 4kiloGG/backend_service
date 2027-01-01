"""Reset a forgotten password with a code sent to the account's email.

Supabase makes, emails and checks the code, and signs out every session when the password
changes. The email must show the code: see ``supabase/templates/recovery.html``.
"""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from supabase import AuthError, AuthWeakPasswordError

from core import clock
from core.metrics import record_event
from core.supabase.client import get_auth_client, get_supabase_client
from services.auth.auth_service import _get, _supabase_unavailable
from utils.jwt import AuthUnavailable

logger = logging.getLogger(__name__)

MAX_WRONG_CODES = 5
LOCK_WINDOW = timedelta(minutes=15)
_UNAVAILABLE = "Password reset is not available right now. Please try again in a few minutes."

# A code has only six digits, so guessing is limited per email. Kept in memory: a restart
# clears it, which still leaves far too few guesses to find a code.
_wrong_codes: dict[str, list[datetime]] = {}
_lock = threading.Lock()


class TooManyWrongCodes(Exception):
    pass


def _recent_wrong_codes(email: str) -> list[datetime]:
    since = clock.now() - LOCK_WINDOW
    for key in [k for k, times in _wrong_codes.items() if times[-1] <= since]:
        del _wrong_codes[key]
    return [t for t in _wrong_codes.get(email, []) if t > since]


def request_code(email: str) -> None:
    """Email a code if the account exists. The caller answers the same either way."""
    try:
        get_auth_client().auth.reset_password_for_email(email)
    except AuthError as exc:
        # Supabase only limits emails to accounts that exist, so saying so would reveal them.
        if getattr(exc, "code", None) == "over_email_send_rate_limit":
            logger.warning("password reset email not sent: Supabase email limit reached")
            return
        if _supabase_unavailable(exc):
            raise AuthUnavailable(_UNAVAILABLE) from exc
        logger.warning("password reset email refused: %s", getattr(exc, "code", None))
    record_event("auth_password_reset_requested")


def set_password_with_code(email: str, code: str, new_password: str) -> None:
    with _lock:
        recent = _recent_wrong_codes(email)
        if len(recent) >= MAX_WRONG_CODES:
            raise TooManyWrongCodes("Too many wrong codes. Wait 15 minutes, then ask for a new code.")
        # Counted before checking, so that guesses sent at the same time cannot slip past the limit.
        attempt = clock.now()
        _wrong_codes[email] = recent + [attempt]

    def not_a_wrong_code(all_of_them: bool = False) -> None:
        with _lock:
            times = _wrong_codes.get(email, [])
            if attempt in times:
                times.remove(attempt)
            if all_of_them or not times:
                _wrong_codes.pop(email, None)

    try:
        resp = get_auth_client().auth.verify_otp({"email": email, "token": code, "type": "recovery"})
    except AuthError as exc:
        if _supabase_unavailable(exc):
            not_a_wrong_code()
            raise AuthUnavailable(_UNAVAILABLE) from exc
        record_event("auth_password_reset_wrong_code")
        raise ValueError("That code is wrong or has expired. Check it, or ask for a new one.") from exc

    user_id = _get(_get(resp, "user"), "id")
    if not user_id:
        raise ValueError("That code is wrong or has expired. Check it, or ask for a new one.")
    not_a_wrong_code(all_of_them=True)

    try:
        get_supabase_client().auth.admin.update_user_by_id(user_id, {"password": new_password})
    except AuthWeakPasswordError as exc:
        raise ValueError("That password is too weak. Ask for a new code and choose a stronger one.") from exc
    except AuthError as exc:
        logger.warning("password reset: the code was right but the password was not saved: %s", exc)
        raise AuthUnavailable("Your password was not changed. Please ask for a new code and try again.") from exc
    record_event("auth_password_reset_done")
