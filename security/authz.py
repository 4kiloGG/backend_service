import logging
import time
from typing import Callable, Dict, Optional, Set, Tuple
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from core.supabase.client import get_supabase_client
from core.metrics import record_event
from utils.jwt import extract_user_id, JWTError
from core.config import get_settings

logger = logging.getLogger(__name__)
_bearer_scheme = HTTPBearer(auto_error=False)

# Supported roles (enum values in students.role)
VALID_ROLES = {"student", "course_manager", "admin", "qr-moderator"}
ROLE_ORDER = ["student", "course_manager", "qr-moderator", "admin"]  # ascending privilege
ROLE_RANK = {r: i for i, r in enumerate(ROLE_ORDER)}

_CACHE: Dict[str, Tuple[str, float]] = {}
_CACHE_TTL_SECONDS = 300


class UserContext:
    """Authenticated user. Supports attribute access (user.user_id) and legacy dict-style access (user["id"])."""

    def __init__(self, user_id: str, role: str):
        self.user_id = user_id
        self.role = role

    @property
    def id(self) -> str:
        return self.user_id

    def __getitem__(self, key: str):
        if key in ("id", "user_id"):
            return self.user_id
        if key == "role":
            return self.role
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
    except JWTError:
        raise HTTPException(status_code=401, detail="invalid_token")
    except Exception:
        raise HTTPException(status_code=401, detail="invalid_token")


def _get_role_for_user(user_id: str) -> str:
    cached = _CACHE.get(user_id)
    if cached and (_now() - cached[1]) < _CACHE_TTL_SECONDS:
        record_event("authz_role_cache_hit_total")
        return cached[0]
    record_event("authz_role_cache_miss_total")
    sb = get_supabase_client()
    try:
        # Query by user_id (auth user id), not primary key id.
        resp = sb.table("students").select("role").eq("user_id", user_id).single().execute()
        record_event("authz_role_db_fetch_total")
        role = (resp.data or {}).get("role") if resp.data else None
    except Exception as exc:
        # Missing row (PGRST116) or other error -> no profile
        logger.warning("authz role lookup failed for user %s: %s", user_id, exc)
        role = None
    if not role:
        raise HTTPException(status_code=403, detail="profile_required")
    if role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail="insufficient_role")
    _CACHE[user_id] = (role, _now())
    return role


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> UserContext:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="missing_or_invalid_token")
    user_id = _resolve_user_id(credentials.credentials)
    role = _get_role_for_user(user_id)
    return UserContext(user_id=user_id, role=role)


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
