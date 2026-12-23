"""Telegram notification channel helper (Q29)."""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

import httpx

from core.config import get_settings

logger = logging.getLogger("notifications.telegram")

_TELEGRAM_USERNAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{3,31}$")


def normalize_telegram_username(value: Optional[str]) -> Optional[str]:
    """Strip whitespace and leading '@', validate handle format, or return None if empty."""
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    if cleaned.startswith("@"):
        cleaned = cleaned[1:].strip()
    if not cleaned:
        return None
    if not _TELEGRAM_USERNAME_RE.match(cleaned):
        raise ValueError("invalid_telegram_username")
    return cleaned


def send_telegram_messages(
    recipients: List[Dict[str, Any]],
    text: str,
) -> Dict[str, Dict[str, Any]]:
    """Send a Telegram message to each linked recipient; gracefully skip when unconfigured."""
    results: Dict[str, Dict[str, Any]] = {}
    if not recipients:
        return results

    token = get_settings().telegram_bot_token
    if not token:
        for rec in recipients:
            uid = str(rec.get("user_id") or rec.get("id") or "")
            if uid:
                results[uid] = {
                    "success": False,
                    "skipped": True,
                    "reason": "telegram_not_configured",
                }
        return results

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for rec in recipients:
        uid = str(rec.get("user_id") or rec.get("id") or "")
        if not uid:
            continue
        chat_id = rec.get("telegram_chat_id")
        if not chat_id:
            results[uid] = {
                "success": False,
                "skipped": True,
                "reason": "telegram_chat_not_linked",
                "telegram_username": rec.get("telegram_username"),
            }
            continue
        try:
            resp = httpx.post(
                url,
                json={"chat_id": str(chat_id), "text": text},
                timeout=10.0,
            )
            if 200 <= resp.status_code < 300:
                results[uid] = {"success": True}
            else:
                results[uid] = {
                    "success": False,
                    "error": f"telegram_http_{resp.status_code}",
                }
        except Exception as exc:
            logger.warning("telegram delivery failed for %s: %s", uid, exc)
            results[uid] = {"success": False, "error": str(exc)}
    return results
