"""Direct read-only PostgreSQL client enforcing RLS and statement timeouts."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app.db.serializers import normalize_rows
from app.db.sql_guard import validate_and_clamp_select


class PostgresStoreClient:
    """Executes store-scoped read-only queries against PostgreSQL."""

    def __init__(self, readonly_dsn: str) -> None:
        self._dsn = readonly_dsn
        self._pool: ConnectionPool | None = None

    def _ensure_pool(self) -> ConnectionPool:
        if self._pool is None:
            self._pool = ConnectionPool(
                conninfo=self._dsn,
                min_size=1,
                max_size=10,
                open=True,
                kwargs={"row_factory": dict_row},
            )
        return self._pool

    async def open(self) -> None:
        await asyncio.to_thread(self._ensure_pool)

    async def close(self) -> None:
        if self._pool is not None:
            pool = self._pool
            self._pool = None
            await asyncio.to_thread(pool.close)

    def _query_sync(
        self,
        store_id: int | None,
        sql: str,
        params: tuple[Any, ...] = (),
    ) -> list[dict[str, Any]]:
        pool = self._ensure_pool()
        with pool.connection() as conn:
            with conn.transaction():
                conn.execute("SET TRANSACTION READ ONLY")
                conn.execute("SET LOCAL statement_timeout = '3000ms'")
                if store_id is not None:
                    conn.execute(
                        "SELECT set_config('app.current_store_id', %s, true)",
                        (str(store_id),),
                    )
                with conn.cursor() as cur:
                    cur.execute(sql, params)
                    rows = cur.fetchall()
        return normalize_rows(list(rows))

    async def _query(
        self,
        store_id: int | None,
        sql: str,
        params: tuple[Any, ...] = (),
    ) -> list[dict[str, Any]]:
        # Runs sync psycopg pool via worker thread so Windows ProactorEventLoop works reliably.
        return await asyncio.to_thread(self._query_sync, store_id, sql, params)

    async def health_check(self) -> dict[str, Any]:
        rows = await self._query(None, "SELECT 1 AS ok")
        return {"ok": bool(rows and rows[0].get("ok") == 1)}

    async def list_stores(self) -> list[dict[str, Any]]:
        return await self._query(None, "SELECT id, name, timezone, currency FROM api.list_stores()")

    async def get_store_profile(self, store_id: int) -> dict[str, Any] | None:
        rows = await self._query(
            store_id,
            "SELECT id, name, timezone, currency, created_at FROM api.v_store_profile LIMIT 1",
        )
        return rows[0] if rows else None

    async def get_sales_summary(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        compare_previous: bool = True,
    ) -> dict[str, Any] | None:
        rows = await self._query(
            store_id,
            "SELECT * FROM api.rpc_sales_summary(%s, %s, %s)",
            (start_date, end_date, compare_previous),
        )
        return rows[0] if rows else None

    async def get_sales_timeseries(
        self,
        store_id: int,
        granularity: str,
        start_date: date | None,
        end_date: date | None,
    ) -> list[dict[str, Any]]:
        return await self._query(
            store_id,
            "SELECT * FROM api.rpc_sales_timeseries(%s, %s, %s)",
            (granularity, start_date, end_date),
        )

    async def get_top_products(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        sort_by: str = "revenue",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        return await self._query(
            store_id,
            "SELECT * FROM api.rpc_top_products(%s, %s, %s, %s)",
            (start_date, end_date, sort_by, limit),
        )

    async def get_inventory_status(
        self,
        store_id: int,
        filter_mode: str = "all",
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return await self._query(
            store_id,
            "SELECT * FROM api.rpc_inventory_status(%s, %s, %s)",
            (filter_mode, category, limit),
        )

    async def get_orders(
        self,
        store_id: int,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        order_id: int | None = None,
        limit: int = 25,
    ) -> list[dict[str, Any]]:
        return await self._query(
            store_id,
            "SELECT * FROM api.rpc_orders(%s, %s, %s, %s, %s)",
            (status, start_date, end_date, order_id, limit),
        )

    async def get_customer_summary(
        self,
        store_id: int,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        return await self._query(
            store_id,
            "SELECT * FROM api.rpc_customer_summary(%s, %s, %s)",
            (start_date, end_date, limit),
        )

    async def run_safe_sql(self, store_id: int, sql: str) -> list[dict[str, Any]]:
        safe_sql = validate_and_clamp_select(sql)
        return await self._query(store_id, safe_sql)
