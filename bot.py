"""Entry point: webhook server + aiogram dispatcher."""
import asyncio
import logging

import aiohttp
import asyncpg
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

import config
import database
from handlers import start, trip, settings as settings_handler
from middleware import WhitelistMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

bot = Bot(
    token=config.BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())

# Middleware
dp.message.middleware(WhitelistMiddleware())
dp.callback_query.middleware(WhitelistMiddleware())

# Routers
dp.include_router(start.router)
dp.include_router(trip.router)
dp.include_router(settings_handler.router)


# ── Lifecycle ──────────────────────────────────────────────────────────────────

@dp.startup()
async def on_startup(bot: Bot) -> None:
    pool: asyncpg.Pool = await database.create_pool()
    await database.init_db(pool)
    dp["db_pool"] = pool

    session = aiohttp.ClientSession()
    dp["http_session"] = session

    if config.WEBHOOK_HOST:
        await bot.set_webhook(
            url=config.WEBHOOK_URL,
            secret_token=config.WEBHOOK_SECRET or None,
            drop_pending_updates=True,
        )
        logger.info("Webhook set: %s", config.WEBHOOK_URL)
    else:
        logger.warning("WEBHOOK_HOST not set — webhook NOT registered with Telegram")


@dp.shutdown()
async def on_shutdown(bot: Bot) -> None:
    pool: asyncpg.Pool | None = dp.get("db_pool")
    if pool:
        await pool.close()

    session: aiohttp.ClientSession | None = dp.get("http_session")
    if session and not session.closed:
        await session.close()

    if config.WEBHOOK_HOST:
        await bot.delete_webhook()


# ── aiohttp app ────────────────────────────────────────────────────────────────

async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK", content_type="text/plain")


def build_app() -> web.Application:
    app = web.Application()
    app.router.add_get("/health", health_handler)

    webhook_handler = SimpleRequestHandler(
        dispatcher=dp,
        bot=bot,
        secret_token=config.WEBHOOK_SECRET or None,
    )
    webhook_handler.register(app, path=config.WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    return app


if __name__ == "__main__":
    web.run_app(build_app(), host="0.0.0.0", port=config.PORT)
