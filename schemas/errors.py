"""The error envelope every error response uses."""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel


class FieldError(BaseModel):
    field: str
    location: str
    message: str


class ValidationErrorBody(BaseModel):
    code: str
    message: str
    fields: List[FieldError]


class ValidationErrorResponse(BaseModel):
    """A 422: the request's fields didn't pass validation. ``fields`` lists each problem."""

    error: ValidationErrorBody
    request_id: Optional[str] = None
