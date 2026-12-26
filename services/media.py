import logging
from typing import Optional, Set
from core.config import get_settings
from core.supabase.client import get_supabase_client

ALLOWED_IMAGE_MIME = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_AUDIO_MIME = {
    "audio/mpeg",  # .mp3
    "audio/mp3",
    "audio/aac",
    "audio/wav",
    "audio/x-wav",
    "audio/webm",
    "audio/ogg",
    "audio/mp4",   # m4a
    "audio/x-m4a",
}

logger = logging.getLogger(__name__)
_ensured_buckets: Set[str] = set()

def validate_mime(mime: str, allow_audio: bool = False) -> None:
    allowed = set(ALLOWED_IMAGE_MIME)
    if allow_audio:
        allowed |= ALLOWED_AUDIO_MIME
    if mime not in allowed:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="unsupported_media_type")

def ensure_bucket(bucket: str, *, public: bool = True) -> None:
    """Create ``bucket`` if it doesn't exist. A failure is logged and retried on the next call."""
    if bucket in _ensured_buckets:
        return
    sb = get_supabase_client()
    try:
        existing = {getattr(b, "name", None) or getattr(b, "id", None) for b in sb.storage.list_buckets()}
        if bucket not in existing:
            try:
                # storage3 >= 2.x takes the options in a dict
                sb.storage.create_bucket(bucket, options={"public": public})
            except TypeError:
                # older storage3 versions take `public` as a keyword argument
                sb.storage.create_bucket(bucket, public=public)
    except Exception:
        logger.exception("could not ensure storage bucket %s", bucket)
        return
    _ensured_buckets.add(bucket)

def ensure_media_bucket() -> None:
    settings = get_settings()
    ensure_bucket(settings.media_bucket, public=True)

def ensure_profile_bucket() -> None:
    settings = get_settings()
    ensure_bucket(settings.profile_bucket, public=True)

def build_public_url(path: Optional[str], *, bucket: str) -> Optional[str]:
    if not path:
        return None
    if path.startswith("http://") or path.startswith("https://"):
        return path
    settings = get_settings()
    base = str(settings.supabase_url).rstrip('/')
    # Avoid accidental double slashes while preserving nested folders
    return f"{base}/storage/v1/object/public/{bucket}/{path.lstrip('/')}"

def build_media_url(path: Optional[str]) -> Optional[str]:
    settings = get_settings()
    return build_public_url(path, bucket=settings.media_bucket)

def build_profile_url(path: Optional[str]) -> Optional[str]:
    settings = get_settings()
    return build_public_url(path, bucket=settings.profile_bucket)
