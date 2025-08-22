from typing import Optional
from core.config import get_settings

ALLOWED_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp"}

def validate_mime(mime: str) -> None:
    if mime not in ALLOWED_IMAGE_MIME:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="unsupported_media_type")

def build_media_url(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if path.startswith("http://") or path.startswith("https://"):
        return path
    settings = get_settings()
    base = str(settings.supabase_url).rstrip('/')
    return f"{base}/storage/v1/object/public/media/{path.lstrip('/')}" 
