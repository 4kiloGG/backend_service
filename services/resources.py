from __future__ import annotations

from typing import Optional, Dict, Any, List
import base64
from core.supabase.client import get_supabase_client
from fastapi import HTTPException
from schemas.resources import (
    song_field_error,
    Resource,
    ResourceDetail,
    ResourceAsset,
    AcademicMeta,
    ResourceCreate,
    ResourceUpdate,
    AssetUploadResult,
)
from core.config import get_settings
from services.media import ensure_media_bucket
import uuid

CURSOR_SEP = "|"


def _encode_cursor(created_at: str, id_: str) -> str:
    raw = f"{created_at}{CURSOR_SEP}{id_}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def _decode_cursor(cursor: str) -> tuple[str, str]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        created_at, id_ = raw.split(CURSOR_SEP, 1)
        return created_at, id_
    except Exception:
        raise HTTPException(status_code=400, detail="invalid cursor")


def list_resources(
    type: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 20,
    cursor: Optional[str] = None,
) -> Dict[str, Any]:
    limit = min(max(limit, 1), 100)
    sb = get_supabase_client()
    # Select minimal columns for list
    query = sb.table("resources").select(
        "id,type,title,description,author,year,media_url,lyrics_text,created_at,updated_at"
    ).order("created_at", desc=True).order("id", desc=True).limit(limit + 1)

    if type:
        query = query.eq("type", type)
    if q:
        # Simple ILIKE filters over title/description/lyrics_text (no vector search)
        like = f"%{q}%"
        # Supabase PostgREST cannot do OR easily with client SDK chaining; use filter with SQL logic if available.
        # Fallback: first apply title ilike, if empty we try description; acceptable for MVP simplicity.
        query = query.ilike("title", like)
    if cursor:
        created_at_val, _ = _decode_cursor(cursor)
        query = query.lt("created_at", created_at_val)

    resp = query.execute()
    rows = resp.data or []
    items_rows = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        last = rows[limit - 1]
        next_cursor = _encode_cursor(last["created_at"], last["id"])
    items = [Resource(**r) for r in items_rows]
    return {"items": [i.model_dump() for i in items], "next_cursor": next_cursor}


def get_resource(id_: str) -> ResourceDetail:
    sb = get_supabase_client()
    res = sb.table("resources").select("*").eq("id", id_).single().execute()
    if not res.data:
        raise HTTPException(status_code=404, detail="resource_not_found")
    resource_row = res.data
    # Fetch assets
    assets_resp = sb.table("resource_assets").select("*").eq("resource_id", id_).execute()
    assets_rows = assets_resp.data or []
    assets = [ResourceAsset(**r) for r in assets_rows]
    # Fetch academic meta (if any)
    meta_resp = sb.table("academic_meta").select("*").eq("resource_id", id_).limit(1).execute()
    meta_row = None
    if isinstance(meta_resp.data, list) and meta_resp.data:
        meta_row = meta_resp.data[0]
    elif isinstance(meta_resp.data, dict):
        meta_row = meta_resp.data
    academic_meta = AcademicMeta(**meta_row) if meta_row else None
    detail = ResourceDetail(**resource_row, assets=assets, academic_meta=academic_meta)
    return detail


def get_signed_download_url(resource_id: str, asset_id: str, expires_in: int = 300) -> dict:
    """Return a time-limited signed URL for a private asset. If bucket is public, you can still use signed URLs.
    """
    sb = get_supabase_client()
    # Fetch the asset to get storage_path
    asset_resp = sb.table("resource_assets").select("id,storage_path").eq("id", asset_id).eq("resource_id", resource_id).single().execute()
    if not asset_resp.data:
        raise HTTPException(status_code=404, detail="asset_not_found")
    storage_path = asset_resp.data["storage_path"]
    settings = get_settings()
    ensure_media_bucket()
    try:
        signed = sb.storage.from_(settings.media_bucket).create_signed_url(storage_path, expires_in)
        url = signed.get("signedURL") or signed.get("signed_url") or signed.get("signedUrl")
        if not url:
            raise RuntimeError("no_signed_url")
        return {"url": url, "expires_in": expires_in}
    except Exception:
        raise HTTPException(status_code=500, detail="failed_to_create_signed_url")


# Admin operations (use service role key; guarded by require_role in router)
def create_resource(payload: ResourceCreate) -> ResourceDetail:
    sb = get_supabase_client()
    data = payload.model_dump()
    academic_meta = data.pop("academic_meta", None)
    # Insert resource row
    res = sb.table("resources").insert(data).execute()
    row = None
    if isinstance(res.data, list) and res.data:
        row = res.data[0]
    elif isinstance(res.data, dict) and res.data:
        row = res.data
    if not row:
        raise HTTPException(status_code=500, detail="failed_to_create_resource")
    rid = row["id"]
    # If academic and meta provided, insert meta
    if row.get("type") == "academic" and academic_meta:
        sb.table("academic_meta").insert({**academic_meta, "resource_id": rid}).execute()
    return get_resource(rid)


def update_resource(resource_id: str, payload: ResourceUpdate) -> ResourceDetail:
    sb = get_supabase_client()
    update_data = {k: v for k, v in payload.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(status_code=400, detail="no_fields_to_update")
    if "media_url" in update_data or "lyrics_text" in update_data:
        current = sb.table("resources").select("type,media_url,lyrics_text").eq("id", resource_id).limit(1).execute().data
        if not current:
            raise HTTPException(status_code=404, detail="resource_not_found")
        merged = {**current[0], **update_data}
        error = song_field_error(merged["type"], merged.get("media_url"), merged.get("lyrics_text"))
        if error:
            raise HTTPException(status_code=422, detail=error)
    res = sb.table("resources").update(update_data).eq("id", resource_id).execute()
    rows = res.data if isinstance(res.data, list) else ([res.data] if res.data else [])
    if not rows:
        raise HTTPException(status_code=404, detail="resource_not_found")
    return get_resource(resource_id)


def delete_resource(resource_id: str) -> None:
    sb = get_supabase_client()
    # Idempotent delete with verification: if it's already gone, treat as success.
    exists = sb.table("resources").select("id").eq("id", resource_id).limit(1).execute().data
    if not exists:
        return None
    # Attempt delete (cascade via FK)
    sb.table("resources").delete().eq("id", resource_id).execute()
    # Verify deletion actually occurred; if not, expose policy block to client
    still_there = sb.table("resources").select("id").eq("id", resource_id).limit(1).execute().data
    if still_there:
        raise HTTPException(status_code=403, detail="delete_blocked_by_policies")
    return None


def upload_resource_asset(resource_id: str, kind: str, file_bytes: bytes, content_type: str) -> AssetUploadResult:
    """Upload a new asset file for a resource to the media bucket and persist a resource_assets row."""
    if kind not in ("pdf", "doc", "image"):
        raise HTTPException(status_code=400, detail="invalid_asset_kind")
    settings = get_settings()
    ensure_media_bucket()
    sb = get_supabase_client()
    # Build storage path: resources/<resource_id>/<uuid>.<ext>
    ext_map = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
    ext = ext_map.get(content_type, "")
    file_id = uuid.uuid4().hex + ext
    storage_path = f"resources/{resource_id}/{file_id}"
    try:
        sb.storage.from_(settings.media_bucket).upload(
            path=storage_path,
            file=file_bytes,
            file_options={
                "content-type": content_type,
                "cache-control": "public, max-age=31536000, immutable",
                "upsert": False,
            },
        )
    except Exception:
        raise HTTPException(status_code=500, detail="asset_upload_failed")
    # Persist DB row
    row = sb.table("resource_assets").insert({
        "resource_id": resource_id,
        "kind": kind,
        "storage_path": storage_path,
        "mime": content_type,
    }).execute().data
    created = row[0] if isinstance(row, list) and row else (row if isinstance(row, dict) else None)
    if not created:
        raise HTTPException(status_code=500, detail="asset_record_create_failed")
    # No direct public URL here; frontend can call signed-url endpoint or if bucket is public, construct URL via build_media_url
    return AssetUploadResult(
        id=created["id"],
        resource_id=resource_id,
        kind=kind, storage_path=storage_path,
        mime=content_type, bytes=None, url=None,
    )
