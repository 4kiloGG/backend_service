from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field, model_validator

from utils.ethiopian_calendar import MAX_EC_YEAR, MIN_EC_YEAR


class Semester(BaseModel):
    id: str
    ec_year: int = Field(..., ge=MIN_EC_YEAR, le=MAX_EC_YEAR)
    semester_number: int = Field(..., ge=1, le=2)
    name: Optional[str] = None
    starts_on: date
    ends_on: date
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class SemesterUpsertRequest(BaseModel):
    starts_on: date
    ends_on: date
    name: Optional[str] = Field(None, max_length=120)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.ends_on <= self.starts_on:
            raise ValueError("ends_on must be after starts_on")
        return self


class SemesterListResponse(BaseModel):
    items: List[Semester]


class AutoCompleteRunsResponse(BaseModel):
    completed_count: int
    completed_run_ids: List[str]
