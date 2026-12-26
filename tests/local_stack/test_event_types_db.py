"""Real Postgres checks for event_types defaults, constraints, and events.event_type_id FK (Q35)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_event_types_defaults_constraints_and_fk(local_db):
    seeded = local_db.table("event_types").select("slug,name,active").execute().data or []
    slugs = {row["slug"] for row in seeded}
    assert {"fellowship", "bible-study", "conference", "workshop", "retreat", "service"}.issubset(slugs)

    created_type_id = None
    created_event_id = None
    try:
        # Invalid slug rejected
        with pytest.raises(APIError) as exc:
            local_db.table("event_types").insert({"slug": "Bad Slug!", "name": "Bad Slug Test"}).execute()
        assert exc.value.code == "23514"

        # Duplicate slug rejected
        with pytest.raises(APIError) as exc:
            local_db.table("event_types").insert({"slug": "fellowship", "name": "Fellowship Dup"}).execute()
        assert exc.value.code == "23505"

        custom = local_db.table("event_types").insert({
            "slug": f"custom-{uuid4().hex[:6]}",
            "name": f"Custom {uuid4().hex[:6]}",
            "sort_order": 99,
        }).execute().data[0]
        created_type_id = custom["id"]

        start = datetime.now(timezone.utc) + timedelta(days=1)
        end = start + timedelta(hours=2)
        ev = local_db.table("events").insert({
            "title": "Event Type FK Test",
            "starts_at": start.isoformat(),
            "ends_at": end.isoformat(),
            "event_type_id": created_type_id,
        }).execute().data[0]
        created_event_id = ev["id"]
        assert ev["event_type_id"] == created_type_id

        # Deleting event type sets events.event_type_id to NULL
        local_db.table("event_types").delete().eq("id", created_type_id).execute()
        created_type_id = None
        after = local_db.table("events").select("event_type_id").eq("id", created_event_id).single().execute().data
        assert after["event_type_id"] is None
    finally:
        if created_event_id:
            local_db.table("events").delete().eq("id", created_event_id).execute()
        if created_type_id:
            local_db.table("event_types").delete().eq("id", created_type_id).execute()
