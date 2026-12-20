from postgrest.exceptions import APIError
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, PlainTextResponse
from core.metrics import prometheus_metrics
from fastapi.middleware.cors import CORSMiddleware
from core.config import get_settings
from core.logging_config import configure_logging
import logging, time, uuid

from routers.registration.router import router as registration_router
from routers.auth.router import router as auth_router
from routers.auth.confirmation_router import router as confirmation_router
from routers.profile.router import router as profile_router
from routers.announcements.announcements_router import router as announcements_router
from routers.events.events_router import router as events_router
from routers.media.media_router import router as media_router
from routers.blog.blog_router import router as blog_router
from routers.forum.forum_router import router as forum_router
from routers.families.families_router import router as families_router
from routers.students.students_router import router as students_router
from routers.courses.courses_router import router as courses_router
from routers.courses.course_runs_router import router as course_runs_router
from routers.attendance.attendance_router import router as attendance_router
from routers.admin.router import router as admin_router
from routers.resources.resources_router import router as resources_router
from routers.notifications.notifications_router import router as notifications_router
from routers.push.push_router import router as push_router
from routers.preferences.preferences_router import router as preferences_router
from core.supabase.client import is_service_role_key_configured

from middleware.audit import AuditLogMiddleware

configure_logging()
logger = logging.getLogger("api")
settings = get_settings()
app = FastAPI(title="Gibi Gubae API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins if settings.environment == "production" else [],
    allow_origin_regex=None if settings.environment == "production" else ".*",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(AuditLogMiddleware)

@app.middleware("http")
async def request_logger(request: Request, call_next):
    start = time.time()
    rid = str(uuid.uuid4())
    request.state.request_id = rid
    response = await call_next(request)
    # Add Private Network header for Chrome PNA preflight/requests when applicable
    try:
        if request.headers.get("access-control-request-private-network", "").lower() == "true":
            response.headers["Access-Control-Allow-Private-Network"] = "true"
    except Exception:
        pass
    dur_ms = int((time.time()-start)*1000)
    logger.info(
        "request",
        extra={
            "extra": {
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status": getattr(getattr(request, 'response', None), 'status_code', None),
                "duration_ms": dur_ms,
            }
        },
    )
    return response

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    rid = getattr(request.state, "request_id", None)
    logger.exception("unhandled", extra={"extra": {"request_id": rid}})
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_server_error",
                "message": "An unexpected error occurred.",
            },
            "request_id": rid,
        },
    )
_PG_ERROR_MAP = {
    "22P02": (422, "Invalid value format (for example a malformed ID)."),
    "22007": (422, "Invalid date or time value."),
    "22008": (422, "Invalid date or time value."),
    "23502": (422, "A required value is missing."),
    "23514": (422, "A value violates a database rule."),
    "23505": (409, "This record already exists."),
    "23503": (409, "A referenced record does not exist or is still in use."),
    "42501": (403, "Not allowed by database security rules."),
    "PGRST116": (404, "Record not found."),
}


@app.exception_handler(APIError)
async def postgrest_error_handler(request: Request, exc: APIError):
    code = str(getattr(exc, "code", "") or "")
    mapped = _PG_ERROR_MAP.get(code)
    if mapped is None:
        # schema problems (missing column or table) and anything unknown stay real 500s
        return await unhandled_exception_handler(request, exc)
    status, message = mapped
    rid = getattr(request.state, "request_id", None)
    logger.info("db_error_mapped", extra={"extra": {"request_id": rid, "pg_code": code, "status_code": status}})
    return JSONResponse(
        status_code=status,
        content={"error": {"code": str(status), "message": message}, "request_id": rid},
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):  # type: ignore[override]
    rid = getattr(request.state, "request_id", None)
    # Keep original status & message; wrap in uniform envelope
    logger.info("http_error", extra={"extra": {"request_id": rid, "status_code": exc.status_code, "detail": exc.detail}})
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": str(exc.status_code),
                "message": exc.detail if isinstance(exc.detail, str) else str(exc.detail),
            },
            "request_id": rid,
        },
    )


@app.get("/health", tags=["System"])  # lightweight liveness check
def health():
    return {"status": "ok", "version": "1.0.0"}

@app.get("/metrics", tags=["System"], include_in_schema=False)
def metrics():
    data, content_type = prometheus_metrics()
    return PlainTextResponse(data, media_type=content_type)

app.include_router(registration_router)
app.include_router(auth_router)
app.include_router(confirmation_router)
app.include_router(profile_router)
app.include_router(announcements_router)
app.include_router(events_router)
app.include_router(media_router)
app.include_router(blog_router)
app.include_router(forum_router)
app.include_router(families_router)
app.include_router(students_router)
app.include_router(course_runs_router)
app.include_router(courses_router)
app.include_router(attendance_router)
app.include_router(admin_router)
app.include_router(resources_router)
app.include_router(notifications_router)
app.include_router(push_router)
app.include_router(preferences_router)

# Log a quick diagnostic on startup about service role key presence (without exposing secrets)
try:
    logger.info(
        "supabase_key_role",
        extra={"extra": {"service_role": bool(is_service_role_key_configured())}},
    )
except Exception:
    pass
