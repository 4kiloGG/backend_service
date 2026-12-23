from pydantic import BaseModel


class AdminStatsResponse(BaseModel):
    pending_approvals: int
    draft_blog_posts: int
    events_next_7_days: int
    active_students: int
    family_leave_requests_waiting: int
