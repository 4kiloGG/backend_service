import time
import threading
from typing import Dict, Tuple
from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from core.metrics import record_event

_lock = threading.Lock()
_rate_buckets: Dict[Tuple[str,str], Tuple[int, float]] = {}

class AuditLogMiddleware(BaseHTTPMiddleware):
    """Middleware to record basic audit info for admin-modifying actions.

    Also applies a naive in-memory rate limit (burst then refill) per user+path.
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
        user_fingerprint = None
        if is_mutating:
            auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
            if auth_header and auth_header.lower().startswith("bearer "):
                token = auth_header.split(" ",1)[1]
                user_fingerprint = token[:16]
        if is_mutating and user_fingerprint:
            key = (user_fingerprint, path)
            now = time.time()
            with _lock:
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
