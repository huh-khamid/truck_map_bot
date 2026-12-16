from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


class LastCargoCD(CallbackData, prefix="last_cargo"):
    field: str  # "weight" | "height"


class SettingsCD(CallbackData, prefix="settings"):
    field: str  # "length" | "weight_empty" | "height" | "width" | "cancel"


def last_cargo_weight_kb(value: float) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=f"Как в прошлый раз ({value} т)", callback_data=LastCargoCD(field="weight"))
    return b.as_markup()


def last_cargo_height_kb(value: float) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text=f"Как в прошлый раз ({value} м)", callback_data=LastCargoCD(field="height"))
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
