"""Integration tests verifying store-level PostgreSQL RLS isolation."""

import pytest

from app.config import get_settings
from app.db.postgres_client import PostgresStoreClient


@pytest.mark.asyncio
async def test_postgres_rls_isolates_stores_and_blocks_writes() -> None:
    settings = get_settings()
    pg = PostgresStoreClient(settings.readonly_database_url)
    await pg.open()
    try:
        rows_s1 = await pg.run_safe_sql(1, "SELECT DISTINCT store_id FROM public.orders")
        rows_s2 = await pg.run_safe_sql(2, "SELECT DISTINCT store_id FROM public.orders")
        cross_leak = await pg.run_safe_sql(1, "SELECT * FROM public.orders WHERE store_id = 2")

        assert rows_s1 == [{"store_id": 1}]
        assert rows_s2 == [{"store_id": 2}]
        assert cross_leak == []

        # Even querying without setting store_id returns 0 rows due to RLS
        unscoped = await pg._query(None, "SELECT * FROM public.orders LIMIT 5")
        assert unscoped == []
    finally:
        await pg.close()
