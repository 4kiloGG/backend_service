import time
from typing import Any, Dict, Optional
import httpx
import jwt
from core.config import get_settings

_JWKS_CACHE: Dict[str, Any] | None = None
_JWKS_FETCHED_AT: float | None = None
_JWKS_TTL_SECONDS = 60 * 60  # 1 hour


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
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        _JWKS_CACHE = data
        _JWKS_FETCHED_AT = now
        return data


def _find_key(kid: str) -> Optional[Dict[str, Any]]:
    jwks = _fetch_jwks()
    keys = jwks.get('keys', []) if isinstance(jwks, dict) else []
    for k in keys:
        if k.get('kid') == kid:
            return k
    return None


def decode_access_token(token: str) -> Dict[str, Any]:
    """Verify and decode a Supabase JWT access token."""
    try:
        unverified_header = jwt.get_unverified_header(token)
    except Exception as e:
        raise JWTError(f'Invalid token header: {e}')
    kid = unverified_header.get('kid')
    if not kid:
        raise JWTError('Missing kid in token header')
    key_dict = _find_key(kid)
    if not key_dict:
        raise JWTError('Signing key not found')
    public_key = jwt.algorithms.RSAAlgorithm.from_jwk(key_dict)
    try:
        payload = jwt.decode(token, public_key, algorithms=[unverified_header.get('alg', 'RS256')], audience=None, options={"verify_aud": False})
        return payload
    except Exception as e:
        raise JWTError(f'Token decode failed: {e}')


def extract_user_id(token: str) -> str:
    # Primary: decode JWT locally
    try:
        payload = decode_access_token(token)
        sub = payload.get('sub') or payload.get('user_id')
        if sub:
            return str(sub)
    except JWTError:
        pass  # fallback to network-based resolution
    # Fallback: call Supabase get_user endpoint
    settings = get_settings()
    url = str(settings.supabase_url).rstrip('/') + '/auth/v1/user'
    headers = {"Authorization": f"Bearer {token}", "apikey": settings.effective_supabase_key}
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code == 200:
                data = resp.json() or {}
                uid = data.get('id') or data.get('user') and data.get('user', {}).get('id')
                if uid:
                    return str(uid)
            else:
                raise JWTError(f'User lookup failed: {resp.status_code}')
    except Exception as e:
        raise JWTError(f'Unable to extract user id: {e}')
    raise JWTError('sub claim missing')
