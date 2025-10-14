from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse
import httpx

router = APIRouter()

from core.config import get_settings
settings = get_settings()
SUPABASE_SERVICE_ROLE_KEY = settings.supabase_service_role_key
SUPABASE_PROJECT_URL = str(settings.supabase_url)

@router.get("/auth/confirm", response_class=HTMLResponse)
async def confirm_email(request: Request):
    access_token = request.query_params.get("access_token")
    print("The request for confirmation email was: ", request)
    type_ = request.query_params.get("type")
    if not access_token or type_ != "signup":
        raise HTTPException(status_code=400, detail="Invalid confirmation link.")

    if not SUPABASE_SERVICE_ROLE_KEY or not SUPABASE_PROJECT_URL:
        raise HTTPException(status_code=500, detail="Supabase configuration missing.")

    headers = {
        "apiKey": SUPABASE_SERVICE_ROLE_KEY,
        "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}",
    }
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{SUPABASE_PROJECT_URL}/auth/v1/user",
            headers={**headers, "Authorization": f"Bearer {access_token}"}
        )
        if resp.status_code != 200:
            html_content = """
            <html>
                <head><title>Invalid or Expired Link</title></head>
                <body>
                    <h2>Invalid or expired confirmation link.</h2>
                    <p>Please try registering again or contact support.</p>
                </body>
            </html>
            """
            return HTMLResponse(content=html_content, status_code=400)
        user_data = resp.json()
        # Optionally, check user_data["email_confirmed_at"] or similar fields

    html_content = """
    <html>
        <head><title>Email Confirmed</title></head>
        <body>
            <h2>Your email has been confirmed!</h2>
            <p>You can now return to the app and log in.</p>
        </body>
    </html>
    """
    return HTMLResponse(content=html_content, status_code=200)
