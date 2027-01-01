import logging
import time
from typing import Callable, Dict, Optional, Set, Tuple
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from core.supabase.client import get_supabase_client
from core.metrics import record_event
from utils.jwt import AuthUnavailable, extract_user_id, JWTError
from core.config import get_settings

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)

# Supported roles (enum values in students.role)
VALID_ROLES = {"student", "course_manager", "admin", "qr-moderator"}
ROLE_ORDER = ["student", "course_manager", "qr-moderator", "admin"]  # ascending privilege
ROLE_RANK = {r: i for i, r in enumerate(ROLE_ORDER)}

_CACHE: Dict[str, Tuple[str, Optional[str], float]] = {}  # user_id -> (role, status, fetched_at)
_CACHE_TTL_SECONDS = 300


class UserContext:
    """Authenticated user. Supports attribute access (user.user_id) and legacy dict-style access (user["id"])."""

    def __init__(self, user_id: str, role: str, account_status: str = "active"):
        self.user_id = user_id
        self.role = role
        self.account_status = account_status

    @property
    def id(self) -> str:
        return self.user_id

    def __getitem__(self, key: str):
        if key in ("id", "user_id"):
            return self.user_id
        if key == "role":
            return self.role
        if key == "account_status":
            return self.account_status
        raise KeyError(key)

    def get(self, key: str, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def _now() -> float:
    return time.time()


# NOTE: For now we trust Supabase already validated token upstream (if proxied) or we could decode locally.
# We'll just extract user id by calling auth.get_user if available; placeholder simple approach.

def _resolve_user_id(access_token: str) -> str:
    try:
        return extract_user_id(access_token)
    except AuthUnavailable:
        # Not 401: the app signs the user out on that.
        raise HTTPException(status_code=503, detail="auth_unavailable")
    except JWTError:
        raise HTTPException(status_code=401, detail="invalid_token")
    except Exception:
        raise HTTPException(status_code=401, detail="invalid_token")


# Account status ------------------------------------------------------------
# Only active accounts use the full API. Pending, rejected and disabled accounts
# may only read and update their own profile and use the auth routes (GLOSSARY.md:
# Account Status). Graduated accounts (Q28) have read-only access to their own
# history, yearly wraps, and fellowship content, and cannot register, check in,
# or post/write. Kept in one place so the rules stay visible.
ACTIVE_STATUS = "active"
GRADUATED_STATUS = "graduated"
_INACTIVE_ALLOWED_EXACT = {"/profile/me", "/profile/me/photo", "/profile/me/photo/signed-url"}
_INACTIVE_ALLOWED_PREFIXES = ("/auth",)


def _allowed_while_inactive(path: str) -> bool:
    if path in _INACTIVE_ALLOWED_EXACT:
        return True
    return any(path == p or path.startswith(p + "/") for p in _INACTIVE_ALLOWED_PREFIXES)


def _allowed_while_graduated(method: str, path: str) -> bool:
    if path == "/auth" or path.startswith("/auth/"):
        return True
    if method.upper() not in ("GET", "HEAD", "OPTIONS"):
        return False
    if path == "/course-runs/open" or path.startswith("/course-runs/open/"):
        return False
    return True


def invalidate_user_cache(user_id: str) -> None:
    """Forget a user's cached role and status, e.g. right after an admin approves or rejects them."""
    _CACHE.pop(str(user_id), None)


def _get_account_for_user(user_id: str) -> Tuple[str, Optional[str]]:
    """Return (role, account status) for an auth user id, cached for a few minutes."""
    cached = _CACHE.get(user_id)
    if cached and (_now() - cached[2]) < _CACHE_TTL_SECONDS:
        record_event("authz_role_cache_hit_total")
        return cached[0], cached[1]
    record_event("authz_role_cache_miss_total")
    sb = get_supabase_client()
    try:
        # Query by user_id (auth user id), not primary key id.
        resp = sb.table("students").select("role,account_verified").eq("user_id", user_id).single().execute()
        record_event("authz_role_db_fetch_total")
        data = resp.data or {}
        role, status = data.get("role"), data.get("account_verified")
    except Exception as exc:
        # Missing row (PGRST116) or other error -> no profile
        logger.warning("authz role lookup failed for user %s: %s", user_id, exc)
        role, status = None, None
    if not role:
        raise HTTPException(status_code=403, detail="profile_required")
    if role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail="insufficient_role")
    _CACHE[user_id] = (role, status, _now())
    return role, status


def _get_role_for_user(user_id: str) -> str:
    return _get_account_for_user(user_id)[0]


# Plain functions on purpose: they make blocking network and database calls, so
# FastAPI must run them in its thread pool, not on the event loop.
def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> UserContext:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="missing_or_invalid_token")
    user_id = _resolve_user_id(credentials.credentials)
    role, status = _get_account_for_user(user_id)
    if status == GRADUATED_STATUS:
        if not _allowed_while_graduated(request.method, request.url.path):
            record_event("authz_account_graduated_total")
            raise HTTPException(status_code=403, detail="account_graduated")
        return UserContext(user_id=user_id, role=role, account_status=status)
    if status != ACTIVE_STATUS and not _allowed_while_inactive(request.url.path):
        record_event("authz_account_not_active_total")
        raise HTTPException(status_code=403, detail="account_not_active")
    return UserContext(user_id=user_id, role=role, account_status=status or ACTIVE_STATUS)


def get_optional_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> Optional[UserContext]:
    """The signed-in user for routes that also serve anonymous readers.

    No token, a bad token, or an account that may not use the API reads as
    anonymous (None) rather than an error.
    """
    if credentials is None or not credentials.credentials:
        return None
    try:
        return get_current_user(request, credentials)
    except HTTPException:
        return None


def require_role(*allowed: str) -> Callable:
    allowed_set = set(allowed)
    for r in allowed_set:
        if r not in VALID_ROLES:
            raise ValueError(f"Unknown role in require_role: {r}")
    def dep(request: Request, user: UserContext = Depends(get_current_user)) -> UserContext:
        settings = get_settings()
        route_path = request.url.path
        if not settings.enable_authz:
            record_event("authz_allowed_total"); record_event(f"authz_allowed_total_role_{user.role}")
            return user
        if user.role in allowed_set:
            record_event("authz_allowed_total"); record_event(f"authz_allowed_total_role_{user.role}")
            return user
        record_event("authz_denied_total"); record_event(f"authz_denied_total_role_{user.role}")
        raise HTTPException(status_code=403, detail="insufficient_role")
    return dep


def require_min_role(min_role: str) -> Callable:
    if min_role not in ROLE_RANK:
        raise ValueError("Unknown min_role")
    min_rank = ROLE_RANK[min_role]
    def dep(request: Request, user: UserContext = Depends(get_current_user)) -> UserContext:
        settings = get_settings()
        if not settings.enable_authz:
            record_event("authz_allowed_total"); record_event(f"authz_allowed_total_role_{user.role}")
            return user
        if ROLE_RANK.get(user.role, -1) >= min_rank:
            record_event("authz_allowed_total"); record_event(f"authz_allowed_total_role_{user.role}")
            return user
        record_event("authz_denied_total"); record_event(f"authz_denied_total_role_{user.role}")
        raise HTTPException(status_code=403, detail="insufficient_role")
    return dep
