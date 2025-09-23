import uuid
from fastapi import HTTPException
from typing import Union

def ensure_uuid(id_val: Union[str, uuid.UUID], field_name: str = "id") -> uuid.UUID:
    """Normalize and validate a UUID value.

    Accepts either a uuid.UUID instance or a string. Strings are trimmed so that
    accidental leading/trailing whitespace from client code does not cause hard
    to diagnose 422 errors. Raises HTTP 422 with a consistent detail message if
    the value cannot be parsed.
    """
    if isinstance(id_val, uuid.UUID):
        return id_val
    if not isinstance(id_val, str):
        raise HTTPException(status_code=422, detail=f"Invalid UUID for {field_name}")
    raw = id_val.strip()
    try:
        return uuid.UUID(raw)
    except Exception:
        raise HTTPException(status_code=422, detail=f"Invalid UUID for {field_name}")
