"""Whitelist middleware — blocks users not in the allowed set."""
from __future__ import annotations

from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

import config


class WhitelistMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not config.WHITELIST:
            return await handler(event, data)

        user = data.get("event_from_user")
        if user and user.id not in config.WHITELIST:
            if isinstance(event, Message):
                await event.answer("⛔️ У вас нет доступа к этому боту.")
            elif isinstance(event, CallbackQuery):
                await event.answer("⛔️ Нет доступа.", show_alert=True)
            return
        return await handler(event, data)
