from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder


class LastCargoCD(CallbackData, prefix="last_cargo"):
    pass


class SettingsCD(CallbackData, prefix="settings"):
    field: str  # "length" | "weight_empty" | "height" | "width" | "cancel"


def last_cargo_kb(weight: float, height: float) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(
        text=f"Как в прошлый раз ({weight} т, {height} м)",
        callback_data=LastCargoCD(),
    )
    return b.as_markup()


def main_menu_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="/trip"), KeyboardButton(text="/settings")]],
        resize_keyboard=True,
        is_persistent=True,
    )


def map_kb(url: str) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🗺 Выбрать на карте", web_app=WebAppInfo(url=url))
    return b.as_markup()


def settings_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="📏 Длина", callback_data=SettingsCD(field="length"))
    b.button(text="⚖️ Масса без груза", callback_data=SettingsCD(field="weight_empty"))
    b.button(text="📐 Высота", callback_data=SettingsCD(field="height"))
    b.button(text="↔️ Ширина", callback_data=SettingsCD(field="width"))
    b.button(text="❌ Отмена", callback_data=SettingsCD(field="cancel"))
    b.adjust(2, 2, 1)
    return b.as_markup()
