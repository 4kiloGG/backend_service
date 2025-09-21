import uuid
from fastapi import HTTPException

def ensure_uuid(id_val: str, field_name: str = "id") -> uuid.UUID:
    try:
        return uuid.UUID(id_val)
    except Exception:
        raise HTTPException(status_code=422, detail=f"Invalid UUID for {field_name}")
