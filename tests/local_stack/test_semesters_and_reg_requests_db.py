"""Real Postgres constraints for semesters, course_runs semester fields, telegram_username, and course_registration_requests."""

from __future__ import annotations

from uuid import uuid4

import pytest
from postgrest.exceptions import APIError


def test_semesters_and_registration_requests_db_constraints(local_db):
    created_sem_ids = []
    created_course_id = None
    created_student_id = None
    try:
        # 1. Invalid semester date range rejected
        with pytest.raises(APIError) as exc:
            local_db.table("semesters").insert({
                "ec_year": 2035,
                "semester_number": 1,
                "starts_on": "2043-01-31",
                "ends_on": "2042-09-15",
            }).execute()
        assert exc.value.code == "23514"

        s1 = local_db.table("semesters").insert({
            "ec_year": 2035,
            "semester_number": 1,
            "name": "Sem 1",
            "starts_on": "2042-09-15",
            "ends_on": "2043-01-31",
        }).execute().data[0]
        created_sem_ids.append(s1["id"])

        # Duplicate (ec_year, semester_number) rejected
        with pytest.raises(APIError) as exc:
            local_db.table("semesters").insert({
                "ec_year": 2035,
                "semester_number": 1,
                "starts_on": "2042-09-15",
                "ends_on": "2043-01-31",
            }).execute()
        assert exc.value.code == "23505"

        # 2. Invalid telegram_username rejected
        with pytest.raises(APIError) as exc:
            local_db.table("students").insert({
                "user_id": str(uuid4()),
                "role": "student",
                "department": "Test",
                "batch_year": 2016,
                "telegram_username": "x!",
            }).execute()
        assert exc.value.code == "23514"

        student = local_db.table("students").insert({
            "user_id": str(uuid4()),
            "role": "student",
            "department": "Test",
            "batch_year": 2016,
            "account_verified": "active",
            "telegram_username": "valid_user_99",
        }).execute().data[0]
        created_student_id = student["id"]

        course = local_db.table("courses").insert({
            "code": f"T-{uuid4().hex[:6].upper()}",
            "title": "Sem Test Course",
        }).execute().data[0]
        created_course_id = course["id"]

        run = local_db.table("course_runs").insert({
            "course_id": created_course_id,
            "ec_year": 2035,
            "batch_year": 2016,
            "semester_id": s1["id"],
            "starts_on": "2042-09-15",
            "ends_on": "2043-01-31",
        }).execute().data[0]

        # 3. Partial unique index on pending registration requests
        req1 = local_db.table("course_registration_requests").insert({
            "run_id": run["id"],
            "course_id": created_course_id,
            "student_id": created_student_id,
            "status": "pending",
        }).execute().data[0]

        with pytest.raises(APIError) as exc:
            local_db.table("course_registration_requests").insert({
                "run_id": run["id"],
                "course_id": created_course_id,
                "student_id": created_student_id,
                "status": "pending",
            }).execute()
        assert exc.value.code == "23505"

        # After declining, a new pending invite is allowed
        local_db.table("course_registration_requests").update({"status": "declined"}).eq("id", req1["id"]).execute()
        local_db.table("course_registration_requests").insert({
            "run_id": run["id"],
            "course_id": created_course_id,
            "student_id": created_student_id,
            "status": "pending",
        }).execute()
    finally:
        if created_course_id:
            local_db.table("courses").delete().eq("id", created_course_id).execute()
        if created_student_id:
            local_db.table("students").delete().eq("id", created_student_id).execute()
        for sid in created_sem_ids:
            local_db.table("semesters").delete().eq("id", sid).execute()
