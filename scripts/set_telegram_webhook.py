"""Point the Telegram bot at the backend's webhook (run once after creating the bot, or when the URL changes).

Needs TELEGRAM_BOT_TOKEN, TELEGRAM_WEBHOOK_SECRET and BACKEND_URL in the environment.
The same TELEGRAM_WEBHOOK_SECRET (and TELEGRAM_BOT_TOKEN, TELEGRAM_BOT_USERNAME) must be set on Render.
"""

import os
import sys

import httpx


def main() -> int:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    secret = os.environ["TELEGRAM_WEBHOOK_SECRET"]
    url = os.environ["BACKEND_URL"].rstrip("/") + "/telegram/webhook"
    resp = httpx.post(
        f"https://api.telegram.org/bot{token}/setWebhook",
        json={"url": url, "secret_token": secret, "allowed_updates": ["message"]},
        timeout=20.0,
    )
    print(resp.status_code, resp.json())
    return 0 if resp.status_code == 200 and resp.json().get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
