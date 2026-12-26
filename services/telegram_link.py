"""Link a student's Telegram chat so the bot can message them.

Telegram bots can't message someone by username: the person must start a chat with the
bot first. The app asks for a one-time link (t.me/<bot>?start=<code>); pressing Start sends
"/start <code>" to our webhook, which stores that chat id on the student.
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

import httpx
from fastapi import HTTPException

from core import clock
from core.config import get_settings
from core.supabase.client import get_supabase_client
from services.notifications.channels.telegram import normalize_telegram_username

logger = logging.getLogger("notifications.telegram_link")

CODE_LIFETIME = timedelta(minutes=15)


def _parse(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _bot() -> tuple[str, str]:
    settings = get_settings()
    if not settings.telegram_bot_token or not settings.telegram_bot_username:
        raise HTTPException(status_code=503, detail="telegram_not_configured")
    return settings.telegram_bot_token, settings.telegram_bot_username.lstrip("@")


def _student_id(sb, user_id: str) -> str:
    rows = sb.table("students").select("id").eq("user_id", user_id).limit(1).execute().data or []
    if not rows:
        raise HTTPException(status_code=404, detail="student_not_found")
    return str(rows[0]["id"])


def create_link(user_id: str) -> Dict[str, Any]:
    _, bot_username = _bot()
    sb = get_supabase_client()
    student_id = _student_id(sb, user_id)
    code = secrets.token_urlsafe(24)  # Telegram allows up to 64 of [A-Za-z0-9_-]
    expires_at = clock.now() + CODE_LIFETIME
    sb.table("telegram_link_codes").insert(
        {"student_id": student_id, "code_hash": _hash(code), "expires_at": expires_at.isoformat()}
    ).execute()
    return {"url": f"https://t.me/{bot_username}?start={code}", "expires_at": expires_at}


def unlink(user_id: str) -> None:
    sb = get_supabase_client()
    sb.table("students").update({"telegram_chat_id": None}).eq("id", _student_id(sb, user_id)).execute()


def _reply(chat_id: Any, text: str) -> None:
    token = get_settings().telegram_bot_token
    try:
        httpx.post(f"https://api.telegram.org/bot{token}/sendMessage",
                   json={"chat_id": chat_id, "text": text}, timeout=10.0)
    except Exception:
        logger.warning("telegram reply failed", exc_info=True)


def handle_update(update: Dict[str, Any]) -> None:
    """Handle one webhook update. Only "/start <code>" does anything."""
    message = update.get("message") or {}
    text = str(message.get("text") or "").strip()
    chat_id = (message.get("chat") or {}).get("id")
    if chat_id is None or not text.startswith("/start"):
        return
    code = text[len("/start"):].strip()
    if not code:
        _reply(chat_id, "Open the Gibi Gubae app and tap “Link Telegram” to connect this chat.")
        return

    sb = get_supabase_client()
    now = clock.now()
    rows = (
        sb.table("telegram_link_codes").select("id,student_id,expires_at,used_at")
        .eq("code_hash", _hash(code)).limit(1).execute().data
        or []
    )
    row = rows[0] if rows else None
    usable = bool(row) and not row.get("used_at") and _parse(row["expires_at"]) > now
    # Use the code up only if nobody has: Telegram may deliver the same message twice at once.
    if not usable or not (
        sb.table("telegram_link_codes").update({"used_at": now.isoformat()})
        .eq("id", row["id"]).is_("used_at", None).execute().data
    ):
        _reply(chat_id, "This link has expired. Open the app and tap “Link Telegram” again.")
        return

    chat = str(chat_id)
    username: Optional[str]
    try:
        username = normalize_telegram_username((message.get("from") or {}).get("username"))
    except ValueError:
        username = None
    # One chat, one student: unlink it from any other account first.
    sb.table("students").update({"telegram_chat_id": None}).eq("telegram_chat_id", chat).execute()
    changes: Dict[str, Any] = {"telegram_chat_id": chat}
    if username:
        changes["telegram_username"] = username
    sb.table("students").update(changes).eq("id", row["student_id"]).execute()
    _reply(chat_id, "Telegram is linked. You'll get Gibi Gubae messages here.")
