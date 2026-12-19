"""Unified store data adapter routing between PostgREST and direct PostgreSQL."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from app.config import Settings
from app.db.postgres_client import PostgresStoreClient
from app.db.postgrest_client import PostgRESTStoreClient

DbMode = Literal["postgrest", "postgres"]


class StoreDataAdapter:
    """Holds both data clients so requests can use PostgREST or direct PostgreSQL."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.postgres = PostgresStoreClient(settings.readonly_database_url)
        self.postgrest = PostgRESTStoreClient(settings.postgrest_url, settings.pgrest_jwt_secret)

    async def open(self) -> None:
        await self.postgres.open()
        await self.postgrest.open()

    async def close(self) -> None:
        await self.postgres.close()
        await self.postgrest.close()

    def _client(self, db_mode: DbMode | None = None) -> PostgresStoreClient | PostgRESTStoreClient:
        mode = db_mode or self.settings.db_mode
        return self.postgrest if mode == "postgrest" else self.postgres

    async def health_check(self) -> dict[str, Any]:
        status: dict[str, Any] = {"default_mode": self.settings.db_mode}
        try:
            status["postgres"] = await self.postgres.health_check()
        except Exception as exc:
            status["postgres"] = {"ok": False, "error": str(exc)}

        try:
            status["postgrest"] = await self.postgrest.health_check()
        except Exception as exc:
            status["postgrest"] = {"ok": False, "error": str(exc)}
        return status

    async def list_stores(self, db_mode: DbMode | None = None) -> list[dict[str, Any]]:
        return await self._client(db_mode).list_stores()

    async def get_store_profile(
        self, store_id: int, db_mode: DbMode | None = None
    ) -> dict[str, Any] | None:
        return await self._client(db_mode).get_store_profile(store_id)

    async def get_sales_summary(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        compare_previous: bool = True,
        db_mode: DbMode | None = None,
    ) -> dict[str, Any] | None:
        return await self._client(db_mode).get_sales_summary(
            store_id, start_date, end_date, compare_previous
        )

    async def get_sales_timeseries(
        self,
        store_id: int,
        granularity: str,
        start_date: date | None,
        end_date: date | None,
        db_mode: DbMode | None = None,
    ) -> list[dict[str, Any]]:
        return await self._client(db_mode).get_sales_timeseries(
            store_id, granularity, start_date, end_date
        )

    async def get_top_products(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        sort_by: str = "revenue",
        limit: int = 10,
        db_mode: DbMode | None = None,
    ) -> list[dict[str, Any]]:
        return await self._client(db_mode).get_top_products(
            store_id, start_date, end_date, sort_by, limit
        )

    async def get_inventory_status(
        self,
        store_id: int,
        filter_mode: str = "all",
        category: str | None = None,
        limit: int = 50,
        db_mode: DbMode | None = None,
    ) -> list[dict[str, Any]]:
        return await self._client(db_mode).get_inventory_status(
            store_id, filter_mode, category, limit
        )

    async def get_orders(
        self,
        store_id: int,
        status: str | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        order_id: int | None = None,
        limit: int = 25,
        db_mode: DbMode | None = None,
    ) -> list[dict[str, Any]]:
        return await self._client(db_mode).get_orders(
            store_id, status, start_date, end_date, order_id, limit
        )

    async def get_customer_summary(
        self,
        store_id: int,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 10,
        db_mode: DbMode | None = None,
    ) -> list[dict[str, Any]]:
        return await self._client(db_mode).get_customer_summary(
            store_id, start_date, end_date, limit
        )

    async def run_safe_sql(self, store_id: int, sql: str) -> list[dict[str, Any]]:
        if not self.settings.enable_adhoc_sql:
            raise PermissionError("Ad-hoc SQL execution is disabled by configuration.")
        return await self.postgres.run_safe_sql(store_id, sql)
