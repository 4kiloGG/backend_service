from typing import List, Dict, Any, Optional
from utils.email import email_service


def send_email(user_emails: List[str], subject: str, body: str, preference_map: Optional[Dict[str, bool]] = None) -> Dict[str, Any]:
    """Send email to a list of recipient emails.

    preference_map (optional) is a mapping of recipient identifier (email) -> bool
    that indicates whether sending is allowed for that recipient. When provided,
    the adapter will skip recipients where preference_map[email] is False.
    """
    results: Dict[str, Any] = {}
    for email in user_emails:
        try:
            if preference_map is not None and email in preference_map and not preference_map[email]:
                results[email] = {"success": False, "skipped": True, "reason": "preference_disabled"}
                continue

            ok = email_service.send_email(email, subject, body)
            results[email] = {"success": bool(ok)}
        except Exception as e:
            results[email] = {"success": False, "error": str(e)}
    return results
