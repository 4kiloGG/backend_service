from typing import Optional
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

_bucket_ensured: bool = False

def validate_mime(mime: str, allow_audio: bool = False) -> None:
    allowed = set(ALLOWED_IMAGE_MIME)
    if allow_audio:
        allowed |= ALLOWED_AUDIO_MIME
    if mime not in allowed:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="unsupported_media_type")

def ensure_media_bucket() -> None:
    """Idempotently ensure the media bucket exists and is public.

    Supabase will raise an error if the bucket already exists; we silently ignore.
    We only attempt this once per process to avoid per-request overhead.
    """
    global _bucket_ensured
    if _bucket_ensured:
        return
    settings = get_settings()
    sb = get_supabase_client()
    try:
        # public=True ensures objects readable without signed URL when bucket is public
        sb.storage.create_bucket(settings.media_bucket, public=True)
    except Exception:
        # Bucket likely exists – we don't differentiate here to avoid leaking details
        pass
    _bucket_ensured = True

def build_media_url(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if path.startswith("http://") or path.startswith("https://"):
        return path
    settings = get_settings()
    base = str(settings.supabase_url).rstrip('/')
    bucket = settings.media_bucket
    # Avoid accidental double slashes while preserving nested folders
    return f"{base}/storage/v1/object/public/{bucket}/{path.lstrip('/')}"
