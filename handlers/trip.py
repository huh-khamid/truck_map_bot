"""Trip flow: cargo params → from → to → route + GPX."""
from __future__ import annotations

import asyncpg
import aiohttp
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message

import database
from keyboards import LastCargoCD, last_cargo_height_kb, last_cargo_weight_kb
from services.gpx import build_gpx
from services import ors
from states import TripFlow

router = Router()


def _parse(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


# ── /trip ──────────────────────────────────────────────────────────────────────

@router.message(Command("trip"))
async def cmd_trip(message: Message, state: FSMContext, db_pool: asyncpg.Pool) -> None:
    user = await database.get_user(db_pool, message.from_user.id)
    if not user or not user["tractor_length"]:
        await message.answer("Сначала настрой параметры ТС через /start.")
        return

    await state.clear()
    await state.set_state(TripFlow.cargo_weight)

    kb = last_cargo_weight_kb(user["last_cargo_weight"]) if user["last_cargo_weight"] else None
    await message.answer(
        "Введи <b>вес груза</b> (тонн, например: 15):",
        parse_mode="HTML",
        reply_markup=kb,
    )


# ── Cargo weight ──────────────────────────────────────────────────────────────

@router.callback_query(LastCargoCD.filter(F.field == "weight"), TripFlow.cargo_weight)
async def use_last_weight(call: CallbackQuery, state: FSMContext, db_pool: asyncpg.Pool) -> None:
    user = await database.get_user(db_pool, call.from_user.id)
    val = user["last_cargo_weight"] if user else None
    if not val:
        await call.answer("Нет сохранённого значения.", show_alert=True)
        return
    await call.message.edit_reply_markup()
    await state.update_data(cargo_weight=val)
    await _ask_cargo_height(call.message, state, db_pool, call.from_user.id)
    await call.answer()


@router.message(TripFlow.cargo_weight)
async def process_cargo_weight(message: Message, state: FSMContext, db_pool: asyncpg.Pool) -> None:
    val = _parse(message.text or "")
    if val is None or not (0 <= val <= 100):
        await message.answer("Укажи вес груза от 0 до 100 т:")
        return
    await state.update_data(cargo_weight=val)
    await _ask_cargo_height(message, state, db_pool, message.from_user.id)


async def _ask_cargo_height(
    message: Message, state: FSMContext, db_pool: asyncpg.Pool, user_id: int
) -> None:
    user = await database.get_user(db_pool, user_id)
    await state.set_state(TripFlow.cargo_height)
    kb = last_cargo_height_kb(user["last_cargo_height"]) if user and user["last_cargo_height"] else None
    await message.answer(
        "Введи <b>высоту с грузом</b> в метрах (например: 4.2).\n"
        "Если равна высоте пустого ТС — введи то же значение:",
        parse_mode="HTML",
        reply_markup=kb,
    )


# ── Cargo height ──────────────────────────────────────────────────────────────

@router.callback_query(LastCargoCD.filter(F.field == "height"), TripFlow.cargo_height)
async def use_last_height(call: CallbackQuery, state: FSMContext, db_pool: asyncpg.Pool) -> None:
    user = await database.get_user(db_pool, call.from_user.id)
    val = user["last_cargo_height"] if user else None
    if not val:
        await call.answer("Нет сохранённого значения.", show_alert=True)
        return
    await call.message.edit_reply_markup()
    await state.update_data(cargo_height=val)
    await state.set_state(TripFlow.location_from)
    await call.message.answer("📍 Откуда? Отправь геолокацию или введи адрес:")
    await call.answer()


@router.message(TripFlow.cargo_height)
async def process_cargo_height(message: Message, state: FSMContext) -> None:
    val = _parse(message.text or "")
    if val is None or not (1 <= val <= 6):
        await message.answer("Укажи высоту от 1 до 6 м:")
        return
    await state.update_data(cargo_height=val)
    await state.set_state(TripFlow.location_from)
    await message.answer("📍 Откуда? Отправь геолокацию или введи адрес:")


# ── From ──────────────────────────────────────────────────────────────────────

@router.message(TripFlow.location_from, F.location)
async def from_pin(message: Message, state: FSMContext, http_session: aiohttp.ClientSession) -> None:
    lon = message.location.longitude
    lat = message.location.latitude
    label = await ors.reverse_geocode(http_session, lon, lat)
    await state.update_data(from_lon=lon, from_lat=lat, from_name=label)
    await state.set_state(TripFlow.location_to)
    await message.answer(f"✅ Откуда: {label}\n\n📍 Куда? Отправь геолокацию или введи адрес:")


@router.message(TripFlow.location_from, F.text)
async def from_text(message: Message, state: FSMContext, http_session: aiohttp.ClientSession) -> None:
    result = await ors.geocode(http_session, message.text)
    if not result:
        await message.answer("Не могу найти этот адрес. Попробуй ещё раз или отправь геолокацию.")
        return
    lon, lat, label = result
    await state.update_data(from_lon=lon, from_lat=lat, from_name=label)
    await state.set_state(TripFlow.location_to)
    await message.answer(f"✅ Откуда: {label}\n\n📍 Куда? Отправь геолокацию или введи адрес:")


# ── To ────────────────────────────────────────────────────────────────────────

@router.message(TripFlow.location_to, F.location)
async def to_pin(message: Message, state: FSMContext, db_pool: asyncpg.Pool, http_session: aiohttp.ClientSession) -> None:
    lon = message.location.longitude
    lat = message.location.latitude
    label = await ors.reverse_geocode(http_session, lon, lat)
    await state.update_data(to_lon=lon, to_lat=lat, to_name=label)
    await _build_route(message, state, db_pool, http_session)


@router.message(TripFlow.location_to, F.text)
async def to_text(message: Message, state: FSMContext, db_pool: asyncpg.Pool, http_session: aiohttp.ClientSession) -> None:
    result = await ors.geocode(http_session, message.text)
    if not result:
        await message.answer("Не могу найти этот адрес. Попробуй ещё раз или отправь геолокацию.")
        return
    lon, lat, label = result
    await state.update_data(to_lon=lon, to_lat=lat, to_name=label)
    await _build_route(message, state, db_pool, http_session)


# ── Route calculation ─────────────────────────────────────────────────────────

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

    # Save last cargo values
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
        height=cargo_height,
        weight=total_weight,
        length=user["tractor_length"],
        width=user["vehicle_width"] or 2.55,
    )

    if isinstance(result, str):
        await message.answer(f"❌ Не удалось построить маршрут:\n{result}")
        return

    # Format warnings
    warn_text = ""
    if result.warnings:
        lines = "\n".join(f"• {w}" for w in result.warnings)
        warn_text = f"\n\n⚠️ <b>Предупреждения:</b>\n{lines}"

    text = (
        f"✅ <b>Маршрут построен!</b>\n\n"
        f"📍 <b>Откуда:</b> {data['from_name']}\n"
        f"📍 <b>Куда:</b> {data['to_name']}\n\n"
        f"📏 <b>Расстояние:</b> {result.distance_km:.1f} км\n"
        f"⏱ <b>Время:</b> {result.duration_str}\n\n"
        f"🚛 <b>Параметры ТС:</b>\n"
        f"• Масса: {total_weight} т\n"
        f"• Высота: {cargo_height} м\n"
        f"• Длина: {user['tractor_length']} м\n"
        f"• Ширина: {user['vehicle_width'] or 2.55} м"
        f"{warn_text}\n\n"
        f"❗️ <i>Дорожные знаки имеют приоритет над данными бота!</i>"
    )
    await message.answer(text, parse_mode="HTML")

    # Send GPX
    gpx_content = build_gpx(result.coordinates, name=f"{data['from_name']} → {data['to_name']}")
    gpx_file = BufferedInputFile(gpx_content.encode("utf-8"), filename="route.gpx")
    await message.answer_document(
        gpx_file,
        caption="📎 GPX-маршрут — загрузи в OsmAnd, Sygic или другой навигатор",
    )
