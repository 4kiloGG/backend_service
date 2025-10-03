"""Admin services for user management."""

from core.supabase.client import get_supabase_client
from schemas.account import AccountStatus
from typing import List, Dict, Any, Optional
from core.metrics import record_event
from utils.email import email_service


class AdminApprove:
    def __init__(self):
        self.supabase = get_supabase_client()

    def get_pending_users(self) -> List[Dict[str, Any]]:
        """Fetch all users with pending account status."""
        resp = (
            self.supabase.table("students")
            .select("id,user_id,first_name,last_name,email,phone,department,academic_year,created_at")
            .eq("account_verified", AccountStatus.PENDING.value)
            .execute()
        )
        if hasattr(resp, "error") and resp.error:
            raise ValueError(f"Failed to fetch pending users: {resp.error}")
        return resp.data or []

    def approve_user(self, user_id: str, admin_id: str) -> Dict[str, Any]:
        """Approve a user account."""
        # Update status to active
        update_resp = (
            self.supabase.table("students")
            .update({"account_verified": AccountStatus.ACTIVE.value})
            .eq("user_id", user_id)
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to approve user: {update_resp.error}")

        # Log the action (assuming audit table exists)
        self._log_admin_action(admin_id, user_id, "approve")

        # Send approval email
        user_data = self._get_user_data(user_id)
        if user_data:
            email_service.send_approval_email(user_data["email"], user_data["first_name"])

        record_event("admin_user_approved")
        return {"message": "User approved successfully"}

    def reject_user(self, user_id: str, admin_id: str, reason: str = None) -> Dict[str, Any]:
        """Reject a user account."""
        update_resp = (
            self.supabase.table("students")
            .update({"account_verified": AccountStatus.REJECTED.value})
            .eq("user_id", user_id)
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to reject user: {update_resp.error}")

        self._log_admin_action(admin_id, user_id, "reject", reason)

        # Send rejection email
        user_data = self._get_user_data(user_id)
        if user_data:
            email_service.send_rejection_email(user_data["email"], user_data["first_name"], reason)

        record_event("admin_user_rejected")
        return {"message": "User rejected successfully"}

    def _log_admin_action(self, admin_id: str, target_user_id: str, action: str, details: str = None):
        """Log admin actions for audit."""
        # Assuming an audit table exists; adjust as needed
        try:
            self.supabase.table("audit_logs").insert({
                "admin_id": admin_id,
                "action": action,
                "target_user_id": target_user_id,
                "details": details,
            }).execute()
        except Exception:
            # Log failure but don't fail the operation
            pass

    def _get_user_data(self, user_id: str) -> Optional[Dict[str, Any]]:
        """Get user data for email."""
        try:
            resp = (
                self.supabase.table("students")
                .select("first_name,email")
                .eq("user_id", user_id)
                .single()
                .execute()
            )
            return resp.data
        except Exception:
            return None