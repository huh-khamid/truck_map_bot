"""Configuration and startup validation.

All errors are collected and printed together in Russian; sys.exit(1) with no traceback.
"""
from __future__ import annotations

import os
import re
import ssl as _ssl
import sys

from dotenv import load_dotenv


def _collect_errors(env: dict | None = None) -> tuple[dict, list[str]]:
    """Return (cfg_dict, error_list); does NOT call sys.exit."""
    if env is None:
        env = os.environ
    cfg: dict = {}
    errs: list[str] = []

    # BOT_TOKEN
    cfg["BOT_TOKEN"] = env.get("BOT_TOKEN", "")
    if not cfg["BOT_TOKEN"]:
        errs.append("BOT_TOKEN: обязательная переменная не задана")

    # DATABASE_URL
    raw_db = env.get("DATABASE_URL", "")
    if not raw_db:
        errs.append("DATABASE_URL: обязательная переменная не задана")
        cfg["DATABASE_URL"] = ""
        cfg["DATABASE_SSL"] = None
    else:
        # Normalize postgres:// → postgresql:// (asyncpg requires the latter)
        normalized = re.sub(r"^postgres://", "postgresql://", raw_db)
        # Strip channel_binding (not supported by asyncpg)
        clean = re.sub(r"[?&]channel_binding=\w+", "", normalized)
        # Strip sslmode (handled via ssl= kwarg instead)
        clean = re.sub(r"[?&]sslmode=\w+", "", clean).rstrip("?").rstrip("&")
        cfg["DATABASE_URL"] = clean
        cfg["DATABASE_SSL"] = (
            _ssl.create_default_context()
            if (
                "sslmode=require" in raw_db
                or "neon.tech" in raw_db
                or "supabase.co" in raw_db
            )
            else None
        )

    # ORS_API_KEY
    cfg["ORS_API_KEY"] = env.get("ORS_API_KEY", "")
    if not cfg["ORS_API_KEY"]:
        errs.append("ORS_API_KEY: обязательная переменная не задана")

    # ORS_BASE_URL (optional, has a sane default)
    cfg["ORS_BASE_URL"] = env.get("ORS_BASE_URL", "https://api.openrouteservice.org").rstrip("/")

    # ALLOWED_IDS — 1 to 5 unique integer Telegram user IDs
    raw_ids = env.get("ALLOWED_IDS", "").strip()
    if not raw_ids:
        errs.append("ALLOWED_IDS: нужно указать хотя бы 1 Telegram ID")
        cfg["ALLOWED_IDS"] = set()
    else:
        parsed: set[int] = set()
        bad: list[str] = []
        for part in raw_ids.split(","):
            p = part.strip()
            if p.lstrip("-").isdigit():
                parsed.add(int(p))
            elif p:
                bad.append(p)
        if bad:
            errs.append(f"ALLOWED_IDS: не числа — {', '.join(bad)}")
        if len(parsed) > 5:
            errs.append(
                f"ALLOWED_IDS: допустимо не более 5 уникальных ID, указано {len(parsed)}"
            )
        cfg["ALLOWED_IDS"] = parsed

    # Webhook
    cfg["WEBHOOK_HOST"] = env.get("WEBHOOK_HOST", "").rstrip("/")
    secret = env.get("WEBHOOK_SECRET", "")
    if secret and not re.fullmatch(r"[A-Za-z0-9_\-]{16,256}", secret):
        errs.append(
            "WEBHOOK_SECRET: допустимы символы [A-Za-z0-9_-], длина 16–256 символов"
        )
    cfg["WEBHOOK_SECRET"] = secret

    cfg["PORT"] = int(env.get("PORT", "8000"))

    return cfg, errs


def _load() -> dict:
    load_dotenv()
    cfg, errs = _collect_errors()
    if errs:
        print(
            "Ошибки конфигурации:\n" + "\n".join(f"  • {e}" for e in errs),
            file=sys.stderr,
        )
        sys.exit(1)
    return cfg


_CFG = _load()

BOT_TOKEN: str = _CFG["BOT_TOKEN"]
DATABASE_URL: str = _CFG["DATABASE_URL"]
DATABASE_SSL = _CFG["DATABASE_SSL"]
ORS_API_KEY: str = _CFG["ORS_API_KEY"]
ORS_BASE_URL: str = _CFG["ORS_BASE_URL"]
ALLOWED_IDS: set[int] = _CFG["ALLOWED_IDS"]
WEBHOOK_HOST: str = _CFG["WEBHOOK_HOST"]
WEBHOOK_PATH: str = f"/webhook/{_CFG['BOT_TOKEN']}"
WEBHOOK_URL: str = f"{_CFG['WEBHOOK_HOST']}{WEBHOOK_PATH}"
WEBHOOK_SECRET: str = _CFG["WEBHOOK_SECRET"]
PORT: int = _CFG["PORT"]
WEBAPP_MAP_URL: str = f"{_CFG['WEBHOOK_HOST']}/webapp/map.html" if _CFG["WEBHOOK_HOST"] else ""
WEBAPP_APP_URL: str = f"{_CFG['WEBHOOK_HOST']}/webapp/app.html" if _CFG["WEBHOOK_HOST"] else ""
