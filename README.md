# Backend (FastAPI)

Core API for Gibi Gubae platform.

## Environment Variables (.env)
```
SUPABASE_URL=...
SUPABASE_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...
CELERY_BROKER_URL=rediss://...
# optional
CELERY_RESULT_BACKEND=rediss://...
# optional
ENV=development
# email delivery
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_TIMEOUT=30
SENDER_EMAIL=notifications@example.com
SENDER_PASSWORD=your-app-password
# If port 587 (STARTTLS) is blocked in your network, switch to implicit TLS:
# SMTP_PORT=465
# SMTP_USE_SSL=true
# optional: base URL used to build notification action links. Leave unset if
# notifications do not need links, or set it to the public app URL, e.g.
# APP_BASE_URL=https://backend-service-dev.onrender.com
APP_BASE_URL=https://app.example.com
```

## Run Locally with Docker (recommended)

Supabase (database, auth, storage) runs through the Supabase CLI, and the API, the notification worker and Redis run through Docker Compose.

```
npx supabase start                 # local Supabase in Docker; prints the local URL and keys
cp .env.example .env               # if you don't have one yet; never commit .env
# put the local SUPABASE_KEY (anon) and SUPABASE_SERVICE_ROLE_KEY from `npx supabase status` into .env
python scripts/seed_demo_users.py  # demo admin, course_manager, qr-moderator and student (local stack only)
docker compose up --build          # API on http://127.0.0.1:8000, plus worker and Redis
```

- API docs: http://127.0.0.1:8000/docs
- Supabase Studio (browse the database): http://127.0.0.1:54323
- Signup and notification emails: http://127.0.0.1:54324 (Mailpit)
- Stop: `docker compose down` and `npx supabase stop`

## Run Locally without Docker
```
pip install -r requirements.txt
uvicorn main:app --reload
# in a separate shell
celery -A services.notifications.celery_app worker -Q notifications --loglevel=info

# one-shot helper to run both (useful for Render free tier)
python scripts/run_backend_with_worker.py
```
Visit http://127.0.0.1:8000/health

### Dev deployment for testing
- Base URL: [https://backend-service-dev.onrender.com](https://backend-service-dev.onrender.com)
- Swagger UI: [https://backend-service-dev.onrender.com/docs](https://backend-service-dev.onrender.com/docs)
- Health check: [https://backend-service-dev.onrender.com/health](https://backend-service-dev.onrender.com/health) (`GET /health` returns `{ "status": "ok" }`)
- Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`







## Deployment (Render)
Render supports deploying directly from your GitHub repo (no credit card for basic free tier). Two approaches: native build (recommended) or Docker.

### A. Native (Buildpack) Deployment
1. Push this repo to GitHub (ensure `backend/` folder is in the root or note the path).
2. In the Render Dashboard: New + > Web Service.
3. Connect your repository.
4. Set Root Directory to `backend` (since FastAPI code lives here).
5. Environment: Python.
6. Build Command:
	```
	pip install -r requirements.txt
	```
7. Start Command (recommended):
	```
	uvicorn main:app --host 0.0.0.0 --port $PORT
	```

Use `python scripts/run_backend_with_worker.py` only if you intentionally run the API and the Celery worker in one process group. That script supervises both, but a worker crash or stop also stops the API. On a standard Render web service, run only `uvicorn main:app --host 0.0.0.0 --port $PORT`.

The service is live at `https://backend-service-dev.onrender.com`. Open `/health` for liveness and `/docs` for the interactive API docs.
	```
	python scripts/run_backend_with_worker.py
	```
8. Add Environment Variables (see list above) in the Render UI.
9. Create Web Service and wait for build.
10. Test: visit `/health` on the generated URL.

If you want the app to also run when invoked directly (`python main.py`), you may add this block at bottom of `main.py` (optional):
```python
if __name__ == "__main__":
	 import os, uvicorn
	 uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
```

### B. Docker Deployment (Optional)
If you prefer controlling the image (uses existing `Dockerfile`). During service creation choose "Use Docker" and keep the root directory `backend`.

Update `Dockerfile` CMD to respect Render's `$PORT` (only if not already):
```dockerfile
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080}"]
```

### Environment Variables Required
Set these in Render's dashboard (Environment tab):
```
SUPABASE_URL
SUPABASE_KEY
SUPABASE_SERVICE_ROLE_KEY
ENV=production
```

### Automatic Deploys
Default: every push to the tracked branch triggers a deploy. You can disable auto deploy and trigger manual deploys from the Render UI if needed.

### Logs & Debugging
Use the Render "Logs" tab. Health endpoint: `/health` returns `{ "status": "ok" }`.

### Common Issues
| Symptom | Cause | Fix |
|---------|-------|-----|
| 404 /health | Build succeeded but wrong root dir | Ensure Root Directory is `backend` |
| Crash on start (BaseSettings import error) | Missing `pydantic-settings` or wrong import | Confirm requirements & import from `pydantic_settings` |
| 500 Supabase error | Missing env vars | Re-check variable names in dashboard |
| Slow first request | Cold start on free tier | Keep occasional pings or upgrade plan |
| 500 server_misconfigured_service_role_key_required on admin writes | Server is using anon key so RLS blocks inserts/updates/deletes | Set SUPABASE_SERVICE_ROLE_KEY in environment and restart. Never expose this key to clients. |

### Redeploy Manually
Click "Manual Deploy" > "Clear build cache & deploy" if requirements changed.

### Custom Domain
Add domain in Render settings; point DNS CNAME to Render-provided target; wait for certificate provisioning.


## Database Migrations & Seeding (Announcements/Events)

### Local Workflow
1. Install Docker and Supabase CLI (`npm install -g supabase`).
2. In project root, run:
	```powershell
	supabase init
	supabase start
	```
3. Place migration SQL files in `supabase/migrations/`.
4. Apply all migrations locally:
	```powershell
	supabase db reset
	```
5. (Optional) Seed dev data:
	```powershell
	psql < supabase/seeds/seed_announcements_events.sql
	```

### Production Workflow
1. Ensure you are logged in to the correct Supabase account/project in CLI.
2. Apply migrations to prod:
	```powershell
	supabase db push
	```
	Or upload SQL via Supabase dashboard if CLI is not available.
3. (Optional) Manually apply seed file in prod only if needed (not recommended for real data).

### Password reset emails (hosted project)
`POST /auth/password-reset` makes Supabase email a code, and the app asks for that code. In the Supabase dashboard:
1. Under Authentication > Emails, set the "Reset password" template to `supabase/templates/recovery.html`. The default template has only a link, which the app cannot use.
2. Set up [custom SMTP](https://supabase.com/docs/guides/auth/auth-smtp). Without it, Supabase emails only the project's own team members, two messages per hour, so students get nothing.
3. Raise the email limit under Rate Limits if many students may reset at once (custom SMTP starts at 30 per hour).

### Dev deployment for testing
The dev Render service is `https://backend-service-dev.onrender.com`.

- `GET /health` returns `{"status": "ok"}` and is the liveness check.
- `/docs` serves the FastAPI Swagger UI for the API.







### Migration Files
All migrations live in `supabase/migrations/`, named `<YYYYMMDDHHMMSS>_<name>.sql` and applied in name order. `npx supabase start` (or `npx supabase db reset`) applies them to the local database. Each one is safe to run more than once.

**Applying migrations by hand in the Supabase dashboard:** they moved from `migrations/` to `supabase/migrations/` (same contents, new names). Apply any you haven't run yet, in name order. New migrations go in `supabase/migrations/` with a timestamp later than the last file.

## Project Structure
```
core/          # config, supabase client, middleware
routers/       # route definitions (FastAPI APIRouter)
services/      # business logic orchestrating external calls
schemas/       # Pydantic models
utils/         # helpers/utilities
tests/         # pytest test modules
supabase/      # Supabase CLI config and migrations (see above)
```

## Health Check
GET /health returns `{ "status": "ok" }` used by Fly and uptime monitors.

## Notes
- Centralized config in `core/config.py` (Pydantic Settings) replaces scattered dotenv loads.
- Use service role key **only** on server (never expose to clients).
- Add new env vars in `Settings` class for validation.

## Announcements & Events API (CRUD Summary)
Announcements endpoints:
```
GET  /announcements/                # Paginated list (cursor)
GET  /announcements/{id}            # Fetch single
POST /announcements/                # Create (admin)
PUT  /announcements/{id}            # Partial update (admin) – behaves like PATCH (only provided fields updated)
DELETE /announcements/{id}          # Delete (admin)
```
Events endpoints:
```
GET  /events/upcoming               # Paginated upcoming events
POST /events/                       # Create (admin)
PUT  /events/{id}                   # Update (admin)
```

### Partial Update Semantics
Although we expose a `PUT` for announcements updates, the service performs a partial update (only provided fields are modified). This is intentional to reduce payload verbosity; future iteration may add a formal `PATCH` alias. Documented here to avoid confusion.

### Tags Normalization
Announcement tags are lowercased and trimmed on both create and update. Updating tags replaces the entire tag list with the provided array.

### Metrics Added
```
announcement_update_total
announcement_update_not_found
announcement_update_error
announcement_delete_total
announcement_delete_not_found
announcement_delete_error
```
Use `/metrics` to scrape Prometheus-format counters.

## Changelog (Excerpt)
| Date | Change |
|------|--------|
| 2025-08-22 | Added announcement update/delete endpoints with admin auth & metrics; clarified partial update semantics. |
