import time
import threading
from typing import Dict, Optional, Tuple
from fastapi import Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from core.metrics import record_event
from utils.jwt import JWTError, extract_user_id

_lock = threading.Lock()
_rate_buckets: Dict[Tuple[str,str], Tuple[int, float]] = {}
_MAX_BUCKETS = 10_000


def _user_for(token: str) -> Optional[str]:
    """The verified user id of a token, or None for a token that doesn't verify."""
    try:
        return extract_user_id(token)
    except JWTError:
        return None
    except Exception:
        return None


def _prune(now: float, window: int) -> None:
    """Drop counters whose window has passed, so the table stays small."""
    for key in [k for k, (_count, ts) in _rate_buckets.items() if now - ts > window]:
        del _rate_buckets[key]

class AuditLogMiddleware(BaseHTTPMiddleware):
    """Middleware to record basic audit info for admin-modifying actions.

    Also applies a naive in-memory rate limit (burst then refill) per verified user + path.
    This is NOT production-grade (single-process only) but helps guard accidental spam.
    """
    def __init__(self, app, burst: int = 20, window_seconds: int = 60):
        super().__init__(app)
        self.burst = burst
        self.window = window_seconds

    async def dispatch(self, request: Request, call_next):  # type: ignore
        path = request.url.path
        method = request.method
        is_mutating = method in ("POST","PUT","PATCH","DELETE") and path.startswith(("/announcements","/events"))
        start = time.time()
        user_id = None
        if is_mutating:
            auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
            if auth_header and auth_header.lower().startswith("bearer "):
                token = auth_header.split(" ",1)[1]
                # Verified user id: every token starts with the same JWT header, so a
                # slice of the token would put all users in one bucket. Verification may
                # call the network, so it runs off the event loop.
                user_id = await run_in_threadpool(_user_for, token)
        if is_mutating and user_id:
            key = (user_id, path)
            now = time.time()
            with _lock:
                if len(_rate_buckets) >= _MAX_BUCKETS:
                    _prune(now, self.window)
                count, ts = _rate_buckets.get(key, (0, now))
                if now - ts > self.window:
                    count = 0
                    ts = now
                if count >= self.burst:
                    record_event("rate_limit_block_total")
                    from fastapi.responses import JSONResponse
                    return JSONResponse(status_code=429, content={"error": {"code": "429", "message": "rate_limited"}})
                _rate_buckets[key] = (count + 1, ts)
        response: Response = await call_next(request)
        if is_mutating:
            record_event("audit_mutation_total")
            record_event(f"audit_mutation_status_{response.status_code}")
        return response
