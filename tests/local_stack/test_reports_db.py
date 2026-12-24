"""Real Postgres checks for Q36 report_templates constraints and report_archives immutability trigger."""

from __future__ import annotations

import base64
import hashlib
from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_report_constraints_and_archive_immutability(local_db):
    template_id = None
    archive_id = None
    try:
        # Invalid data_source rejected by CHECK constraint
        with pytest.raises(APIError) as exc:
            local_db.table("report_templates").insert({
                "name": "Bad Source",
                "data_source": "unknown_source",
            }).execute()
        assert exc.value.code == "23514"

        # Invalid format rejected by CHECK constraint
        with pytest.raises(APIError) as exc:
            local_db.table("report_templates").insert({
                "name": "Bad Format",
                "data_source": "students",
                "default_format": "docx",
            }).execute()
        assert exc.value.code == "23514"

        tpl = local_db.table("report_templates").insert({
            "name": f"Template {uuid4().hex[:6]}",
            "data_source": "students",
            "default_format": "csv",
            "include_stamp_footer": True,
        }).execute().data[0]
        template_id = tpl["id"]

        raw = "name\nአበበ\n".encode("utf-8-sig")
        arch = local_db.table("report_archives").insert({
            "template_id": template_id,
            "title": "Immutable Test Report",
            "data_source": "students",
            "format": "csv",
            "row_count": 1,
            "filename": "immutable_test.csv",
            "content_type": "text/csv; charset=utf-8",
            "content_base64": base64.b64encode(raw).decode("ascii"),
            "byte_size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "trigger_source": "manual",
        }).execute().data[0]
        archive_id = arch["id"]

        # Any direct mutation on report_archives must fail with 23514
        with pytest.raises(APIError) as exc:
            local_db.table("report_archives").update({"title": "Tampered"}).eq("id", archive_id).execute()
        assert exc.value.code == "23514"

        # Deleting the template is allowed and clears template_id to NULL while keeping the archive intact
        local_db.table("report_templates").delete().eq("id", template_id).execute()
        template_id = None

        after = local_db.table("report_archives").select("id,title,template_id").eq("id", archive_id).single().execute().data
        assert after["title"] == "Immutable Test Report"
        assert after["template_id"] is None
    finally:
        if archive_id:
            local_db.table("report_archives").delete().eq("id", archive_id).execute()
        if template_id:
            local_db.table("report_templates").delete().eq("id", template_id).execute()
