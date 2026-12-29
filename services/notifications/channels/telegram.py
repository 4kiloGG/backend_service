"""Telegram notification channel helper (Q29)."""

from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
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


# Telegram lets a bot send about 30 messages a second; stay under it.
MESSAGES_PER_SECOND = 25
PARALLEL_SENDS = 10
MAX_ATTEMPTS = 3

_sleep = time.sleep


def _client() -> httpx.Client:
    return httpx.Client(timeout=10.0)


class _Pacer:
    """Hands out send times at most ``rate`` per second, shared by every sending thread."""

    def __init__(self, rate: float):
        self._gap = 1.0 / rate
        self._next = time.monotonic()
        self._lock = threading.Lock()

    def wait_turn(self) -> None:
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._next)
            self._next = slot + self._gap
        if slot > now:
            _sleep(slot - now)


def _retry_after(resp: httpx.Response) -> float:
    try:
        return float(resp.json().get("parameters", {}).get("retry_after", 1))
    except Exception:
        return 1.0


def _send_one(client: httpx.Client, pacer: _Pacer, url: str, chat_id: str, text: str) -> Dict[str, Any]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        pacer.wait_turn()
        resp = client.post(url, json={"chat_id": chat_id, "text": text})
        if 200 <= resp.status_code < 300:
            return {"success": True}
        if resp.status_code == 429 and attempt < MAX_ATTEMPTS:
            _sleep(_retry_after(resp))
            continue
        return {"success": False, "error": f"telegram_http_{resp.status_code}"}
    return {"success": False, "error": "telegram_http_429"}


def send_telegram_messages(
    recipients: List[Dict[str, Any]],
    text: str,
) -> Dict[str, Dict[str, Any]]:
    """Send a Telegram message to each linked recipient, several at a time under the rate limit.

    Returns a result per user id: ``{"success": True}``, a failure with ``error``, or a skip
    with ``reason`` (no bot configured, or the student hasn't linked Telegram).
    """
    results: Dict[str, Dict[str, Any]] = {}
    token = get_settings().telegram_bot_token
    to_send: List[Dict[str, Any]] = []
    for rec in recipients:
        uid = str(rec.get("user_id") or rec.get("id") or "")
        if not uid:
            continue
        if not token:
            results[uid] = {"success": False, "skipped": True, "reason": "telegram_not_configured"}
        elif not rec.get("telegram_chat_id"):
            results[uid] = {
                "success": False,
                "skipped": True,
                "reason": "telegram_chat_not_linked",
                "telegram_username": rec.get("telegram_username"),
            }
        else:
            to_send.append({"uid": uid, "chat_id": str(rec["telegram_chat_id"])})
    if not to_send:
        return results

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    pacer = _Pacer(MESSAGES_PER_SECOND)

    def deliver(item: Dict[str, str]) -> Dict[str, Any]:
        try:
            return _send_one(client, pacer, url, item["chat_id"], text)
        except Exception as exc:
            logger.warning("telegram delivery failed for %s: %s", item["uid"], exc)
            return {"success": False, "error": str(exc)}

    with _client() as client, ThreadPoolExecutor(max_workers=PARALLEL_SENDS) as pool:
        for item, outcome in zip(to_send, pool.map(deliver, to_send)):
            results[item["uid"]] = outcome
    return results
