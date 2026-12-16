"""DB integration tests — skipped when local Postgres is unavailable."""
import os

import asyncpg
import pytest
import pytest_asyncio

TEST_DSN = os.environ.get("TEST_DATABASE_URL", "postgresql://localhost/truckbot_test")


async def _can_connect() -> bool:
    try:
        conn = await asyncpg.connect(dsn=TEST_DSN, timeout=3)
        await conn.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not pytest.importorskip("asyncpg", reason="asyncpg not installed"),
    reason="asyncpg not installed",
)


@pytest_asyncio.fixture(scope="module")
async def pool():
    if not await _can_connect():
        pytest.skip("Local Postgres not available")
    p = await asyncpg.create_pool(dsn=TEST_DSN, min_size=1, max_size=3)
    # Clean slate
    async with p.acquire() as conn:
        await conn.execute("DROP TABLE IF EXISTS users")
    yield p
    async with p.acquire() as conn:
        await conn.execute("DROP TABLE IF EXISTS users")
    await p.close()


@pytest.mark.asyncio
async def test_init_db(pool):
    from truckbot import database as db

    class _FakeCfg:
        DATABASE_URL = TEST_DSN
        DATABASE_SSL = None

    # Temporarily patch config in database module
    import truckbot.config as cfg_mod
    orig_url, orig_ssl = cfg_mod.DATABASE_URL, cfg_mod.DATABASE_SSL
    cfg_mod.DATABASE_URL = TEST_DSN
    cfg_mod.DATABASE_SSL = None
    try:
        await db.init_db(pool)
        # Table should exist
        async with pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_name = 'users'"
            )
        assert row[0] == 1
    finally:
        cfg_mod.DATABASE_URL = orig_url
        cfg_mod.DATABASE_SSL = orig_ssl


@pytest.mark.asyncio
async def test_upsert_and_get_user(pool):
    from truckbot import database as db

    await db.init_db(pool)
    await db.upsert_user(
        pool,
        telegram_id=999,
        username="testuser",
        first_name="Test",
        tractor_length=18.75,
        weight_empty=20.0,
        vehicle_height=4.0,
        vehicle_width=2.55,
    )
    user = await db.get_user(pool, 999)
    assert user is not None
    assert user["tractor_length"] == pytest.approx(18.75)
    assert user["vehicle_width"] == pytest.approx(2.55)


@pytest.mark.asyncio
async def test_update_user(pool):
    from truckbot import database as db

    await db.init_db(pool)
    await db.upsert_user(pool, telegram_id=998, tractor_length=15.0, weight_empty=18.0,
                         vehicle_height=3.8, vehicle_width=2.55)
    await db.update_user(pool, 998, last_cargo_weight=10.5, last_cargo_height=4.1)
    user = await db.get_user(pool, 998)
    assert user["last_cargo_weight"] == pytest.approx(10.5)
    assert user["last_cargo_height"] == pytest.approx(4.1)


@pytest.mark.asyncio
async def test_get_user_nonexistent(pool):
    from truckbot import database as db

    await db.init_db(pool)
    user = await db.get_user(pool, 123456789000)
    assert user is None
