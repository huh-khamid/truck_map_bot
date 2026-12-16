"""Handle Telegram Mini App (web_app_data) messages from the map picker."""
from __future__ import annotations

import asyncio
import json

import aiohttp
import asyncpg
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from truckbot.handlers.trip import _build_route
from truckbot.keyboards import main_menu_kb
from truckbot.services import ors
from truckbot.states import TripFlow


def setup_router(router: Router) -> None:

    @router.message(F.web_app_data)
    async def handle_map_data(
        message: Message,
        state: FSMContext,
        db_pool: asyncpg.Pool,
        http_session: aiohttp.ClientSession,
    ) -> None:
        try:
            payload = json.loads(message.web_app_data.data)
            fr = payload["from"]
            to = payload["to"]
            from_lon = float(fr["lon"])
            from_lat = float(fr["lat"])
            to_lon   = float(to["lon"])
            to_lat   = float(to["lat"])
        except (KeyError, ValueError, json.JSONDecodeError):
            await message.answer("Неверные данные карты. Попробуй ещё раз.")
            return

        state_data = await state.get_data()
        if "cargo_weight" not in state_data:
            await message.answer(
                "Сначала начни маршрут — нажми /trip и укажи параметры груза.",
                reply_markup=main_menu_kb(),
            )
            return

        await message.answer("⏳ Определяю адреса и строю маршрут…")

        from_name, to_name = await asyncio.gather(
            ors.reverse_geocode(http_session, from_lon, from_lat),
            ors.reverse_geocode(http_session, to_lon, to_lat),
        )

        await state.update_data(
            from_lon=from_lon, from_lat=from_lat, from_name=from_name,
            to_lon=to_lon,   to_lat=to_lat,   to_name=to_name,
        )
        await state.set_state(TripFlow.location_to)
        await _build_route(message, state, db_pool, http_session)
