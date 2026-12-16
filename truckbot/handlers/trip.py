"""Trip flow: cargo → from → to → route + GPX."""
from __future__ import annotations

import re
from html import escape

import aiohttp
import asyncpg
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

from truckbot import config, database
from truckbot.keyboards import (
    SETTINGS_BTN,
    TRIP_BTN,
    LastCargoCD,
    last_cargo_kb,
    location_kb,
    main_menu_kb,
)
from truckbot.services import gpx as gpx_svc
from truckbot.services import ors
from truckbot.states import TripFlow

_LATLON_RE = re.compile(
    r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$"
)


def _parse_float(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def _parse_latlon(text: str) -> tuple[float, float] | None:
    """Parse 'lat, lon' text → (lon, lat) for ORS, or None."""
    m = _LATLON_RE.match(text)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return lon, lat
    return None


async def _build_route(
    message: Message,
    state: FSMContext,
    db_pool: asyncpg.Pool,
    http_session: aiohttp.ClientSession,
) -> None:
    data = await state.get_data()
    await state.clear()

    user = await database.get_user(db_pool, message.from_user.id)
    if not user:
        await message.answer("Параметры ТС не найдены. Используй /start.")
        return

    cargo_weight: float = data["cargo_weight"]
    cargo_height: float = data["cargo_height"]
    total_weight = round(user["weight_empty"] + cargo_weight, 2)
    eff_height = max(user["vehicle_height"], cargo_height)

    await database.update_user(
        db_pool,
        message.from_user.id,
        last_cargo_weight=cargo_weight,
        last_cargo_height=cargo_height,
    )

    await message.answer("⏳ Строю маршрут…")

    result = await ors.get_route(
        session=http_session,
        from_lonlat=(data["from_lon"], data["from_lat"]),
        to_lonlat=(data["to_lon"], data["to_lat"]),
        height=eff_height,
        weight=total_weight,
        length=user["tractor_length"],
        width=user["vehicle_width"] or 2.55,
    )

    if isinstance(result, str):
        await message.answer(f"❌ Не удалось построить маршрут:\n{result}")
        return

    warn_text = ""
    if result.warnings:
        lines = "\n".join(f"• {w}" for w in result.warnings)
        warn_text = f"\n\n⚠️ <b>Предупреждения:</b>\n{lines}"

    from_name = escape(data["from_name"])
    to_name = escape(data["to_name"])

    text = (
        f"✅ <b>Маршрут построен!</b>\n\n"
        f"📍 <b>Откуда:</b> {from_name}\n"
        f"📍 <b>Куда:</b> {to_name}\n\n"
        f"📏 <b>Расстояние:</b> {result.distance_km:.1f} км\n"
        f"⏱ <b>Время:</b> {result.duration_str}\n\n"
        f"🚛 <b>Параметры ТС:</b>\n"
        f"• Масса: {total_weight:.2f} т\n"
        f"• Высота: {eff_height:.2f} м\n"
        f"• Длина: {user['tractor_length']:.2f} м\n"
        f"• Ширина: {(user['vehicle_width'] or 2.55):.2f} м"
        f"{warn_text}\n\n"
        f"❗️ <i>Дорожные знаки имеют приоритет над данными бота!</i>"
    )
    await message.answer(text, parse_mode="HTML")

    route_name = f"{data['from_name']} → {data['to_name']}"
    gpx_content = gpx_svc.build_gpx(result.coordinates, name=route_name)
    gpx_file = BufferedInputFile(gpx_content.encode("utf-8"), filename="route.gpx")
    await message.answer_document(
        gpx_file,
        caption="📎 GPX-маршрут — загрузи в OsmAnd, Sygic или другой навигатор",
        reply_markup=main_menu_kb(),
    )


def setup_router(router: Router) -> None:

    _MENU_BTNS = {TRIP_BTN, SETTINGS_BTN}

    @router.message(Command("trip"))
    @router.message(F.text == TRIP_BTN)
    async def cmd_trip(
        message: Message, state: FSMContext, db_pool: asyncpg.Pool
    ) -> None:
        user = await database.get_user(db_pool, message.from_user.id)
        if not user or not user["tractor_length"]:
            await message.answer("Сначала настрой параметры ТС через /start.")
            return
        await state.clear()
        await state.set_state(TripFlow.cargo_weight)
        lw = user["last_cargo_weight"]
        lh = user["last_cargo_height"]
        kb = last_cargo_kb(lw, lh) if (lw and lh) else None
        await message.answer(
            "Введи <b>вес груза</b> в тоннах (например: 15):",
            parse_mode="HTML",
            reply_markup=kb,
        )

    @router.callback_query(LastCargoCD.filter(), TripFlow.cargo_weight)
    async def use_last_cargo(
        call: CallbackQuery, state: FSMContext, db_pool: asyncpg.Pool
    ) -> None:
        user = await database.get_user(db_pool, call.from_user.id)
        lw = user["last_cargo_weight"] if user else None
        lh = user["last_cargo_height"] if user else None
        if not lw or not lh:
            await call.answer("Нет сохранённых данных.", show_alert=True)
            return
        await call.message.edit_reply_markup()
        await state.update_data(cargo_weight=lw, cargo_height=lh)
        await state.set_state(TripFlow.location_from)
        kb = location_kb(config.WEBAPP_MAP_URL) if config.WEBAPP_MAP_URL else None
        await call.message.answer(
            "📍 Откуда? Отправь геолокацию, адрес или «широта, долгота»:",
            reply_markup=kb,
        )
        await call.answer()

    @router.message(TripFlow.cargo_weight, ~Command("start", "settings", "trip", "cancel"),
                    ~F.text.in_(_MENU_BTNS))
    async def process_cargo_weight(message: Message, state: FSMContext) -> None:
        val = _parse_float(message.text or "")
        if val is None or not (0 <= val <= 100):
            await message.answer("Укажи вес груза от 0 до 100 т:")
            return
        await state.update_data(cargo_weight=val)
        await state.set_state(TripFlow.cargo_height)
        await message.answer(
            "Введи <b>высоту с грузом</b> в метрах (например: 4.2).\n"
            "Если равна пустому ТС — введи то же значение:",
            parse_mode="HTML",
        )

    @router.message(TripFlow.cargo_height, ~Command("start", "settings", "trip", "cancel"),
                    ~F.text.in_(_MENU_BTNS))
    async def process_cargo_height(message: Message, state: FSMContext) -> None:
        val = _parse_float(message.text or "")
        if val is None or not (1 <= val <= 6):
            await message.answer("Укажи высоту от 1 до 6 м:")
            return
        await state.update_data(cargo_height=val)
        await state.set_state(TripFlow.location_from)
        kb = location_kb(config.WEBAPP_MAP_URL) if config.WEBAPP_MAP_URL else None
        await message.answer(
            "📍 Откуда? Отправь геолокацию, адрес или «широта, долгота»:",
            reply_markup=kb,
        )

    @router.message(TripFlow.location_from, F.location)
    async def from_pin(
        message: Message, state: FSMContext, http_session: aiohttp.ClientSession
    ) -> None:
        lon, lat = message.location.longitude, message.location.latitude
        label = await ors.reverse_geocode(http_session, lon, lat)
        await state.update_data(from_lon=lon, from_lat=lat, from_name=label)
        await state.set_state(TripFlow.location_to)
        kb = location_kb(config.WEBAPP_MAP_URL) if config.WEBAPP_MAP_URL else None
        await message.answer(
            f"✅ Откуда: {escape(label)}\n\n"
            "📍 Куда? Отправь геолокацию, адрес или «широта, долгота»:",
            reply_markup=kb,
        )

    @router.message(TripFlow.location_from, F.text,
                    ~Command("start", "settings", "trip", "cancel"),
                    ~F.text.in_(_MENU_BTNS))
    async def from_text(
        message: Message, state: FSMContext, http_session: aiohttp.ClientSession
    ) -> None:
        text = message.text or ""
        coords = _parse_latlon(text)
        if coords:
            lon, lat = coords
            label = await ors.reverse_geocode(http_session, lon, lat)
        else:
            result = await ors.geocode(http_session, text)
            if not result:
                await message.answer(
                    "Не могу найти адрес. Попробуй ещё раз или отправь геолокацию."
                )
                return
            lon, lat, label = result
        await state.update_data(from_lon=lon, from_lat=lat, from_name=label)
        await state.set_state(TripFlow.location_to)
        kb = location_kb(config.WEBAPP_MAP_URL) if config.WEBAPP_MAP_URL else None
        await message.answer(
            f"✅ Откуда: {escape(label)}\n\n"
            "📍 Куда? Отправь геолокацию, адрес или «широта, долгота»:",
            reply_markup=kb,
        )

    @router.message(TripFlow.location_to, F.location)
    async def to_pin(
        message: Message,
        state: FSMContext,
        db_pool: asyncpg.Pool,
        http_session: aiohttp.ClientSession,
    ) -> None:
        lon, lat = message.location.longitude, message.location.latitude
        label = await ors.reverse_geocode(http_session, lon, lat)
        await state.update_data(to_lon=lon, to_lat=lat, to_name=label)
        await _build_route(message, state, db_pool, http_session)

    @router.message(TripFlow.location_to, F.text,
                    ~Command("start", "settings", "trip", "cancel"),
                    ~F.text.in_(_MENU_BTNS))
    async def to_text(
        message: Message,
        state: FSMContext,
        db_pool: asyncpg.Pool,
        http_session: aiohttp.ClientSession,
    ) -> None:
        text = message.text or ""
        coords = _parse_latlon(text)
        if coords:
            lon, lat = coords
            label = await ors.reverse_geocode(http_session, lon, lat)
        else:
            result = await ors.geocode(http_session, text)
            if not result:
                await message.answer(
                    "Не могу найти адрес. Попробуй ещё раз или отправь геолокацию."
                )
                return
            lon, lat, label = result
        await state.update_data(to_lon=lon, to_lat=lat, to_name=label)
        await _build_route(message, state, db_pool, http_session)
