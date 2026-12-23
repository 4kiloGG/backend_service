"""Course runs: one edition of a course for one batch (or, with no batch, for everyone) in one E.C. year.

A run owns its registrations and offerings. Students register by scanning the run's
registration QR (`run:<run_id>`) or by run id, while the run is open.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from postgrest.exceptions import APIError

from core import clock
from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.course_runs import (
    CourseRun,
    CourseRunCreateRequest,
    CourseRunListResponse,
    OpenRun,
    OpenRunListResponse,
    RegistrationQRResponse,
    RegistrationRequest,
    RegistrationResponse,
)
from utils.ethiopian_calendar import ethiopian_year, student_batch_year
from utils.qr_image import qr_png_base64

RUN_COLUMNS = "id,course_id,ec_year,batch_year,status,created_at,updated_at"
QR_PREFIX = "run:"

# Allowed status changes. "completed" is final.
_TRANSITIONS = {
    "open": {"open", "closed", "completed"},
    "closed": {"closed", "open", "completed"},
    "completed": {"completed"},
}


def _now_iso() -> str:
    return clock.now().isoformat()


def _first(rows: Any) -> Optional[Dict[str, Any]]:
    if isinstance(rows, list):
        return rows[0] if rows else None
    return rows or None


def _student_for_user(sb, user_id: str) -> Dict[str, Any]:
    row = _first(sb.table("students").select("id,batch_year,academic_year,account_verified").eq("user_id", user_id).limit(1).execute().data)
    if not row:
        raise HTTPException(status_code=404, detail="student_profile_not_found")
    return row


def _get_run(sb, run_id: str) -> Dict[str, Any]:
    row = _first(sb.table("course_runs").select(RUN_COLUMNS).eq("id", run_id).limit(1).execute().data)
    if not row:
        raise HTTPException(status_code=404, detail="run_not_found")
    return row


def _ensure_course(sb, course_id: str) -> Dict[str, Any]:
    row = _first(sb.table("courses").select("id,code,title").eq("id", course_id).limit(1).execute().data)
    if not row:
        raise HTTPException(status_code=404, detail="course_not_found")
    return row


def _batch_matches(run: Dict[str, Any], student: Dict[str, Any]) -> bool:
    if run.get("batch_year") is None:
        return True
    return student_batch_year(student, ethiopian_year(clock.now().date())) == run["batch_year"]


# staff ------------------------------------------------------------------------

def create_run(course_id: str, payload: CourseRunCreateRequest) -> CourseRun:
    sb = get_supabase_client()
    _ensure_course(sb, course_id)
    ec_year = payload.ec_year or ethiopian_year(clock.now().date())
    if payload.batch_year is not None and payload.batch_year > ec_year:
        raise HTTPException(status_code=400, detail="batch_after_run_year")
    existing = (
        sb.table("course_runs").select("id,batch_year").eq("course_id", course_id).eq("ec_year", ec_year).execute().data
        or []
    )
    if any(r.get("batch_year") == payload.batch_year for r in existing):
        raise HTTPException(status_code=409, detail="run_exists")
    row = {
        "course_id": course_id,
        "ec_year": ec_year,
        "batch_year": payload.batch_year,
        "status": "open",
        "updated_at": _now_iso(),
    }
    try:
        created = _first(sb.table("course_runs").insert(row).execute().data)
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":
            raise HTTPException(status_code=409, detail="run_exists")
        raise
    if not created:
        raise HTTPException(status_code=500, detail="run_create_failed")
    record_event("course_run_created")
    return CourseRun(**created)


def list_runs(course_id: str) -> CourseRunListResponse:
    sb = get_supabase_client()
    _ensure_course(sb, course_id)
    rows = (
        sb.table("course_runs")
        .select(RUN_COLUMNS)
        .eq("course_id", course_id)
        .order("ec_year", desc=True)
        .order("batch_year")
        .execute()
        .data
        or []
    )
    return CourseRunListResponse(items=[CourseRun(**r) for r in rows])


def update_run_status(run_id: str, status: str) -> CourseRun:
    sb = get_supabase_client()
    run = _get_run(sb, run_id)
    if status not in _TRANSITIONS[run["status"]]:
        raise HTTPException(status_code=409, detail="run_completed")
    updated = _first(
        sb.table("course_runs").update({"status": status, "updated_at": _now_iso()}).eq("id", run_id).execute().data
    )
    record_event(f"course_run_status_{status}")
    return CourseRun(**(updated or {**run, "status": status}))


def registration_qr(run_id: str) -> RegistrationQRResponse:
    sb = get_supabase_client()
    run = _get_run(sb, run_id)
    if run["status"] == "completed":
        raise HTTPException(status_code=409, detail="run_completed")
    payload = f"{QR_PREFIX}{run_id}"
    return RegistrationQRResponse(run_id=run_id, payload=payload, qr_code=qr_png_base64(payload))



def current_run_for_course(sb, course_id: str) -> Dict[str, Any]:
    """The run that untargeted admin actions attach to: the newest run that is not completed.

    Creates an open run for the current Ethiopian year when the course has none, so older
    clients that don't send a run_id keep working.
    """
    rows = (
        sb.table("course_runs")
        .select(RUN_COLUMNS)
        .eq("course_id", course_id)
        .neq("status", "completed")
        .order("ec_year", desc=True)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
        .data
    )
    run = _first(rows)
    if run:
        return run

    try:
        created = _first(
            sb.table("course_runs")
            .insert({
                "course_id": course_id,
                "ec_year": ethiopian_year(clock.now().date()),
                "batch_year": None,
                "status": "open",
            })
            .execute()
            .data
        )
    except APIError as exc:
        if str((exc.json() or {}).get("code")) != "23505":
            raise

        # Another request created the current run after our initial lookup.
        rows = (
            sb.table("course_runs")
            .select(RUN_COLUMNS)
            .eq("course_id", course_id)
            .neq("status", "completed")
            .order("ec_year", desc=True)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
            .data
        )
        run = _first(rows)
        if run:
            return run
        raise

    if not created:
        raise HTTPException(status_code=500, detail="run_create_failed")
    return created



def resolve_run_for_course(sb, course_id: str, run_id: Optional[str]) -> Dict[str, Any]:
    """The given run (checked to belong to the course), or the course's current run."""
    if not run_id:
        return current_run_for_course(sb, course_id)
    run = _get_run(sb, run_id)
    if str(run["course_id"]) != str(course_id):
        raise HTTPException(status_code=400, detail="run_not_in_course")
    return run


# students ---------------------------------------------------------------------

def _parse_registration_qr(text: str) -> str:
    value = (text or "").strip()
    if not value.lower().startswith(QR_PREFIX) or not value[len(QR_PREFIX):].strip():
        raise HTTPException(status_code=400, detail="invalid_registration_qr")
    return value[len(QR_PREFIX):].strip()


def register(user_id: str, payload: RegistrationRequest) -> Tuple[RegistrationResponse, bool]:
    """Register the current student in a run. Returns the registration and whether it is new."""
    sb = get_supabase_client()
    run_id = payload.run_id or _parse_registration_qr(payload.qr_code or "")
    run = _get_run(sb, run_id)
    student = _student_for_user(sb, user_id)
    if student.get("account_verified") == "graduated":
        raise HTTPException(status_code=403, detail="account_graduated")

    existing = _first(
        sb.table("course_enrollments")
        .select("id,run_id,course_id,student_id,enrolled_at")
        .eq("run_id", run_id)
        .eq("student_id", student["id"])
        .limit(1)
        .execute()
        .data
    )
    if existing:
        return _registration(run, student, existing, already=True), False

    if run["status"] != "open":
        raise HTTPException(status_code=403, detail="registration_closed")
    if not _batch_matches(run, student):
        raise HTTPException(status_code=403, detail="wrong_batch")

    try:
        created = _first(
            sb.table("course_enrollments")
            .insert({"run_id": run_id, "course_id": run["course_id"], "student_id": student["id"]})
            .execute()
            .data
        )
    except APIError as exc:
        if getattr(exc, "code", None) == "23505":  # registered by a parallel request
            return _registration(run, student, {}, already=True), False
        raise
    record_event("course_run_registration")
    return _registration(run, student, created or {}, already=False), True


def _registration(run: Dict[str, Any], student: Dict[str, Any], row: Dict[str, Any], *, already: bool):
    return RegistrationResponse(
        run_id=str(run["id"]),
        course_id=str(run["course_id"]),
        student_id=str(student["id"]),
        enrolled_at=row.get("enrolled_at") or row.get("created_at"),
        already_registered=already,
    )


def list_open_runs(user_id: str) -> OpenRunListResponse:
    sb = get_supabase_client()
    student = _student_for_user(sb, user_id)
    runs = (
        sb.table("course_runs").select(RUN_COLUMNS).eq("status", "open").order("ec_year", desc=True).execute().data
        or []
    )
    if not runs:
        return OpenRunListResponse(items=[])
    course_ids = list({str(r["course_id"]) for r in runs})
    courses = {
        str(c["id"]): c
        for c in (sb.table("courses").select("id,code,title").in_("id", course_ids).execute().data or [])
    }
    mine = {
        str(e["run_id"])
        for e in (
            sb.table("course_enrollments").select("run_id").eq("student_id", student["id"]).execute().data or []
        )
    }
    items: List[OpenRun] = []
    for r in runs:
        course = courses.get(str(r["course_id"]), {})
        items.append(
            OpenRun(
                id=str(r["id"]),
                course_id=str(r["course_id"]),
                course_code=course.get("code"),
                course_title=course.get("title"),
                ec_year=r["ec_year"],
                batch_year=r.get("batch_year"),
                can_register=_batch_matches(r, student),
                registered=str(r["id"]) in mine,
            )
        )
    return OpenRunListResponse(items=items)
