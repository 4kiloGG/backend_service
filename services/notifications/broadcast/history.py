"""Data access helpers for broadcast history and analytics."""

from __future__ import annotations

from typing import Any, Dict, List

from schemas.notification import BroadcastHistory, BroadcastStats


def get_broadcast_history(supabase_client, admin_user_id: str, limit: int = 50) -> List[BroadcastHistory]:
    """Return recent broadcast history entries for the given admin."""

    try:
        response = (
            supabase_client.table("broadcast_history")
            .select("*")
            .eq("created_by", admin_user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
    except Exception as exc:  # pragma: no cover - failure defaults to empty list
        print(f"[ERROR] Failed to fetch broadcast history: {exc}")
        return []

    items: List[BroadcastHistory] = []
    for record in response.data or []:
        items.append(
            BroadcastHistory(
                id=record["id"],
                title=record["title"],
                message=record["message"],
                target_type=record["target_type"],
                target_count=record["target_count"],
                sent_count=record.get("sent_count", 0),
                failed_count=record.get("failed_count", 0),
                priority=record.get("priority", "medium"),
                channels=record.get("channels", {}),
                created_by=record.get("created_by", admin_user_id),
                created_at=record["created_at"],
                completed_at=record.get("completed_at"),
                status=record.get("status", "completed"),
            )
        )

    return items


def get_broadcast_stats(supabase_client, admin_user_id: str) -> BroadcastStats:
    """Compute aggregate broadcast statistics for dashboard views."""

    try:
        response = (
            supabase_client.table("broadcast_history")
            .select("*")
            .eq("created_by", admin_user_id)
            .execute()
        )
        broadcasts: List[Dict[str, Any]] = response.data or []
    except Exception as exc:  # pragma: no cover - fall back to empty stats
        print(f"[ERROR] Failed to compute broadcast stats: {exc}")
        broadcasts = []

    total_broadcasts = len(broadcasts)
    total_recipients = sum(b.get("sent_count", 0) for b in broadcasts)
    total_attempts = sum(b.get("target_count", 0) for b in broadcasts)
    success_rate = (total_recipients / total_attempts * 100) if total_attempts else 0.0

    recent_broadcasts = get_broadcast_history(supabase_client, admin_user_id, limit=10)

    channel_usage = {"email": 0, "push": 0, "in_app": 0}
    priority_distribution = {"low": 0, "medium": 0, "high": 0, "urgent": 0}

    for broadcast in broadcasts:
        channels = broadcast.get("channels", {})
        if channels.get("email"):
            channel_usage["email"] += 1
        if channels.get("push"):
            channel_usage["push"] += 1
        if channels.get("in_app"):
            channel_usage["in_app"] += 1

        priority = broadcast.get("priority", "medium")
        if priority in priority_distribution:
            priority_distribution[priority] += 1

    return BroadcastStats(
        total_broadcasts=total_broadcasts,
        total_recipients=total_recipients,
        success_rate=round(success_rate, 2),
        recent_broadcasts=recent_broadcasts,
        channel_usage=channel_usage,
        priority_distribution=priority_distribution,
    )


__all__ = ["get_broadcast_history", "get_broadcast_stats"]
