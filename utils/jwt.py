"""Verify Supabase access tokens and read the user id from them.

Tokens are checked locally against the project's published signing keys (JWKS),
which Supabase signs with ES256 (EC) or RS256 (RSA). The algorithm always comes
from the key, never from the token. Only a token that can't be checked locally
(no key id, a key we don't have, or keys we can't fetch) is sent to Supabase's
user endpoint. A token with a bad signature or past its expiry is refused at once.
"""
import threading
import time
from collections import OrderedDict
from typing import Any, Dict, Optional, Tuple

import httpx
import jwt

from core.config import get_settings
from core.metrics import record_event

# Asymmetric algorithms only: a token can't pick HS256 to have a public key used as a secret.
_ALLOWED_ALGORITHMS = {"ES256", "RS256", "EdDSA"}

_JWKS_TTL_SECONDS = 60 * 60          # keep fetched keys for an hour
_JWKS_RETRY_SECONDS = 60             # after a failed fetch, or a refetch for an unknown key, wait this long
_USER_ID_TTL_SECONDS = 10 * 60       # never longer than the token's own expiry
_USER_ID_CACHE_MAX = 10_000

_lock = threading.Lock()
_keys: Dict[str, jwt.PyJWK] = {}
_keys_fetched_at: float = 0.0
_last_failure: float = 0.0
_last_unknown_kid_refetch: float = 0.0
_fetch_in_progress: bool = False

_USER_ID_CACHE: "OrderedDict[str, Tuple[str, float]]" = OrderedDict()


class JWTError(Exception):
    pass


class AuthUnavailable(Exception):
    """Supabase could not be asked about the token. It may still be valid, so this is not a refusal."""


class _CannotCheckLocally(Exception):
    """The token is well-formed but we have no key to check it with."""


def reset_caches() -> None:
    """Forget fetched keys and cached tokens (tests, key rotation)."""
    global _keys_fetched_at
    global _last_failure
    global _last_unknown_kid_refetch
    global _fetch_in_progress

    with _lock:
        _keys.clear()
        _keys_fetched_at = 0.0
        _last_failure = 0.0
        _last_unknown_kid_refetch = 0.0
        _fetch_in_progress = False
        _USER_ID_CACHE.clear()


def _supabase_url() -> str:
    return str(get_settings().supabase_url).rstrip("/")


def _fetch_keys() -> None:
    """Fetch signing keys without holding the shared lock during network I/O."""
    global _keys_fetched_at
    global _last_failure
    global _fetch_in_progress

    try:
        url = _supabase_url() + "/auth/v1/.well-known/jwks.json"
        headers = {"apikey": get_settings().effective_supabase_key}

        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        loaded: Dict[str, jwt.PyJWK] = {}

        for key in data.get("keys", []) if isinstance(data, dict) else []:
            try:
                jwk = jwt.PyJWK(key)
            except Exception:
                continue

            if key.get("kid") and jwk.algorithm_name in _ALLOWED_ALGORITHMS:
                loaded[key["kid"]] = jwk

    except Exception:
        with _lock:
            _last_failure = time.time()
            _fetch_in_progress = False

        record_event("jwks_fetch_failure")
        return

    with _lock:
        _keys.clear()
        _keys.update(loaded)
        _keys_fetched_at = time.time()
        _last_failure = 0.0
        _fetch_in_progress = False

    record_event("jwks_fetch_success")

def _key_for(kid: str) -> jwt.PyJWK:
    """Return a cached signing key, refreshing JWKS when necessary."""
    global _last_unknown_kid_refetch
    global _fetch_in_progress

    should_fetch = False

    with _lock:
        now = time.time()
        failed_recently = now - _last_failure < _JWKS_RETRY_SECONDS

        if not _fetch_in_progress and not failed_recently:
            if now - _keys_fetched_at > _JWKS_TTL_SECONDS:
                should_fetch = True

            elif (
                kid not in _keys
                and now - _last_unknown_kid_refetch > _JWKS_RETRY_SECONDS
            ):
                # Supabase may have rotated its signing keys.
                _last_unknown_kid_refetch = now
                should_fetch = True

            if should_fetch:
                _fetch_in_progress = True

        # Existing keys remain available during a refresh.
        key = _keys.get(kid)

    if should_fetch:
        _fetch_keys()

        with _lock:
            key = _keys.get(kid)

    if key is None:
        raise _CannotCheckLocally(kid)

    return key


def _verify_locally(token: str) -> Dict[str, Any]:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise JWTError(f"Malformed token: {exc}")

    kid = header.get("kid")

    if not kid:
        raise _CannotCheckLocally("no kid")

    key = _key_for(kid)

    if header.get("alg") != key.algorithm_name:
        raise JWTError("Token algorithm does not match its signing key")

    try:
        return jwt.decode(
            token,
            key.key,
            algorithms=[key.algorithm_name],
            options={"verify_aud": False, "require": ["exp", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise JWTError(f"Token rejected: {exc}")


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify a token locally and return its claims."""
    try:
        payload = _verify_locally(token)

    except _CannotCheckLocally as exc:
        record_event("jwt_decode_error_jwterror")
        raise JWTError(f"No signing key to check this token ({exc})")

    except JWTError:
        record_event("jwt_decode_error_jwterror")
        raise

    record_event("jwt_decode_success")
    return payload


def _ask_supabase(token: str) -> str:
    url = _supabase_url() + "/auth/v1/user"
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": get_settings().effective_supabase_key,
    }

    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=headers)

    except Exception as exc:
        record_event("jwt_extract_userid_fallback_fail")
        raise AuthUnavailable(f"Unable to reach Supabase: {exc}") from exc

    if resp.status_code == 429 or resp.status_code >= 500:
        record_event("jwt_extract_userid_fallback_http_error")
        raise AuthUnavailable(f"User lookup failed: {resp.status_code}")

    if resp.status_code != 200:
        record_event("jwt_extract_userid_fallback_http_error")
        raise JWTError(f"User lookup failed: {resp.status_code}")

    data = resp.json() or {}
    uid = data.get("id") or (data.get("user") or {}).get("id")

    if not uid:
        record_event("jwt_extract_userid_fallback_fail")
        raise JWTError("User lookup returned no id")

    record_event("jwt_extract_userid_fallback_success")
    return str(uid)


def _unverified_expiry(token: str) -> Optional[float]:
    try:
        exp = jwt.decode(
            token,
            options={"verify_signature": False},
        ).get("exp")

        return float(exp) if exp is not None else None

    except Exception:
        return None


def _remember(
    token: str,
    uid: str,
    expires_at: Optional[float],
) -> None:
    valid_until = time.time() + _USER_ID_TTL_SECONDS

    if expires_at is not None:
        valid_until = min(valid_until, expires_at)

    with _lock:
        _USER_ID_CACHE[token] = (uid, valid_until)
        _USER_ID_CACHE.move_to_end(token)

        while len(_USER_ID_CACHE) > _USER_ID_CACHE_MAX:
            _USER_ID_CACHE.popitem(last=False)


def _cached(token: str) -> Optional[str]:
    with _lock:
        entry = _USER_ID_CACHE.get(token)

        if entry is None:
            return None

        if time.time() >= entry[1]:
            del _USER_ID_CACHE[token]
            return None

        return entry[0]


def extract_user_id(token: str) -> str:
    """Return the auth user id of a valid access token."""
    uid = _cached(token)

    if uid:
        return uid

    try:
        payload = _verify_locally(token)

    except _CannotCheckLocally:
        record_event("jwt_extract_userid_primary_fail")

        uid = _ask_supabase(token)
        _remember(token, uid, _unverified_expiry(token))

        return uid

    uid = str(payload["sub"])

    record_event("jwt_extract_userid_primary")
    _remember(token, uid, float(payload["exp"]))

    return uid
