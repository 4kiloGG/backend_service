"""Admin services for user management."""

from core.supabase.client import get_supabase_client
from schemas.registration.account import AccountStatus
from typing import List, Dict, Any, Optional
from core.metrics import record_event
from utils.email import email_service
from services.notifications.service import NotificationService
from services.notifications.channels.push_expo import expo_push_service
from fastapi import HTTPException

from security.authz import invalidate_user_cache


class AdminApprove:
    def __init__(self):
        self.supabase = get_supabase_client()
        self.notification_service = NotificationService()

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
        """Approve a user account and send notification email."""
        # Update status to active
        update_resp = (
            self.supabase.table("students")
            .update({"account_verified": AccountStatus.ACTIVE.value})
            .eq("user_id", user_id)
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to approve user: {update_resp.error}")
        if not update_resp.data:
            raise HTTPException(status_code=404, detail="user_not_found")
        invalidate_user_cache(user_id)

        # Log the action (assuming audit table exists)
        # self._log_admin_action(admin_id, user_id, "approve")

        # Get user data for both email and notification
        user_data = self._get_user_data(user_id)
        
        # Always attempt to send approval email
        if user_data and user_data.get("email") and user_data.get("first_name"):
            try:
                email_service.send_approval_email(user_data["email"], user_data["first_name"])
            except Exception as e:
                print(f"[WARN] Failed to send approval email: {e}")
        # Create in-app notification
        try:
            template_vars = {
                "first_name": user_data.get("first_name", "User") if user_data else "User"
            }
            self.notification_service.create_notification_sync(
                user_id=user_id,
                template_name="account_approved",
                template_vars=template_vars
            )
        except Exception as e:
            print(f"[WARN] Failed to create approval notification: {e}")

        # Send push notification (Triple Delivery Strategy)
        try:
            import asyncio
            first_name = user_data.get("first_name", "User") if user_data else "User"
            push_result = asyncio.run(expo_push_service.send_push_notification(
                user_id=user_id,
                title="🎉 Account Approved!",
                body=f"Welcome to Gibi Gubae, {first_name}! Your account has been approved.",
                data={"type": "account_approved", "action": "dashboard"},
                action_url="/dashboard",
                notification_type="account"
            ))
            print(f"[INFO] Push notification result: {push_result['message']}")
        except Exception as e:
            print(f"[WARN] Failed to send push notification: {e}")
            print(f"[WARN] Failed to create approval notification: {e}")

        record_event("admin_user_approved")
        return {"message": "User approved successfully"}

    def reject_user(self, user_id: str, admin_id: str, reason: str = None) -> Dict[str, Any]:
        """Reject a user account and send notification email."""
        update_resp = (
            self.supabase.table("students")
            .update({"account_verified": AccountStatus.REJECTED.value})
            .eq("user_id", user_id)
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to reject user: {update_resp.error}")
        if not update_resp.data:
            raise HTTPException(status_code=404, detail="user_not_found")
        invalidate_user_cache(user_id)

        # Log the action (method currently commented out)
        # self._log_admin_action(admin_id, user_id, "reject", reason)

        # Get user data for both email and notification
        user_data = self._get_user_data(user_id)
        
        # Always attempt to send rejection email
        if user_data and user_data.get("email") and user_data.get("first_name"):
            try:
                email_service.send_rejection_email(user_data["email"], user_data["first_name"], reason)
            except Exception as e:
                print(f"[WARN] Failed to send rejection email: {e}")

        # Create in-app notification
        try:
            template_vars = {
                "reason": f"Reason: {reason}" if reason else "Please contact support for more information."
            }
            self.notification_service.create_notification_sync(
                user_id=user_id,
                template_name="account_rejected",
                template_vars=template_vars
            )
        except Exception as e:
            print(f"[WARN] Failed to create rejection notification: {e}")

        # Send push notification (Triple Delivery Strategy)
        try:
            import asyncio
            rejection_reason = f" Reason: {reason}" if reason else ""
            push_result = asyncio.run(expo_push_service.send_push_notification(
                user_id=user_id,
                title="Account Registration Update",
                body=f"Unfortunately, your account registration was not approved.{rejection_reason}",
                data={"type": "account_rejected", "action": "support"},
                action_url="/support",
                notification_type="account"
            ))
            print(f"[INFO] Push notification result: {push_result['message']}")
        except Exception as e:
            print(f"[WARN] Failed to send push notification: {e}")

        record_event("admin_user_rejected")
        return {"message": "User rejected successfully"}

    # def _log_admin_action(self, admin_id: str, target_user_id: str, action: str, details: str = None):
    #     """Log admin actions for audit."""
    #     # Assuming an audit table exists; adjust as needed
    #     try:
    #         self.supabase.table("audit_logs").insert({
    #             "admin_id": admin_id,
    #             "action": action,
    #             "target_user_id": target_user_id,
    #             "details": details,
    #         }).execute()
    #     except Exception:
    #         # Log failure but don't fail the operation
    #         pass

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