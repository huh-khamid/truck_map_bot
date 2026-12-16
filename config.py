import os
import re
import ssl as ssl_module

from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN: str = os.environ["BOT_TOKEN"]
ORS_API_KEY: str = os.environ["ORS_API_KEY"]

# Whitelist: comma-separated Telegram user IDs; empty = allow all
WHITELIST: set[int] = {
    int(uid.strip())
    for uid in os.environ.get("WHITELIST", "").split(",")
    if uid.strip().isdigit()
}

# --- PostgreSQL ---
_raw_db_url = os.environ["DATABASE_URL"]
# asyncpg doesn't support sslmode in the DSN; strip it and handle separately
DATABASE_URL: str = re.sub(r"[?&]sslmode=\w+", "", _raw_db_url).rstrip("?").rstrip("&")
_needs_ssl = (
    "sslmode=require" in _raw_db_url
    or "neon.tech" in _raw_db_url
    or "supabase.co" in _raw_db_url
)
DATABASE_SSL = ssl_module.create_default_context() if _needs_ssl else None

# --- Webhook ---
WEBHOOK_HOST: str = os.environ.get("WEBHOOK_HOST", "").rstrip("/")
WEBHOOK_PATH: str = f"/webhook/{BOT_TOKEN}"
WEBHOOK_URL: str = f"{WEBHOOK_HOST}{WEBHOOK_PATH}"
WEBHOOK_SECRET: str = os.environ.get("WEBHOOK_SECRET", "")

PORT: int = int(os.environ.get("PORT", 8000))
