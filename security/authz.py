import time
from typing import Callable, Dict, Optional, Set, Tuple
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from core.supabase.client import get_supabase_client
from core.metrics import record_event
from utils.jwt import extract_user_id, JWTError
from core.config import get_settings

# Supported roles (enum values in students.role)
VALID_ROLES = {"student", "course_manager", "admin", "superadmin", "qr-moderator"}
ROLE_ORDER = ["student", "course_manager", "qr-moderator", "admin", "superadmin"]  # ascending privilege
ROLE_RANK = {r: i for i, r in enumerate(ROLE_ORDER)}

# Documents the token in OpenAPI so /docs shows an Authorize button.
# auto_error=False: the checks below keep their own 401 messages.
bearer_scheme = HTTPBearer(
    scheme_name="BearerAuth",
    description="Supabase access token. Paste it without the 'Bearer ' prefix.",
    auto_error=False,
)

_CACHE: Dict[str, Tuple[str, float]] = {}
_CACHE_TTL_SECONDS = 300


def is_admin_role(role: str) -> bool:
    """True for roles that can moderate, i.e. admin and anything ranked above it."""
    return ROLE_RANK.get(role, -1) >= ROLE_RANK["admin"]

class UserContext:
    def __init__(self, user_id: str, role: str):
        self.user_id = user_id
        self.role = role

def _now() -> float:
    return time.time()

def _get_authorization_header(request: Request) -> str:
    auth = request.headers.get("authorization") or request.headers.get("Authorization")
    if not auth or not auth.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing_or_invalid_token")
    return auth.split(" ", 1)[1].strip()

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
    except Exception:
        # Missing row (PGRST116) or other error -> treat as no profile
        role = "student"
    if not role:
        raise HTTPException(status_code=403, detail="profile_required")
    if role not in VALID_ROLES:
        raise HTTPException(status_code=403, detail="insufficient_role")
    _CACHE[user_id] = (role, _now())
    return role

async def get_current_user(
    request: Request,
    _credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> UserContext:
    token = _get_authorization_header(request)
    user_id = _resolve_user_id(token)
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
        # Roles above admin (superadmin) pass every admin-only route.
        if user.role in allowed_set or ("admin" in allowed_set and is_admin_role(user.role)):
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
