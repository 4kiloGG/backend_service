"""Admin services for user management."""

import logging

from datetime import date

from core import clock
from core.supabase.client import get_supabase_client
from core.supabase.paging import read_all
from schemas.registration.account import AccountStatus
from typing import List, Dict, Any, Optional
from core.metrics import record_event
from utils.email import email_service
from utils.ethiopian_calendar import ethiopian_year, student_year_of_study
from services.batch import record_batch_change, validate_batch_year
from services.member_id import ensure_member_id
from services.notifications.service import NotificationService
from services.notifications.channels.push_expo import expo_push_service
from fastapi import HTTPException

from security.authz import invalidate_user_cache

logger = logging.getLogger("admin.approve")

# Approval is for accounts waiting for it. These change through services.admin.accounts and graduation,
# which log the change and make sure an admin always remains.
_DECIDED_ELSEWHERE = (AccountStatus.DISABLED.value, AccountStatus.GRADUATED.value)


class AdminApprove:
    def __init__(self):
        self.supabase = get_supabase_client()
        self.notification_service = NotificationService()

    def get_pending_users(self) -> List[Dict[str, Any]]:
        """Fetch all users with pending account status."""
        rows = read_all(
            lambda: self.supabase.table("students")
            .select("id,user_id,first_name,last_name,email,phone,department,academic_year,batch_year,joined_on,created_at")
            .eq("account_verified", AccountStatus.PENDING.value)
        )
        current_ec = ethiopian_year(clock.now().date())
        return [
            {**row, "year_of_study": student_year_of_study(row, current_ec)}
            for row in rows
        ]

    def approve_user(
        self,
        user_id: str,
        admin_id: str,
        batch_year: Optional[int] = None,
        joined_on: Optional[date] = None,
    ) -> Dict[str, Any]:
        """Approve a user account, confirm batch/joined date, and send notification email."""
        if batch_year is not None:
            validate_batch_year(batch_year)

        existing_resp = (
            self.supabase.table("students")
            .select("id,user_id,first_name,email,batch_year,joined_on,account_verified")
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        existing_rows = existing_resp.data or []
        if not existing_rows:
            raise HTTPException(status_code=404, detail="user_not_found")
        existing = existing_rows[0]
        if existing.get("account_verified") in _DECIDED_ELSEWHERE:
            raise HTTPException(status_code=409, detail="account_already_decided")

        confirmed_batch = batch_year if batch_year is not None else existing.get("batch_year")
        confirmed_joined_on = (
            joined_on.isoformat()
            if joined_on is not None
            else (existing.get("joined_on") or clock.now().date().isoformat())
        )
        updates: Dict[str, Any] = {
            "account_verified": AccountStatus.ACTIVE.value,
            "joined_on": confirmed_joined_on,
        }
        if confirmed_batch is not None:
            updates["batch_year"] = confirmed_batch

        update_resp = (
            self.supabase.table("students")
            .update(updates)
            .eq("user_id", user_id)
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to approve user: {update_resp.error}")
        if not update_resp.data:
            raise HTTPException(status_code=404, detail="user_not_found")
        invalidate_user_cache(user_id)

        member_id: Optional[str] = None
        if confirmed_batch is not None and existing.get("id"):
            previous_batch = existing.get("batch_year")
            record_batch_change(
                self.supabase,
                student_id=str(existing["id"]),
                from_batch_year=previous_batch if previous_batch != confirmed_batch else None,
                to_batch_year=int(confirmed_batch),
                joined_on=confirmed_joined_on,
                reason="initial",
                changed_by=admin_id,
            )
            member_id = ensure_member_id(self.supabase, str(existing["id"]), int(confirmed_batch))

        # Log the action (assuming audit table exists)
        # self._log_admin_action(admin_id, user_id, "approve")

        # Get user data for both email and notification
        user_data = self._get_user_data(user_id)
        
        # Always attempt to send approval email
        if user_data and user_data.get("email") and user_data.get("first_name"):
            try:
                email_service.send_approval_email(user_data["email"], user_data["first_name"])
            except Exception as e:
                logger.warning("approval email failed", exc_info=e)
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
            logger.warning("approval notification failed", exc_info=e)

        # Send push notification (Triple Delivery Strategy)
        try:
            first_name = user_data.get("first_name", "User") if user_data else "User"
            push_result = expo_push_service.send_push_notification(
                user_id=user_id,
                title="🎉 Account Approved!",
                body=f"Welcome to Gibi Gubae, {first_name}! Your account has been approved.",
                data={"type": "account_approved", "action": "dashboard"},
                action_url="/dashboard",
                notification_type="account"
            )
            logger.info("push result: %s", push_result.get("message"))
        except Exception as e:
            logger.warning("approval push failed", exc_info=e)

        record_event("admin_user_approved")
        return {"message": "User approved successfully", "member_id": member_id}

    def reject_user(self, user_id: str, admin_id: str, reason: str = None) -> Dict[str, Any]:
        """Reject a user account and send notification email."""
        update_resp = (
            self.supabase.table("students")
            .update({"account_verified": AccountStatus.REJECTED.value})
            .eq("user_id", user_id)
            .in_("account_verified", [AccountStatus.PENDING.value, AccountStatus.REJECTED.value])
            .execute()
        )
        if hasattr(update_resp, "error") and update_resp.error:
            raise ValueError(f"Failed to reject user: {update_resp.error}")
        if not update_resp.data:
            known = self.supabase.table("students").select("id").eq("user_id", user_id).limit(1).execute().data
            if known:
                raise HTTPException(status_code=409, detail="account_already_decided")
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
                logger.warning("rejection email failed", exc_info=e)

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
            logger.warning("rejection notification failed", exc_info=e)

        # Send push notification (Triple Delivery Strategy)
        try:
            rejection_reason = f" Reason: {reason}" if reason else ""
            push_result = expo_push_service.send_push_notification(
                user_id=user_id,
                title="Account Registration Update",
                body=f"Unfortunately, your account registration was not approved.{rejection_reason}",
                data={"type": "account_rejected", "action": "support"},
                action_url="/support",
                notification_type="account"
            )
            logger.info("push result: %s", push_result.get("message"))
        except Exception as e:
            logger.warning("rejection push failed", exc_info=e)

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