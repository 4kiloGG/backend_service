"""Admin dashboard figures: each one an exact count from the database."""

from datetime import timedelta

from core import clock
from core.supabase.client import get_supabase_client
from schemas.admin_stats import AdminStatsResponse


def _count(query) -> int:
    resp = query.limit(1).execute()
    return resp.count or 0


def get_admin_stats() -> AdminStatsResponse:
    sb = get_supabase_client()
    now = clock.now()
    week_ahead = now + timedelta(days=7)
    return AdminStatsResponse(
        pending_approvals=_count(
            sb.table("students").select("id", count="exact").eq("account_verified", "pending")
        ),
        draft_blog_posts=_count(
            sb.table("blog_posts").select("id", count="exact")
            .eq("status", "draft").is_("deleted_at", None)
        ),
        events_next_7_days=_count(
            sb.table("events").select("id", count="exact")
            .gte("starts_at", now.isoformat()).lt("starts_at", week_ahead.isoformat())
        ),
        active_students=_count(
            sb.table("students").select("id", count="exact")
            .eq("role", "student").eq("account_verified", "active")
        ),
        family_leave_requests_waiting=_count(
            sb.table("family_leave_requests").select("id", count="exact")
            .is_("resolved_at", None).is_("cancelled_at", None)
        ),
    )
