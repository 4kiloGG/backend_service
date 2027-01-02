"""Which app version is the newest, for people who installed the APK from Telegram."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from core.config import get_settings

router = APIRouter(prefix="/app", tags=["System"])


class AppVersionResponse(BaseModel):
    latest_version: str | None = Field(None, description="Newest shared APK, e.g. 1.1.0; null when not set")
    download_url: str | None = Field(None, description="Where to get it, e.g. the Telegram post")


@router.get("/version", response_model=AppVersionResponse)
def app_version():
    settings = get_settings()
    return AppVersionResponse(latest_version=settings.app_latest_version, download_url=settings.app_download_url)
