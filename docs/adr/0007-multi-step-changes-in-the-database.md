# A change that touches several tables runs as one database function

Supabase's client sends each write as its own request, so a failure halfway left, for example, a student with no family. Changes that must happen together are Postgres functions called with `rpc`: `approve_family_change_request`, `commit_family_allocation` and `decide_family_leave_request`. We chose this over a direct database connection with transactions in Python, which would add a second way to reach the database and a connection pool to run.

## Consequences

- Some rules live in SQL, in `supabase/migrations/`. The service that calls a function names it, so it can be found.
- Every new function must set its `search_path` and take away the right to run it from the public roles, because Postgres lets everyone run a new function.
- Each function needs a copy in `tests/fakes/db_functions.py` for the fast tests and a test of the real one in `tests/local_stack/`.
