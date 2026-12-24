from fastapi import APIRouter, Query, Depends, UploadFile, File
from typing import Optional, Dict, Any
from services.resources import (
    list_resources,
    get_resource,
    get_signed_download_url,
    create_resource,
    update_resource,
    delete_resource,
    upload_resource_asset,
)
from schemas.resources import ResourceCreate, ResourceUpdate, AssetUploadResult
from core.supabase.client import is_service_role_key_configured
import logging
from fastapi import HTTPException
from security.authz import get_current_user, require_role

router = APIRouter(prefix="/resources", tags=["Resources"])


@router.get("", dependencies=[Depends(get_current_user)])
def list_resources_route(
    type: Optional[str] = Query(None, pattern="^(academic|spiritual_book|song)$"),
    q: Optional[str] = Query(None, min_length=1, max_length=120),
    limit: int = Query(20, ge=1, le=100),
    cursor: Optional[str] = Query(None),
) -> Dict[str, Any]:
    return list_resources(type=type, q=q, limit=limit, cursor=cursor)


@router.get("/{resource_id}", dependencies=[Depends(get_current_user)])
def get_resource_route(resource_id: str) -> Dict[str, Any]:
    detail = get_resource(resource_id)
    return detail.model_dump()


@router.get("/{resource_id}/download-url", dependencies=[Depends(get_current_user)])
def get_signed_url_route(resource_id: str, assetId: str = Query(..., alias="assetId"), expires_in: int = Query(300, ge=60, le=3600)) -> Dict[str, Any]:
    return get_signed_download_url(resource_id, assetId, expires_in)


# Admin endpoints
@router.post("", dependencies=[Depends(require_role("admin"))])
def create_resource_route(payload: ResourceCreate) -> Dict[str, Any]:
    if not is_service_role_key_configured():
        logging.getLogger("resources").warning("service_role_key_missing; attempting create_resource with non-privileged key; may fail due to RLS")
    return create_resource(payload).model_dump()


@router.put("/{resource_id}", dependencies=[Depends(require_role("admin"))])
def update_resource_route(resource_id: str, payload: ResourceUpdate) -> Dict[str, Any]:
    if not is_service_role_key_configured():
        logging.getLogger("resources").warning("service_role_key_missing; attempting update_resource with non-privileged key; may fail due to RLS")
    return update_resource(resource_id, payload).model_dump()


@router.delete("/{resource_id}", status_code=204, dependencies=[Depends(require_role("admin"))])
def delete_resource_route(resource_id: str):
    if not is_service_role_key_configured():
        logging.getLogger("resources").warning("service_role_key_missing; attempting delete_resource with non-privileged key; may fail due to RLS")
    delete_resource(resource_id)
    return None


@router.post("/{resource_id}/assets", response_model=AssetUploadResult, dependencies=[Depends(require_role("admin"))])
def upload_asset_route(resource_id: str, kind: str = Query(..., pattern="^(pdf|doc|image)$"), file: UploadFile = File(...)):
    if not is_service_role_key_configured():
        logging.getLogger("resources").warning("service_role_key_missing; attempting upload_resource_asset with non-privileged key; may fail due to RLS")
    data = file.file.read()
    return upload_resource_asset(resource_id, kind, data, file.content_type or "application/octet-stream")
