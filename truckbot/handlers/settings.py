"""/settings — change vehicle parameters."""
from __future__ import annotations

import asyncpg
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from truckbot import database
from truckbot.keyboards import SETTINGS_BTN, SettingsCD, main_menu_kb, settings_kb
from truckbot.states import SettingsFlow

_FIELD_LABELS = {
    "length":       ("длина тягача с прицепом (м)", 5.0, 30.0),
    "weight_empty": ("снаряжённая масса без груза (т)", 1.0, 100.0),
    "height":       ("высота ТС (м)", 1.5, 6.0),
    "width":        ("ширина ТС (м)", 1.5, 4.0),
}

_DB_FIELD = {
    "length":       "tractor_length",
    "weight_empty": "weight_empty",
    "height":       "vehicle_height",
    "width":        "vehicle_width",
}


def _parse(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def setup_router(router: Router) -> None:

    @router.message(Command("settings"))
    @router.message(F.text == SETTINGS_BTN)
    async def cmd_settings(message: Message, state: FSMContext, db_pool: asyncpg.Pool) -> None:
        user = await database.get_user(db_pool, message.from_user.id)
        if not user or not user["tractor_length"]:
            await message.answer("Сначала настрой ТС через /start.")
            return
        await state.set_state(SettingsFlow.choosing)
        await message.answer(
            "⚙️ <b>Параметры ТС:</b>\n"
            f"📏 Длина: {user['tractor_length']} м\n"
            f"⚖️ Масса без груза: {user['weight_empty']} т\n"
            f"📐 Высота: {user['vehicle_height']} м\n"
            f"↔️ Ширина: {user['vehicle_width'] or 2.55} м\n\n"
            "Что изменить?",
            parse_mode="HTML",
            reply_markup=settings_kb(),
        )

    @router.callback_query(SettingsCD.filter(F.field == "cancel"), SettingsFlow.choosing)
    async def settings_cancel(call: CallbackQuery, state: FSMContext) -> None:
        await state.clear()
        await call.message.edit_reply_markup()
        await call.message.answer("Отменено.")
        await call.answer()

    @router.callback_query(SettingsCD.filter(), SettingsFlow.choosing)
    async def settings_choose(
        call: CallbackQuery, callback_data: SettingsCD, state: FSMContext
    ) -> None:
        field = callback_data.field
        if field not in _FIELD_LABELS:
            await call.answer()
            return
        label, lo, hi = _FIELD_LABELS[field]
        await state.update_data(field=field)
        await state.set_state(SettingsFlow.new_value)
        await call.message.edit_reply_markup()
        await call.message.answer(f"Введи новое значение — {label} (от {lo} до {hi}):")
        await call.answer()

    @router.message(SettingsFlow.new_value)
    async def settings_new_value(
        message: Message, state: FSMContext, db_pool: asyncpg.Pool
    ) -> None:
        data = await state.get_data()
        field: str = data.get("field", "")
        if field not in _FIELD_LABELS:
            await state.clear()
            return
        label, lo, hi = _FIELD_LABELS[field]
        val = _parse(message.text or "")
        if val is None or not (lo <= val <= hi):
            await message.answer(f"Укажи значение от {lo} до {hi}:")
            return
        db_field = _DB_FIELD[field]
        await database.update_user(db_pool, message.from_user.id, **{db_field: val})
        await state.clear()
        await message.answer(f"✅ {label.capitalize()} обновлена: {val}", reply_markup=main_menu_kb())
