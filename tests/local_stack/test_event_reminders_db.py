"""Real Postgres checks for Q-d events.reminder_offsets_minutes and event_reminder_logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from postgrest.exceptions import APIError


def test_event_reminders_constraints_uniqueness_and_cascade(local_db):
    event_id = None
    try:
        start = datetime.now(timezone.utc) + timedelta(days=2)
        end = start + timedelta(hours=2)

        # Default reminder_offsets_minutes = [1440]
        ev = local_db.table("events").insert({
            "title": "Reminder DB Test",
            "starts_at": start.isoformat(),
            "ends_at": end.isoformat(),
        }).execute().data[0]
        event_id = ev["id"]
        assert ev["reminder_offsets_minutes"] == [1440]

        # Empty array and multiple offsets accepted
        upd = local_db.table("events").update({"reminder_offsets_minutes": []}).eq("id", event_id).execute().data[0]
        assert upd["reminder_offsets_minutes"] == []
        upd2 = local_db.table("events").update({"reminder_offsets_minutes": [1440, 60]}).eq("id", event_id).execute().data[0]
        assert upd2["reminder_offsets_minutes"] == [1440, 60]

        # More than 5 offsets rejected
        with pytest.raises(APIError) as exc:
            local_db.table("events").update({"reminder_offsets_minutes": [10, 20, 30, 40, 50, 60]}).eq("id", event_id).execute()
        assert exc.value.code == "23514"

        sched = (start - timedelta(minutes=1440)).isoformat()
        local_db.table("event_reminder_logs").insert({
            "event_id": event_id,
            "offset_minutes": 1440,
            "scheduled_for": sched,
            "recipient_count": 5,
        }).execute()

        # Duplicate (event_id, offset_minutes, scheduled_for) rejected
        with pytest.raises(APIError) as exc:
            local_db.table("event_reminder_logs").insert({
                "event_id": event_id,
                "offset_minutes": 1440,
                "scheduled_for": sched,
                "recipient_count": 5,
            }).execute()
        assert exc.value.code == "23505"

        # Deleting event cascades to logs
        local_db.table("events").delete().eq("id", event_id).execute()
        remaining = local_db.table("event_reminder_logs").select("id").eq("event_id", event_id).execute().data or []
        assert remaining == []
        event_id = None
    finally:
        if event_id:
            local_db.table("events").delete().eq("id", event_id).execute()
