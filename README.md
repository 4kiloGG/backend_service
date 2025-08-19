# Backend (FastAPI)

Core API for Gibi Gubae platform.

## Environment Variables (.env)
```
SUPABASE_URL=...
SUPABASE_ANON_KEY=...
SUPABASE_SERVICE_ROLE_KEY=...
# Backward compatibility (optional)
SUPABASE_KEY=...
ENV=development
```

## Run Locally
```
pip install -r requirements.txt
uvicorn main:app --reload
```
Visit http://127.0.0.1:8000/health

## Deployment (Fly.io)
```
fly launch --no-deploy
fly secrets set SUPABASE_URL=... SUPABASE_ANON_KEY=... SUPABASE_SERVICE_ROLE_KEY=...
fly deploy
```

## Project Structure
```
core/          # config, supabase client, middleware
routers/       # route definitions (FastAPI APIRouter)
services/      # business logic orchestrating external calls
schemas/       # Pydantic models
utils/         # helpers/utilities
tests/         # pytest test modules
```

## Health Check
GET /health returns `{ "status": "ok" }` used by Fly and uptime monitors.

## Notes
- Centralized config in `core/config.py` (Pydantic Settings) replaces scattered dotenv loads.
- Use service role key **only** on server (never expose to clients).
- Add new env vars in `Settings` class for validation.
