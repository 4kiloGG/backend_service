import time
from typing import Any, Dict, Optional, Tuple
import httpx
import jwt
from core.config import get_settings
from core.metrics import record_event

_JWKS_CACHE: Dict[str, Any] | None = None
_JWKS_FETCHED_AT: float | None = None
_JWKS_TTL_SECONDS = 60 * 60  # 1 hour
_USER_ID_CACHE: Dict[str, Tuple[str, float]] = {}
_USER_ID_TTL_SECONDS = 10 * 60  # 10 minutes


class JWTError(Exception):
    pass


def _fetch_jwks() -> Dict[str, Any]:
    global _JWKS_CACHE, _JWKS_FETCHED_AT
    now = time.time()
    if _JWKS_CACHE and _JWKS_FETCHED_AT and now - _JWKS_FETCHED_AT < _JWKS_TTL_SECONDS:
        return _JWKS_CACHE
    settings = get_settings()
    url = str(settings.supabase_url).rstrip('/') + '/auth/v1/keys'
    headers = {"apikey": settings.effective_supabase_key}
    with httpx.Client(timeout=5.0) as client:
        try:
            resp = client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            _JWKS_CACHE = data
            _JWKS_FETCHED_AT = now
            record_event('jwks_fetch_success')
            return data
        except Exception:
            record_event('jwks_fetch_failure')
            # Serve stale keys if available
            if _JWKS_CACHE:
                return _JWKS_CACHE
            raise


def _find_key(kid: str) -> Optional[Dict[str, Any]]:
    jwks = _fetch_jwks()
    keys = jwks.get('keys', []) if isinstance(jwks, dict) else []
    for k in keys:
        if k.get('kid') == kid:
            return k
    return None


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify and decode a Supabase JWT access token.
    Any failure (including JWKS fetch 404/401) becomes JWTError so caller can fallback.
    """
    try:
        unverified_header = jwt.get_unverified_header(token)
        kid = unverified_header.get('kid')
        if not kid:
            raise JWTError('Missing kid in token header')
        key_dict = _find_key(kid)
        if not key_dict:
            raise JWTError('Signing key not found')
        public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key_dict)
        payload = jwt.decode(
            token,
            public_key,
            algorithms=[unverified_header.get('alg', 'RS256')],
            audience=None,
            options={"verify_aud": False},
        )
        record_event('jwt_decode_success')
        return payload
    except JWTError:
        record_event('jwt_decode_error_jwterror')
        raise
    except Exception as e:
        record_event('jwt_decode_error_other')
        raise JWTError(f'Token decode failed: {e}')


def extract_user_id(token: str) -> str:
    # Cache check
    now = time.time()
    cached = _USER_ID_CACHE.get(token)
    if cached and now - cached[1] < _USER_ID_TTL_SECONDS:
        return cached[0]

    # Primary: local decode
    try:
        payload = decode_access_token(token)
        sub = payload.get('sub') or payload.get('user_id')
        if sub:
            uid = str(sub)
            _USER_ID_CACHE[token] = (uid, now)
            record_event('jwt_extract_userid_primary')
            return uid
    except JWTError:
        # Will fallback
        record_event('jwt_extract_userid_primary_fail')
        pass
    except Exception:
        # Unexpected errors also fallback
        record_event('jwt_extract_userid_primary_fail')
        pass

    # Fallback via Supabase REST
    settings = get_settings()
    url = str(settings.supabase_url).rstrip('/') + '/auth/v1/user'
    headers = {"Authorization": f"Bearer {token}", "apikey": settings.effective_supabase_key}
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json() or {}
                uid = data.get('id') or (data.get('user') or {}).get('id')
                if uid:
                    uid = str(uid)
                    _USER_ID_CACHE[token] = (uid, now)
                    record_event('jwt_extract_userid_fallback_success')
                    return uid
            else:
                record_event('jwt_extract_userid_fallback_http_error')
                raise JWTError(f'User lookup failed: {resp.status_code}')
    except JWTError:
        record_event('jwt_extract_userid_fallback_fail')
        raise
    except Exception as e:
        record_event('jwt_extract_userid_fallback_fail')
        raise JWTError(f'Unable to extract user id: {e}')
    raise JWTError('sub claim missing')
