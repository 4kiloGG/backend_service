"""Service layer for Q36 report templates, on-demand/scheduled generation, and immutable archives."""

from __future__ import annotations

import base64
import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all
from schemas.reports import (
    ReportArchiveSummary,
    ReportDataSourceMeta,
    ReportGenerateRequest,
    ReportTemplateCreate,
    ReportTemplateItem,
    ReportTemplateUpdate,
    ScheduledRunResult,
    ScheduleFrequency,
)
from services.reports.data_sources import DATA_SOURCES, fetch_report_rows, resolve_columns
from services.reports.exporters import FooterConfig, render_report

_SCHEDULE_DELTAS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
    "monthly": timedelta(days=30),
}

_ARCHIVE_SUMMARY_COLUMNS = (
    "id,template_id,title,data_source,format,columns,filters,"
    "include_stamp_footer,footer_organization,footer_prepared_by,footer_approved_by,"
    "row_count,filename,content_type,byte_size,sha256,trigger_source,generated_by,generated_at"
)


def _now() -> datetime:
    now = clock.now()
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _parse_dt(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _next_run_iso(
    schedule_enabled: bool,
    schedule_frequency: Optional[ScheduleFrequency],
    base_time: datetime,
) -> Optional[str]:
    if not schedule_enabled or not schedule_frequency:
        return None
    return (base_time + _SCHEDULE_DELTAS[schedule_frequency]).isoformat()


def _safe_filename(title: str, data_source: str, ts: datetime, ext: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:48] or data_source
    return f"{slug}_{ts.strftime('%Y%m%d_%H%M%S')}.{ext}"


def _to_archive_summary(row: Dict[str, Any]) -> ReportArchiveSummary:
    data = {k: v for k, v in row.items() if k != "content_base64"}
    return ReportArchiveSummary(**data)


def list_data_sources() -> List[ReportDataSourceMeta]:
    return list(DATA_SOURCES.values())


def list_templates() -> List[ReportTemplateItem]:
    sb = get_supabase_client()
    rows = (
        sb.table("report_templates")
        .select("*")
        .order("created_at", desc=True)
        .execute()
        .data
        or []
    )
    return [ReportTemplateItem(**row) for row in rows]


def _get_template_row(sb, template_id: str) -> Dict[str, Any]:
    rows = (
        sb.table("report_templates")
        .select("*")
        .eq("id", template_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Report template not found")
    return rows[0]


def create_template(payload: ReportTemplateCreate, actor_id: str) -> ReportTemplateItem:
    resolve_columns(payload.data_source, payload.columns or None)
    now = _now()
    row = {
        "name": payload.name.strip(),
        "description": payload.description,
        "data_source": payload.data_source,
        "columns": payload.columns,
        "filters": payload.filters,
        "default_format": payload.default_format,
        "include_stamp_footer": payload.include_stamp_footer,
        "footer_organization": payload.footer_organization,
        "footer_prepared_by": payload.footer_prepared_by,
        "footer_approved_by": payload.footer_approved_by,
        "schedule_frequency": payload.schedule_frequency,
        "schedule_enabled": payload.schedule_enabled,
        "next_run_at": _next_run_iso(payload.schedule_enabled, payload.schedule_frequency, now),
        "last_run_at": None,
        "created_by": actor_id,
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    sb = get_supabase_client()
    inserted = sb.table("report_templates").insert(row).execute().data or []
    return ReportTemplateItem(**(inserted[0] if inserted else row))


def update_template(template_id: str, payload: ReportTemplateUpdate) -> ReportTemplateItem:
    sb = get_supabase_client()
    existing = _get_template_row(sb, template_id)
    patch = payload.model_dump(exclude_unset=True)
    if not patch:
        return ReportTemplateItem(**existing)

    data_source = patch.get("data_source", existing["data_source"])
    columns = patch.get("columns", existing.get("columns") or [])
    if "data_source" in patch or "columns" in patch:
        resolve_columns(data_source, columns or None)

    schedule_enabled = patch.get("schedule_enabled", bool(existing.get("schedule_enabled")))
    schedule_frequency = patch.get("schedule_frequency", existing.get("schedule_frequency"))
    if schedule_enabled and not schedule_frequency:
        raise HTTPException(
            status_code=422,
            detail="schedule_frequency is required when schedule_enabled is true",
        )

    now = _now()
    if "schedule_enabled" in patch or "schedule_frequency" in patch:
        patch["next_run_at"] = _next_run_iso(schedule_enabled, schedule_frequency, now)
    if "name" in patch and isinstance(patch["name"], str):
        patch["name"] = patch["name"].strip()
    patch["updated_at"] = now.isoformat()

    updated = sb.table("report_templates").update(patch).eq("id", template_id).execute().data or []
    merged = updated[0] if updated else {**existing, **patch}
    return ReportTemplateItem(**merged)


def delete_template(template_id: str) -> None:
    sb = get_supabase_client()
    _get_template_row(sb, template_id)
    sb.table("report_templates").delete().eq("id", template_id).execute()


def generate_report(
    payload: ReportGenerateRequest,
    actor_id: Optional[str],
    trigger_source: str = "manual",
) -> ReportArchiveSummary:
    sb = get_supabase_client()
    template: Optional[Dict[str, Any]] = None
    if payload.template_id:
        template = _get_template_row(sb, payload.template_id)

    data_source = payload.data_source or (template["data_source"] if template else None)
    if not data_source:
        raise HTTPException(status_code=422, detail="Either template_id or data_source is required")

    fmt = payload.format or (template.get("default_format") if template else "pdf") or "pdf"
    title = (
        (payload.title or "").strip()
        or (template.get("name") if template else None)
        or f"{DATA_SOURCES[data_source].label} Report"
    )
    requested_columns = payload.columns if payload.columns is not None else (template.get("columns") if template else [])
    filters = payload.filters if payload.filters is not None else (template.get("filters") if template else {})

    include_footer = (
        payload.include_stamp_footer
        if payload.include_stamp_footer is not None
        else bool(template.get("include_stamp_footer")) if template else False
    )
    footer = FooterConfig(
        include_stamp_footer=include_footer,
        organization=(
            payload.footer_organization
            if payload.footer_organization is not None
            else template.get("footer_organization") if template else None
        ),
        prepared_by=(
            payload.footer_prepared_by
            if payload.footer_prepared_by is not None
            else template.get("footer_prepared_by") if template else None
        ),
        approved_by=(
            payload.footer_approved_by
            if payload.footer_approved_by is not None
            else template.get("footer_approved_by") if template else None
        ),
    )

    resolved_cols, rows = fetch_report_rows(sb, data_source, requested_columns or None, filters or {})
    now = _now()
    raw_bytes, content_type, ext = render_report(
        fmt=fmt,
        title=title,
        data_source=data_source,
        columns=resolved_cols,
        rows=rows,
        filters=filters or {},
        generated_at=now,
        footer=footer,
    )
    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    filename = _safe_filename(title, data_source, now, ext)

    archive_row = {
        "template_id": template["id"] if template else None,
        "title": title,
        "data_source": data_source,
        "format": fmt,
        "columns": [c.key for c in resolved_cols],
        "filters": filters or {},
        "include_stamp_footer": footer.include_stamp_footer,
        "footer_organization": footer.organization,
        "footer_prepared_by": footer.prepared_by,
        "footer_approved_by": footer.approved_by,
        "row_count": len(rows),
        "filename": filename,
        "content_type": content_type,
        "content_base64": base64.b64encode(raw_bytes).decode("ascii"),
        "byte_size": len(raw_bytes),
        "sha256": sha256,
        "trigger_source": trigger_source,
        "generated_by": actor_id,
        "generated_at": now.isoformat(),
    }
    inserted = sb.table("report_archives").insert(archive_row).execute().data or []
    saved = inserted[0] if inserted else archive_row
    return _to_archive_summary(saved)


def run_scheduled_reports() -> ScheduledRunResult:
    sb = get_supabase_client()
    now = _now()
    templates = read_all(
        lambda: sb.table("report_templates").select("*").eq("schedule_enabled", True)
    )
    archives: List[ReportArchiveSummary] = []
    for tpl in templates:
        freq = tpl.get("schedule_frequency")
        if freq not in _SCHEDULE_DELTAS:
            continue
        next_run_dt = _parse_dt(tpl.get("next_run_at"))
        if next_run_dt is not None and next_run_dt > now:
            continue
        # Move the schedule on first, and only if it hasn't moved: one of two overlapping runs makes the report.
        due = tpl.get("next_run_at")
        following = (now + _SCHEDULE_DELTAS[freq]).isoformat()
        claim = sb.table("report_templates").update({"next_run_at": following}).eq("id", tpl["id"])
        claim = claim.is_("next_run_at", None) if due is None else claim.eq("next_run_at", due)
        if not claim.execute().data:
            continue
        try:
            archive = generate_report(
                ReportGenerateRequest(template_id=str(tpl["id"])),
                actor_id=tpl.get("created_by"),
                trigger_source="scheduled",
            )
        except Exception:
            sb.table("report_templates").update({"next_run_at": due}).eq("id", tpl["id"]).execute()  # still due
            raise
        archives.append(archive)
        sb.table("report_templates").update(
            {"last_run_at": now.isoformat(), "updated_at": now.isoformat()}
        ).eq("id", tpl["id"]).execute()

    return ScheduledRunResult(executed_count=len(archives), archives=archives)


def list_archives(
    data_source: Optional[str] = None,
    template_id: Optional[str] = None,
    limit: int = 50,
) -> List[ReportArchiveSummary]:
    sb = get_supabase_client()
    query = sb.table("report_archives").select(_ARCHIVE_SUMMARY_COLUMNS)
    if data_source:
        query = query.eq("data_source", data_source)
    if template_id:
        query = query.eq("template_id", template_id)
    rows = query.order("generated_at", desc=True).limit(min(max(limit, 1), 200)).execute().data or []
    return [_to_archive_summary(row) for row in rows]


def get_archive(archive_id: str) -> ReportArchiveSummary:
    sb = get_supabase_client()
    rows = (
        sb.table("report_archives")
        .select(_ARCHIVE_SUMMARY_COLUMNS)
        .eq("id", archive_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Report archive not found")
    return _to_archive_summary(rows[0])


def download_archive(archive_id: str) -> Tuple[bytes, str, str, str]:
    sb = get_supabase_client()
    rows = (
        sb.table("report_archives")
        .select("filename,content_type,content_base64,sha256")
        .eq("id", archive_id)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Report archive not found")
    row = rows[0]
    raw_bytes = base64.b64decode(row["content_base64"])
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    expected_sha = str(row.get("sha256") or "")
    if expected_sha and actual_sha != expected_sha:
        raise HTTPException(status_code=500, detail="Archived report integrity check failed")
    return raw_bytes, row["content_type"], row["filename"], actual_sha
