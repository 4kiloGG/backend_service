"""Internal cron endpoint triggered by GitHub Actions (Q32, Q36, Q-d)."""

from __future__ import annotations

import hmac
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse

from core.config import get_settings

router = APIRouter(prefix="/internal/cron", tags=["System"], include_in_schema=False)


def _check_secret(x_cron_secret: Optional[str]) -> None:
    expected = (get_settings().cron_secret or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="cron_not_configured")
    if not x_cron_secret or not hmac.compare_digest(x_cron_secret.strip(), expected):
        raise HTTPException(status_code=401, detail="invalid_cron_secret")


@router.post("/graduation")
def cron_graduation_route(
    x_cron_secret: Optional[str] = Header(default=None, alias="X-Cron-Secret"),
):
    """Yearly automatic graduation (from Sene 30); safe to call on any day."""
    _check_secret(x_cron_secret)
    from services.graduation import graduate_if_due

    return graduate_if_due()


@router.post("/tick")
def cron_tick_route(
    x_cron_secret: Optional[str] = Header(default=None, alias="X-Cron-Secret"),
):
    _check_secret(x_cron_secret)

    try:
        from services.course_runs import complete_expired_runs

        res = complete_expired_runs()
        course_runs = {"status": "ok", "completed_count": res.completed_count}
    except Exception as exc:
        course_runs = {"status": "error", "error": str(exc)}

    try:
        from services.reports.service import run_scheduled_reports

        res = run_scheduled_reports()
        reports = {"status": "ok", "executed_count": res.executed_count}
    except Exception as exc:
        reports = {"status": "error", "error": str(exc)}

    try:
        from services.events import send_due_event_reminders

        res = send_due_event_reminders()
        event_reminders = {"status": "ok", "sent_count": res.sent_count}
    except Exception as exc:
        event_reminders = {"status": "error", "error": str(exc)}

    ok = all(section["status"] == "ok" for section in (course_runs, reports, event_reminders))
    return JSONResponse(
        status_code=200 if ok else 500,
        content={
            "ok": ok,
            "course_runs": course_runs,
            "reports": reports,
            "event_reminders": event_reminders,
        },
    )
