"""Email notification channel adapter."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from utils.email import email_service


def send(
    recipient_emails: List[str],
    subject: str,
    body: str,
    preference_map: Optional[Dict[str, bool]] = None,
) -> Dict[str, Any]:
    """Send email notifications to recipients."""

    results: Dict[str, Any] = {}
    for email in recipient_emails:
        try:
            if preference_map is not None and not preference_map.get(email, True):
                results[email] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                continue

            ok = email_service.send_email(email, subject, body)
            results[email] = {"success": bool(ok)}
        except Exception as exc:  # pragma: no cover
            results[email] = {"success": False, "error": str(exc)}
    return results
