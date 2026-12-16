import asyncpg

import config

_CREATE_USERS = """
CREATE TABLE IF NOT EXISTS users (
    telegram_id      BIGINT PRIMARY KEY,
    username         TEXT,
    first_name       TEXT,
    tractor_length   REAL,
    weight_empty     REAL,
    vehicle_height   REAL,
    vehicle_width    REAL DEFAULT 2.55,
    last_cargo_weight REAL,
    last_cargo_height REAL,
    created_at       TIMESTAMPTZ DEFAULT NOW()
);
"""


async def create_pool() -> asyncpg.Pool:
    return await asyncpg.create_pool(
        dsn=config.DATABASE_URL,
        ssl=config.DATABASE_SSL,
        min_size=1,
        max_size=5,
    )


async def init_db(pool: asyncpg.Pool) -> None:
    async with pool.acquire() as conn:
        await conn.execute(_CREATE_USERS)


async def get_user(pool: asyncpg.Pool, telegram_id: int) -> asyncpg.Record | None:
    async with pool.acquire() as conn:
        return await conn.fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1", telegram_id
        )


async def upsert_user(pool: asyncpg.Pool, telegram_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(fields.keys())
    placeholders = ", ".join(f"${i + 2}" for i in range(len(fields)))
    updates = ", ".join(f"{k} = EXCLUDED.{k}" for k in fields)
    values = list(fields.values())
    async with pool.acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO users (telegram_id, {cols})
            VALUES ($1, {placeholders})
            ON CONFLICT (telegram_id) DO UPDATE SET {updates}
            """,
            telegram_id,
            *values,
        )


async def update_user(pool: asyncpg.Pool, telegram_id: int, **fields) -> None:
    if not fields:
        return
    sets = ", ".join(f"{k} = ${i + 2}" for i, k in enumerate(fields))
    values = list(fields.values())
    async with pool.acquire() as conn:
        await conn.execute(
            f"UPDATE users SET {sets} WHERE telegram_id = $1",
            telegram_id,
            *values,
        )
