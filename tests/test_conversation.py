"""Full conversation flow tests against a fake ORS server."""
from __future__ import annotations

from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any
from unittest.mock import patch

import aiohttp
import pytest
import pytest_asyncio
from aiohttp import web

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.types import Chat, Document, Message, Update, User

from truckbot.app import create_dispatcher
from truckbot import config


# ── Fake ORS server ───────────────────────────────────────────────────────────

GEO_RESP = {
    "features": [{
        "geometry": {"coordinates": [37.617, 55.755]},
        "properties": {"label": "Москва"},
    }]
}
ROUTE_RESP = {
    "features": [{
        "geometry": {"type": "LineString", "coordinates": [[37.617, 55.755], [38.0, 56.0]]},
        "properties": {
            "summary": {"distance": 100.0, "duration": 3600},
            "warnings": [],
            "extras": {
                "waytype": {"summary": []},
                "surface": {"summary": []},
                "tollways": {"summary": []},
            },
        },
    }]
}


async def _geo_handler(req: web.Request) -> web.Response:
    return web.json_response(GEO_RESP)


async def _rev_handler(req: web.Request) -> web.Response:
    return web.json_response(GEO_RESP)


async def _dir_handler(req: web.Request) -> web.Response:
    return web.json_response(ROUTE_RESP)


@pytest_asyncio.fixture
async def ors_server(aiohttp_server):
    app = web.Application()
    app.router.add_get("/pelias/v1/search", _geo_handler)
    app.router.add_get("/pelias/v1/reverse", _rev_handler)
    app.router.add_post("/openrouteservice/v2/directions/driving-hgv/geojson", _dir_handler)
    return await aiohttp_server(app)


# ── Mock Telegram session ─────────────────────────────────────────────────────

def _reply_msg(uid=111222333) -> Message:
    return Message(
        message_id=99,
        date=datetime(2024, 1, 1),
        chat=Chat(id=uid, type="private"),
        text="ok",
    )


def _doc_msg(uid=111222333) -> Message:
    return Message(
        message_id=100,
        date=datetime(2024, 1, 1),
        chat=Chat(id=uid, type="private"),
        document=Document(file_id="x", file_unique_id="y"),
    )


class _RecordingSession(BaseSession):
    """Intercepts all Telegram API calls, records send_message/send_document."""

    def __init__(self):
        super().__init__()
        self.sent: list[str] = []
        self.docs: list = []

    async def make_request(self, bot: Bot, method: Any, timeout=None):
        from aiogram.methods import SendMessage, SendDocument, AnswerCallbackQuery
        if isinstance(method, SendMessage):
            self.sent.append(method.text or "")
            return _reply_msg()
        if isinstance(method, SendDocument):
            self.docs.append(method.document)
            return _doc_msg()
        if isinstance(method, AnswerCallbackQuery):
            return True
        return _reply_msg()

    async def stream_content(self, url, headers=None, timeout=30, chunk_size=65536, raise_for_status=True) -> AsyncGenerator[bytes, None]:
        yield b""

    async def close(self):
        pass


def _user(uid=111222333):
    return User(id=uid, is_bot=False, first_name="Тест", username="tester")


def _chat(uid=111222333):
    return Chat(id=uid, type="private")


def _msg_obj(text: str, uid=111222333, msg_id=1) -> Message:
    return Message(
        message_id=msg_id,
        date=datetime(2024, 1, 1),
        chat=_chat(uid),
        from_user=_user(uid),
        text=text,
    )


# ── Tests ─────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_start_triggers_setup_on_new_user(ors_server, monkeypatch):
    monkeypatch.setattr(config, "ORS_BASE_URL", f"http://127.0.0.1:{ors_server.port}")

    session = _RecordingSession()
    bot = Bot(
        token="1234567890:AAAAAAAAAAAAAAAAAAAAABBBBBBBBBBBbbbb",
        session=session,
    )

    dp = create_dispatcher()
    dp["db_pool"] = object()
    dp["http_session"] = object()

    async def _no_user(pool, tid):
        return None

    with patch("truckbot.database.get_user", _no_user):
        u = Update(update_id=1, message=_msg_obj("/start"))
        u = Update.model_validate(u.model_dump(), context={"bot": bot})
        await dp.feed_update(bot, u)

    combined = " ".join(session.sent).lower()
    assert "длину" in combined or "настроим" in combined or "привет" in combined


@pytest.mark.asyncio
async def test_trip_full_flow_text_addresses(ors_server, monkeypatch):
    monkeypatch.setattr(config, "ORS_BASE_URL", f"http://127.0.0.1:{ors_server.port}")

    session = _RecordingSession()
    bot = Bot(
        token="1234567890:AAAAAAAAAAAAAAAAAAAAABBBBBBBBBBBbbbb",
        session=session,
    )

    dp = create_dispatcher()

    _user_db = {
        "telegram_id": 111222333,
        "tractor_length": 18.75,
        "weight_empty": 20.0,
        "vehicle_height": 4.0,
        "vehicle_width": 2.55,
        "last_cargo_weight": None,
        "last_cargo_height": None,
    }

    async def _get_user(pool, tid):
        return _user_db

    async def _update_user(pool, tid, **fields):
        _user_db.update(fields)

    async with aiohttp.ClientSession() as http_session:
        dp["db_pool"] = object()
        dp["http_session"] = http_session

        async def feed(text, mid):
            u = Update(update_id=mid, message=_msg_obj(text, msg_id=mid))
            u = Update.model_validate(u.model_dump(), context={"bot": bot})
            await dp.feed_update(bot, u)

        with patch("truckbot.database.get_user", _get_user), \
             patch("truckbot.database.update_user", _update_user):

            await feed("/trip", 1)         # start trip
            await feed("15", 2)            # cargo weight
            await feed("4.2", 3)           # cargo height
            await feed("Москва", 4)        # from address (geocoded)
            await feed("55.75, 37.62", 5)  # to as lat,lon

    combined = " ".join(session.sent).lower()
    assert "маршрут" in combined or "откуда" in combined
    assert session.docs, "GPX document should have been sent"
