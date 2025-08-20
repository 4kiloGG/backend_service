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
7. Start Command:
	```
	uvicorn main:app --host 0.0.0.0 --port $PORT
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
SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY
ENV=production
```
(`SUPABASE_KEY` optional legacy fallback.)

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

### Redeploy Manually
Click "Manual Deploy" > "Clear build cache & deploy" if requirements changed.

### Custom Domain
Add domain in Render settings; point DNS CNAME to Render-provided target; wait for certificate provisioning.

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
- Centralized config ein `core/config.py` (Pydantic Settings) replaces scattered dotenv loads.
- Use service role key **only** on server (never expose to clients).
- Add new env vars in `Settings` class for validation.
