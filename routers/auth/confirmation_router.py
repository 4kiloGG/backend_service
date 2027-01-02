from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse
import httpx

router = APIRouter()

from core.config import get_settings
settings = get_settings()
SUPABASE_SERVICE_ROLE_KEY = settings.supabase_service_role_key
SUPABASE_PROJECT_URL = str(settings.supabase_url)

# Supabase's own link redirects here with its answer after the "#" (#access_token=...&type=signup, or
# #error=...). Browsers don't send that part to the server, so this page reads it. By then Supabase has
# already confirmed the email; the tokens aren't needed and are dropped from the address.
LINK_RESULT_PAGE = """<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Gibi Gubae</title>
<style>body{font-family:sans-serif;max-width:26rem;margin:15vh auto;padding:0 1.25rem;text-align:center;color:#17231f}</style></head>
<body>
<h2 id="title">Gibi Gubae</h2>
<p id="text">Return to the app and log in.</p>
<script>
(function () {
  var answer = new URLSearchParams(location.hash.slice(1) || location.search.slice(1));
  var title = document.getElementById("title"), text = document.getElementById("text");
  if (answer.has("error") || answer.has("error_code")) {
    title.textContent = "This link has expired or was already used";
    text.textContent = "If you confirmed your email before, open the app and log in. If you cannot log in, contact an admin.";
  } else if (answer.has("access_token")) {
    title.textContent = "Your email has been confirmed!";
    text.textContent = "Open the app and log in. An admin still has to approve your account.";
  }
  history.replaceState(null, "", location.pathname);
})();
</script>
</body>
</html>"""


@router.get("/auth/confirm", response_class=HTMLResponse)
async def confirm_email(request: Request):
    access_token = request.query_params.get("access_token")
    type_ = request.query_params.get("type")
    if not access_token:
        return HTMLResponse(LINK_RESULT_PAGE)
    if type_ != "signup":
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
