"""Async PostgreSQL helpers.

Pool is lazy (min_size=0) so Neon connections are opened on demand.
All public functions retry on transient connection errors to handle Neon cold-starts.
"""
from __future__ import annotations

import asyncio
import logging

import asyncpg

from truckbot import config

logger = logging.getLogger(__name__)

_CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id       BIGINT PRIMARY KEY,
    username          TEXT,
    first_name        TEXT,
    tractor_length    REAL,
    weight_empty      REAL,
    vehicle_height    REAL,
    vehicle_width     REAL DEFAULT 2.55,
    last_cargo_weight REAL,
    last_cargo_height REAL,
    created_at        TIMESTAMPTZ DEFAULT NOW()
);
"""

# Errors that indicate Neon is waking up or the pool is saturated
_WAKE_ERRORS = (
    OSError,
    asyncio.TimeoutError,
    asyncpg.CannotConnectNowError,
    asyncpg.TooManyConnectionsError,
    asyncpg.ConnectionDoesNotExistError,
    asyncpg.PostgresConnectionError,
)


async def create_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=config.DATABASE_URL,
        ssl=config.DATABASE_SSL,
        min_size=0,
        max_size=5,
        max_inactive_connection_lifetime=300,
    )


async def _run(pool: asyncpg.Pool, coro_fn):
    """Execute coro_fn(conn) with retry on Neon wake-up errors."""
    for attempt in range(6):
        try:
            async with pool.acquire(timeout=15) as conn:
                return await coro_fn(conn)
        except _WAKE_ERRORS as exc:
            if attempt == 5:
                raise
            delay = min(2 ** attempt, 30)
            logger.warning("DB not ready (%s), retry %d in %ds", exc, attempt + 1, delay)
            await asyncio.sleep(delay)


async def init_db(pool: asyncpg.Pool) -> None:
    async def _init(conn):
        await conn.execute(_CREATE_USERS)
    await _run(pool, _init)


async def get_user(pool: asyncpg.Pool, telegram_id: int) -> asyncpg.Record | None:
    async def _get(conn):
        return await conn.fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1", telegram_id
        )
    return await _run(pool, _get)


async def upsert_user(pool: asyncpg.Pool, telegram_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(fields.keys())
    placeholders = ", ".join(f"${i + 2}" for i in range(len(fields)))
    updates = ", ".join(f"{k} = EXCLUDED.{k}" for k in fields)
    values = list(fields.values())

    async def _upsert(conn):
        await conn.execute(
            f"""
            INSERT INTO users (telegram_id, {cols})
            VALUES ($1, {placeholders})
            ON CONFLICT (telegram_id) DO UPDATE SET {updates}
            """,
            telegram_id,
            *values,
        )
    await _run(pool, _upsert)


async def update_user(pool: asyncpg.Pool, telegram_id: int, **fields) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
    values = list(fields.values())

    async def _update(conn):
        await conn.execute(
            f"UPDATE users SET {sets} WHERE telegram_id = $1",
            telegram_id,
            *values,
        )
    await _run(pool, _update)
