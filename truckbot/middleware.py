"""Access control: only ALLOWED_IDS may use the bot."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from truckbot import config


class AllowlistMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user and user.id not in config.ALLOWED_IDS:
            uid = user.id
            if isinstance(event, Message):
                await event.answer(f"⛔ Нет доступа.\nВаш ID: <code>{uid}</code>", parse_mode="HTML")
            elif isinstance(event, CallbackQuery):
                await event.answer(f"⛔ Нет доступа. Ваш ID: {uid}", show_alert=True)
            return
        return await handler(event, data)
