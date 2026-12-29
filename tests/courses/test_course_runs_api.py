"""Course runs through the HTTP routes, backed by the in-memory Supabase stand-in."""

from __future__ import annotations

from datetime import date

import pytest
from postgrest.exceptions import APIError

import services.course_runs as course_runs_module
from utils.ethiopian_calendar import ethiopian_year

COURSE = "c0000000-0000-0000-0000-000000000001"
ADMIN_USER, MANAGER_USER = "u-admin", "u-manager"
B2016_USER, B2018_USER, NO_BATCH_USER, LEGACY_USER = "u-b2016", "u-b2018", "u-nobatch", "u-legacy"
THIS_YEAR = ethiopian_year(date.today())


@pytest.fixture
def db(fake_db):
    fake = fake_db(
        course_runs_module,
        tables={
            "courses": [{"id": COURSE, "code": "BIB101", "title": "Bible basics", "status": "active"}],
            "students": [
                {"id": "s-admin", "user_id": ADMIN_USER, "academic_year": None},
                {"id": "s-manager", "user_id": MANAGER_USER, "academic_year": None},
                {"id": "s-b2016", "user_id": B2016_USER, "batch_year": 2016, "academic_year": "4"},
                {"id": "s-b2018", "user_id": B2018_USER, "batch_year": 2018, "academic_year": "2"},
                {"id": "s-nobatch", "user_id": NO_BATCH_USER, "batch_year": None, "academic_year": "graduate"},
                # no stored batch yet: worked out from the year of study (4th year -> joined 3 years ago)
                {"id": "s-legacy", "user_id": LEGACY_USER, "batch_year": None, "academic_year": "senior"},
            ],
        },
    )
    fake.unique("course_runs", "course_id", "ec_year", "batch_year")
    fake.unique("course_enrollments", "run_id", "student_id")
    return fake


ROLES = {ADMIN_USER: "admin", MANAGER_USER: "course_manager"}


@pytest.fixture
def as_user(login):
    return lambda user_id: login(ROLES.get(user_id, "student"), user_id)


def _create_run(client, **body):
    return client.post(f"/courses/{COURSE}/runs", json=body)


# creating and listing runs ----------------------------------------------------

def test_staff_create_a_run_for_the_current_ethiopian_year_by_default(db, as_user):
    resp = _create_run(as_user(ADMIN_USER), batch_year=2016)
    assert resp.status_code == 201, resp.text
    run = resp.json()
    assert run["course_id"] == COURSE
    assert run["ec_year"] == ethiopian_year(date.today())
    assert run["batch_year"] == 2016
    assert run["status"] == "open"


def test_course_manager_can_create_runs(db, as_user):
    assert _create_run(as_user(MANAGER_USER), ec_year=2019).status_code == 201


def test_students_cannot_create_runs(db, as_user):
    assert _create_run(as_user(B2016_USER), ec_year=2019).status_code == 403


def test_one_run_per_course_year_and_batch(db, as_user):
    client = as_user(ADMIN_USER)
    assert _create_run(client, ec_year=2019, batch_year=2016).status_code == 201
    dup = _create_run(client, ec_year=2019, batch_year=2016)
    assert dup.status_code == 409
    assert dup.json()["error"]["message"] == "run_exists"
    assert _create_run(client, ec_year=2019, batch_year=2017).status_code == 201
    assert _create_run(client, ec_year=2019).status_code == 201  # open-to-everyone run


def test_batch_cannot_join_after_the_run_year(db, as_user):
    resp = _create_run(as_user(ADMIN_USER), ec_year=2019, batch_year=2020)
    assert resp.status_code == 400
    assert resp.json()["error"]["message"] == "batch_after_run_year"


def test_batch_year_must_be_a_plausible_year(db, as_user):
    assert _create_run(as_user(ADMIN_USER), ec_year=2019, batch_year=4).status_code == 422


def test_unknown_course_is_404(db, as_user):
    resp = as_user(ADMIN_USER).post("/courses/c0000000-0000-0000-0000-00000000ffff/runs", json={"ec_year": 2019})
    assert resp.status_code == 404


def test_staff_list_a_course_runs_newest_year_first(db, as_user):
    client = as_user(ADMIN_USER)
    _create_run(client, ec_year=2019)
    _create_run(client, ec_year=2020)
    years = [r["ec_year"] for r in client.get(f"/courses/{COURSE}/runs").json()["items"]]
    assert years == [2020, 2019]


# lifecycle -------------------------------------------------------------------

def test_registration_can_be_closed_and_reopened_but_completed_is_final(db, as_user):
    client = as_user(MANAGER_USER)
    run_id = _create_run(client, ec_year=2019).json()["id"]
    assert client.patch(f"/course-runs/{run_id}", json={"status": "closed"}).json()["status"] == "closed"
    assert client.patch(f"/course-runs/{run_id}", json={"status": "open"}).json()["status"] == "open"
    assert client.patch(f"/course-runs/{run_id}", json={"status": "completed"}).json()["status"] == "completed"
    again = client.patch(f"/course-runs/{run_id}", json={"status": "open"})
    assert again.status_code == 409
    assert again.json()["error"]["message"] == "run_completed"


def test_students_cannot_change_run_status(db, as_user):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019).json()["id"]
    assert as_user(B2016_USER).patch(f"/course-runs/{run_id}", json={"status": "closed"}).status_code == 403


# registration QR -------------------------------------------------------------

def test_registration_qr_names_the_run(db, as_user):
    client = as_user(ADMIN_USER)
    run_id = _create_run(client, ec_year=2019).json()["id"]
    qr = client.get(f"/course-runs/{run_id}/registration-qr").json()
    assert qr["payload"] == f"run:{run_id}"
    assert qr["run_id"] == run_id
    assert qr["qr_code"]  # base64 PNG


def test_completed_run_has_no_registration_qr(db, as_user):
    client = as_user(ADMIN_USER)
    run_id = _create_run(client, ec_year=2019).json()["id"]
    client.patch(f"/course-runs/{run_id}", json={"status": "completed"})
    assert client.get(f"/course-runs/{run_id}/registration-qr").status_code == 409


# registering -----------------------------------------------------------------

def test_student_registers_by_scanning_the_run_qr(db, as_user):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019, batch_year=2016).json()["id"]
    resp = as_user(B2016_USER).post("/course-runs/registrations", json={"qr_code": f"run:{run_id}"})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["run_id"] == run_id
    assert body["course_id"] == COURSE
    assert body["student_id"] == "s-b2016"
    assert body["already_registered"] is False
    stored = db.tables["course_enrollments"]
    assert [(e["run_id"], e["student_id"], e["course_id"]) for e in stored] == [(run_id, "s-b2016", COURSE)]


def test_student_registers_by_run_id(db, as_user):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019).json()["id"]
    assert as_user(B2018_USER).post("/course-runs/registrations", json={"run_id": run_id}).status_code == 201


def test_registering_twice_returns_the_existing_registration(db, as_user):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019).json()["id"]
    student = as_user(B2016_USER)
    student.post("/course-runs/registrations", json={"run_id": run_id})
    again = student.post("/course-runs/registrations", json={"run_id": run_id})
    assert again.status_code == 200
    assert again.json()["already_registered"] is True
    assert len(db.tables["course_enrollments"]) == 1


def test_last_years_qr_stops_working_once_that_run_is_completed(db, as_user):
    admin = as_user(ADMIN_USER)
    old_run = _create_run(admin, ec_year=2018).json()["id"]
    admin.patch(f"/course-runs/{old_run}", json={"status": "completed"})
    resp = as_user(B2016_USER).post("/course-runs/registrations", json={"qr_code": f"run:{old_run}"})
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "registration_closed"


def test_closed_run_refuses_registration(db, as_user):
    admin = as_user(ADMIN_USER)
    run_id = _create_run(admin, ec_year=2019).json()["id"]
    admin.patch(f"/course-runs/{run_id}", json={"status": "closed"})
    resp = as_user(B2016_USER).post("/course-runs/registrations", json={"run_id": run_id})
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "registration_closed"


@pytest.mark.parametrize("user_id", [B2018_USER, NO_BATCH_USER])
def test_another_or_unknown_batch_cannot_register(db, as_user, user_id):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019, batch_year=2016).json()["id"]
    resp = as_user(user_id).post("/course-runs/registrations", json={"run_id": run_id})
    assert resp.status_code == 403
    assert resp.json()["error"]["message"] == "wrong_batch"


def test_student_without_a_stored_batch_is_matched_by_year_of_study(db, as_user):
    # "senior" = 4th year now, so the student joined three years ago
    run_id = _create_run(as_user(ADMIN_USER), batch_year=THIS_YEAR - 3).json()["id"]
    assert as_user(LEGACY_USER).post("/course-runs/registrations", json={"run_id": run_id}).status_code == 201


def test_a_run_with_no_batch_is_open_to_everyone(db, as_user):
    run_id = _create_run(as_user(ADMIN_USER), ec_year=2019).json()["id"]
    assert as_user(NO_BATCH_USER).post("/course-runs/registrations", json={"run_id": run_id}).status_code == 201


@pytest.mark.parametrize(
    "body",
    [{}, {"qr_code": "course:abc"}, {"qr_code": "offering:abc"}, {"qr_code": "run:"}],
)
def test_bad_registration_requests_are_400_or_422(db, as_user, body):
    resp = as_user(B2016_USER).post("/course-runs/registrations", json=body)
    assert resp.status_code in (400, 422)


def test_unknown_run_is_404(db, as_user):
    resp = as_user(B2016_USER).post(
        "/course-runs/registrations", json={"run_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert resp.status_code == 404


# browsing --------------------------------------------------------------------

def test_students_see_open_runs_with_whether_they_can_register(db, as_user):
    admin = as_user(ADMIN_USER)
    for_seniors = _create_run(admin, ec_year=2019, batch_year=2016).json()["id"]
    for_second = _create_run(admin, ec_year=2019, batch_year=2018).json()["id"]
    closed = _create_run(admin, ec_year=2018).json()["id"]
    admin.patch(f"/course-runs/{closed}", json={"status": "closed"})

    student = as_user(B2016_USER)
    student.post("/course-runs/registrations", json={"run_id": for_seniors})
    items = {r["id"]: r for r in student.get("/course-runs/open").json()["items"]}

    assert set(items) == {for_seniors, for_second}
    assert items[for_seniors]["course_title"] == "Bible basics"
    assert items[for_seniors]["can_register"] is True
    assert items[for_seniors]["registered"] is True
    assert items[for_second]["can_register"] is False
    assert items[for_second]["registered"] is False

def test_current_run_returns_run_created_by_a_concurrent_request(db, monkeypatch):
    query_type = type(db.table("course_runs"))
    original_execute = query_type.execute

    def execute_with_race(query):
        if query._table == "course_runs" and query._op == "insert":
            # Simulate another request inserting the same Course Run first.
            original_execute(query)

            # Our request then receives PostgreSQL's unique violation.
            raise APIError({
                "message": "duplicate key value",
                "code": "23505",
                "hint": None,
                "details": None,
            })

        return original_execute(query)

    monkeypatch.setattr(query_type, "execute", execute_with_race)

    run = course_runs_module.current_run_for_course(db, COURSE)

    assert run["course_id"] == COURSE
    assert run["batch_year"] is None
    assert run["status"] == "open"
    assert len(db.tables["course_runs"]) == 1
