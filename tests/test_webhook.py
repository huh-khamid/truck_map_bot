"""Tests for /health and /webhook HTTP endpoints."""
import json
import os

import pytest
import pytest_asyncio
from aiohttp.test_utils import TestClient

os.environ.setdefault("WEBHOOK_SECRET", "")

from truckbot.app import build_app, create_bot, create_dispatcher
from truckbot import config


@pytest_asyncio.fixture
async def client(aiohttp_client):
    bot = create_bot()
    dp = create_dispatcher()
    app = build_app(bot=bot, dp=dp)
    return await aiohttp_client(app)


@pytest.mark.asyncio
async def test_health_get(client):
    resp = await client.get("/health")
    assert resp.status == 200
    text = await resp.text()
    assert text == "OK"


@pytest.mark.asyncio
async def test_health_head(client):
    resp = await client.head("/health")
    assert resp.status == 200
    # HEAD must not return a body
    body = await resp.read()
    assert body == b""


@pytest.mark.asyncio
async def test_webhook_no_secret_when_not_configured(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "")
    # With no secret configured, webhook should process (or at least not 401)
    resp = await client.post(
        config.WEBHOOK_PATH,
        data=json.dumps({"update_id": 1}),
        headers={"Content-Type": "application/json"},
    )
    assert resp.status != 401


@pytest.mark.asyncio
async def test_webhook_missing_secret_header_returns_401(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "AAAAAAAAAAAAAAAA")
    resp = await client.post(
        config.WEBHOOK_PATH,
        data=json.dumps({"update_id": 1}),
        headers={"Content-Type": "application/json"},
    )
    assert resp.status == 401


@pytest.mark.asyncio
async def test_webhook_wrong_secret_returns_401(client, monkeypatch):
    monkeypatch.setattr(config, "WEBHOOK_SECRET", "AAAAAAAAAAAAAAAA")
    resp = await client.post(
        config.WEBHOOK_PATH,
        data=json.dumps({"update_id": 1}),
        headers={
            "Content-Type": "application/json",
            "X-Telegram-Bot-Api-Secret-Token": "WRONG_SECRET_HERE_XYZ",
        },
    )
    assert resp.status == 401


@pytest.mark.asyncio
async def test_webhook_correct_secret_accepted(client, monkeypatch):
    secret = "AAAAAAAAAAAAAAAA"
    monkeypatch.setattr(config, "WEBHOOK_SECRET", secret)
    # An invalid Telegram update body will produce a non-401 response
    resp = await client.post(
        config.WEBHOOK_PATH,
        data=json.dumps({"update_id": 1}),
        headers={
            "Content-Type": "application/json",
            "X-Telegram-Bot-Api-Secret-Token": secret,
        },
    )
    assert resp.status != 401
