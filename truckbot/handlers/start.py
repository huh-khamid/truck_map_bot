"""Handles /start, /cancel, and the one-time vehicle-setup FSM."""
from __future__ import annotations

import asyncpg
from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from truckbot import database
from truckbot.keyboards import main_menu_kb
from truckbot.states import VehicleSetup

_WIDTH_DEFAULT = 2.55


def _parse(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def setup_router(router: Router) -> None:

    @router.message(Command("cancel"))
    async def cmd_cancel(message: Message, state: FSMContext) -> None:
        if await state.get_state() is None:
            await message.answer("Нечего отменять.")
            return
        await state.clear()
        await message.answer("Отменено. /trip — маршрут, /settings — настройки.")

    @router.message(CommandStart())
    async def cmd_start(message: Message, state: FSMContext, db_pool: asyncpg.Pool) -> None:
        await state.clear()
        user = await database.get_user(db_pool, message.from_user.id)
        if user and user["tractor_length"]:
            await message.answer(
                f"С возвращением, {message.from_user.first_name}! 🚛\n\n"
                "/trip — построить маршрут\n"
                "/settings — изменить параметры ТС",
                reply_markup=main_menu_kb(),
            )
            return
        await state.set_state(VehicleSetup.length)
        await message.answer(
            f"Привет, {message.from_user.first_name}! 🚛\n\n"
            "Настроим твой грузовик один раз.\n\n"
            "Введи <b>длину тягача с прицепом</b> в метрах (например: 18.75):",
            parse_mode="HTML",
        )

    @router.message(VehicleSetup.length)
    async def setup_length(message: Message, state: FSMContext) -> None:
        val = _parse(message.text or "")
        if not val or not (5 <= val <= 30):
            await message.answer("Укажи длину от 5 до 30 м (например: 18.75):")
            return
        await state.update_data(length=val)
        await state.set_state(VehicleSetup.weight_empty)
        await message.answer(
            "Введи <b>снаряжённую массу</b> (тонн, без груза, например: 20):",
            parse_mode="HTML",
        )

    @router.message(VehicleSetup.weight_empty)
    async def setup_weight(message: Message, state: FSMContext) -> None:
        val = _parse(message.text or "")
        if not val or not (1 <= val <= 100):
            await message.answer("Укажи массу от 1 до 100 т (например: 20):")
            return
        await state.update_data(weight_empty=val)
        await state.set_state(VehicleSetup.height)
        await message.answer(
            "Введи <b>высоту транспортного средства</b> в метрах (например: 4.0):",
            parse_mode="HTML",
        )

    @router.message(VehicleSetup.height)
    async def setup_height(message: Message, state: FSMContext, db_pool: asyncpg.Pool) -> None:
        val = _parse(message.text or "")
        if not val or not (1.5 <= val <= 6):
            await message.answer("Укажи высоту от 1.5 до 6 м (например: 4.0):")
            return
        data = await state.get_data()
        await state.clear()
        await database.upsert_user(
            db_pool,
            message.from_user.id,
            username=message.from_user.username,
            first_name=message.from_user.first_name,
            tractor_length=data["length"],
            weight_empty=data["weight_empty"],
            vehicle_height=val,
            vehicle_width=_WIDTH_DEFAULT,
        )
        await message.answer(
            "✅ Параметры сохранены!\n\n"
            f"📏 Длина: {data['length']} м\n"
            f"⚖️ Масса без груза: {data['weight_empty']} т\n"
            f"📐 Высота: {val} м\n"
            f"↔️ Ширина: {_WIDTH_DEFAULT} м (стандарт)\n\n"
            "Используй /trip для построения маршрута.",
            reply_markup=main_menu_kb(),
        )
