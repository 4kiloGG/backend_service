"""Schemas for the Q36 reporting system (templates, generation, immutable archives)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

ReportDataSourceName = Literal["attendance", "students", "courses", "families", "events"]
ReportFormat = Literal["pdf", "csv", "xlsx"]
ScheduleFrequency = Literal["daily", "weekly", "monthly"]
TriggerSource = Literal["manual", "scheduled"]


class ReportColumnMeta(BaseModel):
    key: str
    label: str


class ReportDataSourceMeta(BaseModel):
    key: ReportDataSourceName
    label: str
    description: str
    columns: List[ReportColumnMeta]
    filters: List[str]


class ReportTemplateCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    data_source: ReportDataSourceName
    columns: List[str] = Field(default_factory=list)
    filters: Dict[str, Any] = Field(default_factory=dict)
    default_format: ReportFormat = "pdf"
    include_stamp_footer: bool = False
    footer_organization: Optional[str] = Field(default=None, max_length=200)
    footer_prepared_by: Optional[str] = Field(default=None, max_length=160)
    footer_approved_by: Optional[str] = Field(default=None, max_length=160)
    schedule_frequency: Optional[ScheduleFrequency] = None
    schedule_enabled: bool = False

    @model_validator(mode="after")
    def _validate_schedule(self) -> "ReportTemplateCreate":
        if self.schedule_enabled and self.schedule_frequency is None:
            raise ValueError("schedule_frequency is required when schedule_enabled is true")
        return self


class ReportTemplateUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=500)
    data_source: Optional[ReportDataSourceName] = None
    columns: Optional[List[str]] = None
    filters: Optional[Dict[str, Any]] = None
    default_format: Optional[ReportFormat] = None
    include_stamp_footer: Optional[bool] = None
    footer_organization: Optional[str] = Field(default=None, max_length=200)
    footer_prepared_by: Optional[str] = Field(default=None, max_length=160)
    footer_approved_by: Optional[str] = Field(default=None, max_length=160)
    schedule_frequency: Optional[ScheduleFrequency] = None
    schedule_enabled: Optional[bool] = None


class ReportTemplateItem(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    data_source: ReportDataSourceName
    columns: List[str] = Field(default_factory=list)
    filters: Dict[str, Any] = Field(default_factory=dict)
    default_format: ReportFormat = "pdf"
    include_stamp_footer: bool = False
    footer_organization: Optional[str] = None
    footer_prepared_by: Optional[str] = None
    footer_approved_by: Optional[str] = None
    schedule_frequency: Optional[ScheduleFrequency] = None
    schedule_enabled: bool = False
    next_run_at: Optional[datetime] = None
    last_run_at: Optional[datetime] = None
    created_by: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class ReportGenerateRequest(BaseModel):
    template_id: Optional[str] = None
    title: Optional[str] = Field(default=None, max_length=200)
    data_source: Optional[ReportDataSourceName] = None
    format: Optional[ReportFormat] = None
    columns: Optional[List[str]] = None
    filters: Optional[Dict[str, Any]] = None
    include_stamp_footer: Optional[bool] = None
    footer_organization: Optional[str] = Field(default=None, max_length=200)
    footer_prepared_by: Optional[str] = Field(default=None, max_length=160)
    footer_approved_by: Optional[str] = Field(default=None, max_length=160)

    @model_validator(mode="after")
    def _validate_target(self) -> "ReportGenerateRequest":
        if not self.template_id and not self.data_source:
            raise ValueError("Either template_id or data_source is required")
        return self


class ReportArchiveSummary(BaseModel):
    id: str
    template_id: Optional[str] = None
    title: str
    data_source: ReportDataSourceName
    format: ReportFormat
    columns: List[str] = Field(default_factory=list)
    filters: Dict[str, Any] = Field(default_factory=dict)
    include_stamp_footer: bool = False
    footer_organization: Optional[str] = None
    footer_prepared_by: Optional[str] = None
    footer_approved_by: Optional[str] = None
    row_count: int = 0
    filename: str
    content_type: str
    byte_size: int = 0
    sha256: str
    trigger_source: TriggerSource = "manual"
    generated_by: Optional[str] = None
    generated_at: Optional[datetime] = None


class ScheduledRunResult(BaseModel):
    executed_count: int
    archives: List[ReportArchiveSummary]
