"""Admin HTTP routes for the Q36 reporting system."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status

from schemas.reports import (
    ReportArchiveSummary,
    ReportDataSourceMeta,
    ReportGenerateRequest,
    ReportTemplateCreate,
    ReportTemplateItem,
    ReportTemplateUpdate,
    ScheduledRunResult,
)
from security.authz import UserContext, require_role
from services.reports import (
    create_template,
    delete_template,
    download_archive,
    generate_report,
    get_archive,
    list_archives,
    list_data_sources,
    list_templates,
    run_scheduled_reports,
    update_template,
)

router = APIRouter(prefix="/admin/reports", tags=["Reports"])


@router.get("/data-sources", response_model=List[ReportDataSourceMeta])
def get_report_data_sources_route(
    _admin: UserContext = Depends(require_role("admin")),
):
    return list_data_sources()


@router.get("/templates", response_model=List[ReportTemplateItem])
def list_report_templates_route(
    _admin: UserContext = Depends(require_role("admin")),
):
    return list_templates()


@router.post("/templates", response_model=ReportTemplateItem, status_code=status.HTTP_201_CREATED)
def create_report_template_route(
    payload: ReportTemplateCreate,
    admin: UserContext = Depends(require_role("admin")),
):
    return create_template(payload, actor_id=admin.user_id)


@router.patch("/templates/{template_id}", response_model=ReportTemplateItem)
def update_report_template_route(
    template_id: str,
    payload: ReportTemplateUpdate,
    _admin: UserContext = Depends(require_role("admin")),
):
    return update_template(template_id, payload)


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report_template_route(
    template_id: str,
    _admin: UserContext = Depends(require_role("admin")),
):
    delete_template(template_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/generate", response_model=ReportArchiveSummary, status_code=status.HTTP_201_CREATED)
def generate_report_route(
    payload: ReportGenerateRequest,
    admin: UserContext = Depends(require_role("admin")),
):
    return generate_report(payload, actor_id=admin.user_id, trigger_source="manual")


@router.post("/run-scheduled", response_model=ScheduledRunResult)
def run_scheduled_reports_route(
    _admin: UserContext = Depends(require_role("admin")),
):
    return run_scheduled_reports()


@router.get("/archives", response_model=List[ReportArchiveSummary])
def list_report_archives_route(
    data_source: Optional[str] = Query(default=None),
    template_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _admin: UserContext = Depends(require_role("admin")),
):
    return list_archives(data_source=data_source, template_id=template_id, limit=limit)


@router.get("/archives/{archive_id}", response_model=ReportArchiveSummary)
def get_report_archive_route(
    archive_id: str,
    _admin: UserContext = Depends(require_role("admin")),
):
    return get_archive(archive_id)


@router.get("/archives/{archive_id}/download")
def download_report_archive_route(
    archive_id: str,
    _admin: UserContext = Depends(require_role("admin")),
):
    raw_bytes, content_type, filename, sha256 = download_archive(archive_id)
    return Response(
        content=raw_bytes,
        media_type=content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Report-SHA256": sha256,
        },
    )
