"""Telegram bot webhook (set once with scripts/set_telegram_webhook.py)."""

from __future__ import annotations

import hmac
from typing import Any, Dict, Optional

from fastapi import APIRouter, Header, HTTPException

from core.config import get_settings
from services.telegram_link import handle_update

router = APIRouter(prefix="/telegram", tags=["System"], include_in_schema=False)


@router.post("/webhook")
def telegram_webhook(
    update: Dict[str, Any],
    secret: Optional[str] = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
):
    expected = (get_settings().telegram_webhook_secret or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="telegram_not_configured")
    if not secret or not hmac.compare_digest(secret, expected):
        raise HTTPException(status_code=401, detail="invalid_telegram_secret")
    handle_update(update)
    return {"ok": True}  # always 2xx for a valid call, or Telegram keeps retrying the update
