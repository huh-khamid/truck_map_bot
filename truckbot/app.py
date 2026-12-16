"""aiohttp + aiogram webhook application."""
from __future__ import annotations

import logging
import pathlib
from typing import Callable

import aiohttp
import asyncpg
from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from aiogram.types import MenuButtonWebApp, WebAppInfo

from truckbot import api as truckbot_api
from truckbot import config, database
from truckbot.handlers import settings as settings_handler
from truckbot.handlers import start, trip, webapp as webapp_handler
from truckbot.middleware import AllowlistMiddleware

_WEBAPP_DIR = pathlib.Path(__file__).parent.parent / "webapp"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def create_bot() -> Bot:
    return Bot(
        token=config.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(AllowlistMiddleware())
    dp.callback_query.middleware(AllowlistMiddleware())

    # Create fresh Router instances so the dispatcher can be created multiple
    # times in tests (aiogram 3 Router can only belong to one parent).
    r_webapp = Router()
    webapp_handler.setup_router(r_webapp)

    r_start = Router()
    start.setup_router(r_start)

    r_trip = Router()
    trip.setup_router(r_trip)

    r_settings = Router()
    settings_handler.setup_router(r_settings)

    # webapp router first so web_app_data is handled before FSM text handlers
    dp.include_router(r_webapp)
    dp.include_router(r_start)
    dp.include_router(r_trip)
    dp.include_router(r_settings)
    return dp


# ── Lifecycle ─────────────────────────────────────────────────────────────────

async def _on_startup(bot: Bot, dp: Dispatcher) -> None:
    import asyncio as _asyncio

    pool: asyncpg.Pool = await database.create_pool()
    dp["db_pool"] = pool

    # Run init_db in the background so the server starts responding
    # immediately.  Neon cold-start can take 1-2 min; health check must
    # succeed before that.  The table already exists after first deploy.
    async def _bg_init() -> None:
        try:
            await database.init_db(pool)
            logger.info("DB initialised")
        except Exception:
            logger.exception("DB init failed — continuing anyway")

    _asyncio.create_task(_bg_init())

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
        logger.warning("WEBHOOK_HOST not set — running without registered webhook")

    if config.WEBAPP_APP_URL:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="📱 Открыть",
                web_app=WebAppInfo(url=config.WEBAPP_APP_URL),
            )
        )
        logger.info("Menu button set: %s", config.WEBAPP_APP_URL)


async def _on_shutdown(dp: Dispatcher) -> None:
    pool: asyncpg.Pool | None = dp.get("db_pool")
    if pool:
        await pool.close()

    session: aiohttp.ClientSession | None = dp.get("http_session")
    if session and not session.closed:
        await session.close()

    # Intentionally NOT deleting the webhook so Render's keep-alive requests
    # don't unregister it on each free-tier instance sleep.


# ── Webhook secret middleware (returns 401, not 403) ─────────────────────────

@web.middleware
async def _webhook_auth(request: web.Request, handler: Callable) -> web.Response:
    if (
        config.WEBHOOK_SECRET
        and request.path == config.WEBHOOK_PATH
        and request.method == "POST"
    ):
        token = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if token != config.WEBHOOK_SECRET:
            return web.Response(status=401, text="Unauthorized")
    return await handler(request)


# ── Health ─────────────────────────────────────────────────────────────────────

async def _health(request: web.Request) -> web.Response:
    return web.Response(text="OK", content_type="text/plain")


# ── App builder ───────────────────────────────────────────────────────────────

def build_app(bot: Bot | None = None, dp: Dispatcher | None = None) -> web.Application:
    if bot is None:
        bot = create_bot()
    if dp is None:
        dp = create_dispatcher()

    async def _startup(**_kw: object) -> None:
        await _on_startup(bot, dp)
        # Also expose pool/session on the aiohttp app for REST API handlers
        app["db_pool"]    = dp["db_pool"]
        app["http_session"] = dp["http_session"]

    async def _shutdown(**_kw: object) -> None:
        await _on_shutdown(dp)

    dp.startup.register(_startup)
    dp.shutdown.register(_shutdown)

    def _serve(name: str):
        async def _h(request: web.Request) -> web.Response:
            return web.FileResponse(_WEBAPP_DIR / name)
        return _h

    app = web.Application(middlewares=[_webhook_auth])
    truckbot_api.setup_routes(app)
    app.router.add_get("/health", _health)
    app.router.add_get("/webapp/map.html", _serve("map.html"))
    app.router.add_get("/webapp/app.html", _serve("app.html"))
    # aiohttp automatically handles HEAD for registered GET routes

    # secret_token=None because _webhook_auth middleware already enforced it
    handler = SimpleRequestHandler(dispatcher=dp, bot=bot, secret_token=None)
    handler.register(app, path=config.WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    return app
