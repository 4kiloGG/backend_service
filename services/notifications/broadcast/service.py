"""Admin broadcast workflows integrated with the notifications package."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from core.metrics import record_event
from core.supabase.client import get_supabase_client
from schemas.notification import (
    BroadcastChannels,
    BroadcastHistory,
    BroadcastNotificationRequest,
    BroadcastResponse,
    BroadcastStats,
    BroadcastTargetType,
)

from ..orchestrator import NotificationRequest, notification_orchestrator
from . import history as history_repository


class BroadcastService:
    """Service layer responsible for admin-triggered notification broadcasts."""

    def __init__(self) -> None:
        self.supabase = get_supabase_client()

    def get_target_user_ids(
        self,
        target_type: BroadcastTargetType,
        specific_user_ids: Optional[List[str]] = None,
    ) -> List[str]:
        """Derive the list of recipient user IDs for a broadcast."""

        try:
            if target_type == BroadcastTargetType.SPECIFIC_USERS:
                requested = specific_user_ids or []
                if not requested:
                    return []
                response = (
                    self.supabase.table("students")
                    .select("user_id,account_verified")
                    .in_("user_id", requested)
                    .execute()
                )
                excluded = {
                    str(row["user_id"])
                    for row in (response.data or [])
                    if row.get("account_verified") == "graduated"
                }
                return [uid for uid in requested if str(uid) not in excluded]

            if target_type == BroadcastTargetType.ALL_USERS:
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("account_verified", "active")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data or []]

            if target_type == BroadcastTargetType.STUDENTS:
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("role", "student")
                    .eq("account_verified", "active")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data or []]

            if target_type == BroadcastTargetType.TEACHERS:
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .in_("role", ["teacher", "staff", "instructor"])
                    .eq("account_verified", "active")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data or []]

            if target_type == BroadcastTargetType.ADMINS:
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("role", "admin")
                    .eq("account_verified", "active")
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data or []]

            if target_type == BroadcastTargetType.ACTIVE_USERS:
                thirty_days_ago = (datetime.utcnow() - timedelta(days=30)).isoformat()
                response = (
                    self.supabase.table("students")
                    .select("user_id")
                    .eq("account_verified", "active")
                    .gte("updated_at", thirty_days_ago)
                    .not_.is_("user_id", "null")
                    .execute()
                )
                return [user["user_id"] for user in response.data or []]

        except Exception as exc:  # pragma: no cover - defensive fallback
            print(f"[ERROR] Failed to resolve broadcast targets: {exc}")

        return []

    def send_broadcast_notification(
        self,
        request: BroadcastNotificationRequest,
        admin_user_id: str,
    ) -> BroadcastResponse:
        """Deliver a broadcast notification and persist the audit record."""

        broadcast_id = str(uuid.uuid4())

        try:
            target_user_ids = self._dedupe_user_ids(
                self.get_target_user_ids(
                    request.target_type,
                    request.target_user_ids,
                )
            )

            if not target_user_ids:
                return self._failed_response(
                    broadcast_id,
                    message="No target users found",
                )

            channels = self._normalize_channels(request.channels)
            channel_list = self._channels_to_list(channels)

            self._create_broadcast_record(
                broadcast_id,
                request,
                admin_user_id,
                len(target_user_ids),
                channels,
            )

            summary = notification_orchestrator.deliver(
                NotificationRequest(
                    recipients=target_user_ids,
                    template_key="admin_broadcast",
                    template_vars={
                        "title": request.title,
                        "message": request.message,
                        "action_url": request.action_url or "",
                        "priority_label": request.priority.value,
                        "broadcast_id": broadcast_id,
                    },
                    channels=channel_list,
                    priority=request.priority.value,
                    delivery_mode="queued" if len(target_user_ids) > 100 else None,
                    batch_size=100,
                    trace_id=broadcast_id,
                )
            )

            sent_count, failed_count = self._tally_delivery(summary.per_recipient, target_user_ids)

            self._update_broadcast_record(
                broadcast_id,
                sent_count,
                failed_count,
                summary.overall_status,
            )

            record_event(
                "admin_broadcast_sent",
                {
                    "target_count": len(target_user_ids),
                    "sent_count": sent_count,
                    "failed_count": failed_count,
                    "status": summary.overall_status,
                },
            )

            response_message = self._format_response_message(summary.overall_status, sent_count, failed_count)

            return BroadcastResponse(
                broadcast_id=broadcast_id,
                target_count=len(target_user_ids),
                message=response_message,
                status=summary.overall_status,
                scheduled_for=request.schedule_for,
                created_at=datetime.utcnow().isoformat(),
            )

        except Exception as exc:
            print(f"[ERROR] Failed to send broadcast: {exc}")
            return self._failed_response(broadcast_id, f"Broadcast failed: {exc}")

    def get_broadcast_history(
        self,
        admin_user_id: str,
        limit: int = 50,
    ) -> List[BroadcastHistory]:
        """Fetch historical broadcast records for an administrator."""

        return history_repository.get_broadcast_history(
            self.supabase,
            admin_user_id,
            limit,
        )

    def get_broadcast_stats(self, admin_user_id: str) -> BroadcastStats:
        """Aggregate broadcast metrics for dashboards."""

        return history_repository.get_broadcast_stats(self.supabase, admin_user_id)

    # ------------------------------------------------------------------
    # internal helpers

    def _dedupe_user_ids(self, user_ids: List[str]) -> List[str]:
        seen: Dict[str, None] = {}
        ordered: List[str] = []
        for uid in user_ids:
            if not uid or uid in seen:
                continue
            seen[uid] = None
            ordered.append(uid)
        return ordered

    def _channels_to_list(self, channels: BroadcastChannels) -> List[str]:
        channel_list: List[str] = []
        if channels.in_app:
            channel_list.append("in_app")
        if channels.push:
            channel_list.append("push")
        if channels.email:
            channel_list.append("email")
        return channel_list

    def _tally_delivery(
        self,
        per_recipient: Dict[str, Any],
        target_user_ids: List[str],
    ) -> Tuple[int, int]:
        sent = 0
        failed = 0

        for uid in target_user_ids:
            result = per_recipient.get(uid, {})

            if isinstance(result, dict) and result.get("queued"):
                sent += 1
                continue

            channel_outcomes = []
            for channel_result in result.values():
                if isinstance(channel_result, dict):
                    if channel_result.get("queued"):
                        channel_outcomes.append(True)
                    else:
                        channel_outcomes.append(bool(channel_result.get("success")))
                else:
                    channel_outcomes.append(bool(channel_result))

            if channel_outcomes and any(channel_outcomes):
                sent += 1
            else:
                failed += 1

        # Account for recipients missing from summary as failures.
        missing = len(target_user_ids) - (sent + failed)
        if missing > 0:
            failed += missing

        return sent, failed

    def _format_response_message(self, status: str, sent: int, failed: int) -> str:
        if status == "queued":
            return f"Broadcast queued for {sent} users ({failed} pending or skipped)"
        return f"Broadcast delivered to {sent} users, {failed} failed"

    def _normalize_channels(self, channels: Any) -> BroadcastChannels:
        if isinstance(channels, BroadcastChannels):
            return channels

        payload = channels or {}
        if hasattr(BroadcastChannels, "model_validate"):
            return BroadcastChannels.model_validate(payload)
        return BroadcastChannels.parse_obj(payload)  # pragma: no cover - Pydantic v1

    def _create_broadcast_record(
        self,
        broadcast_id: str,
        request: BroadcastNotificationRequest,
        admin_user_id: str,
        target_count: int,
        channels: BroadcastChannels,
    ) -> Dict[str, Any]:
        payload = {
            "id": broadcast_id,
            "title": request.title,
            "message": request.message,
            "target_type": request.target_type.value,
            "target_count": target_count,
            "priority": request.priority.value,
            "channels": {
                "email": channels.email,
                "push": channels.push,
                "in_app": channels.in_app,
            },
            "action_url": request.action_url,
            "created_by": admin_user_id,
            "status": "sending",
            "sent_count": 0,
            "failed_count": 0,
            "created_at": datetime.utcnow().isoformat(),
        }

        try:
            response = self.supabase.table("broadcast_history").insert(payload).execute()
            return response.data[0] if response.data else payload
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Failed to persist broadcast record: {exc}")
            return payload

    def _update_broadcast_record(
        self,
        broadcast_id: str,
        sent_count: int,
        failed_count: int,
        status: str,
    ) -> None:
        try:
            self.supabase.table("broadcast_history").update(
                {
                    "sent_count": sent_count,
                    "failed_count": failed_count,
                    "status": status,
                    "completed_at": datetime.utcnow().isoformat(),
                }
            ).eq("id", broadcast_id).execute()
        except Exception as exc:  # pragma: no cover
            print(f"[WARN] Failed to update broadcast record: {exc}")

    def _failed_response(self, broadcast_id: str, message: str) -> BroadcastResponse:
        return BroadcastResponse(
            broadcast_id=broadcast_id,
            target_count=0,
            message=message,
            status="failed",
            created_at=datetime.utcnow().isoformat(),
        )



broadcast_service = BroadcastService()
__all__ = ["BroadcastService", "broadcast_service"]