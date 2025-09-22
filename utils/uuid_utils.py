import uuid
from fastapi import HTTPException
from typing import Any

def ensure_uuid(id_val: str, field_name: str = "id") -> uuid.UUID:
    """Validate a value is a UUID and return the uuid.UUID object.

    NOTE: Most service layers should prefer ensure_uuid_str so that downstream
    Supabase/PostgREST comparisons are done with strings, avoiding type mismatch
    errors when columns are text or when the client library doesn't auto-cast.
    """
    try:
        return uuid.UUID(str(id_val))
    except Exception:
        raise HTTPException(status_code=422, detail=f"Invalid UUID for {field_name}")

def ensure_uuid_str(id_val: str, field_name: str = "id") -> str:
    """Return a canonical string form of a UUID after validation."""
    return str(ensure_uuid(id_val, field_name))

def normalize_uuids(obj: Any) -> Any:
    """Recursively convert uuid.UUID instances within a structure to strings.

    This prevents issues such as:
      - operator does not exist: text = uuid (when comparing uuid object to text column)
      - JSON serialization errors inserting raw uuid.UUID
    """
    if isinstance(obj, uuid.UUID):
        return str(obj)
    if isinstance(obj, list):
        return [normalize_uuids(v) for v in obj]
    if isinstance(obj, dict):
        return {k: normalize_uuids(v) for k, v in obj.items()}
    return obj
