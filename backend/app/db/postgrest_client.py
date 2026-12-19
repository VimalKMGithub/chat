"""PostgREST HTTP client using store-scoped HS256 JWTs for RLS isolation."""

from __future__ import annotations

import time
from datetime import date
from typing import Any

import httpx
import jwt

from app.db.serializers import normalize_rows


class PostgRESTStoreClient:
    """Executes store-scoped RPC and view queries over PostgREST."""

    def __init__(self, base_url: str, jwt_secret: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._jwt_secret = jwt_secret
        self._client: httpx.AsyncClient | None = None

    async def open(self) -> None:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self._base_url, timeout=10.0)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def mint_store_jwt(self, store_id: int, ttl_seconds: int = 120) -> str:
        now = int(time.time())
        payload = {
            "role": "store_user",
            "store_id": store_id,
            "iat": now,
            "exp": now + ttl_seconds,
        }
        return jwt.encode(payload, self._jwt_secret, algorithm="HS256")

    async def _rpc(
        self,
        fn_name: str,
        store_id: int | None,
        payload: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        if self._client is None:
            await self.open()
        assert self._client is not None

        headers: dict[str, str] = {"Content-Type": "application/json"}
        if store_id is not None:
            headers["Authorization"] = f"Bearer {self.mint_store_jwt(store_id)}"

        resp = await self._client.post(f"/rpc/{fn_name}", json=payload or {}, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            return normalize_rows(data)
        if isinstance(data, dict):
            return normalize_rows([data])
        return []

    async def _get_view(
        self,
        view_name: str,
        store_id: int,
        params: dict[str, str] | None = None,
    ) -> list[dict[str, Any]]:
        if self._client is None:
            await self.open()
        assert self._client is not None

        headers = {"Authorization": f"Bearer {self.mint_store_jwt(store_id)}"}
        resp = await self._client.get(f"/{view_name}", params=params or {}, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        return normalize_rows(data) if isinstance(data, list) else []

    async def health_check(self) -> dict[str, Any]:
        if self._client is None:
            await self.open()
        assert self._client is not None
        resp = await self._client.get("/rpc/list_stores")
        resp.raise_for_status()
        return {"ok": True, "stores_count": len(resp.json())}

    async def list_stores(self) -> list[dict[str, Any]]:
        return await self._rpc("list_stores", None)

    async def get_store_profile(self, store_id: int) -> dict[str, Any] | None:
        rows = await self._get_view("v_store_profile", store_id, {"limit": "1"})
        return rows[0] if rows else None

    async def get_sales_summary(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        compare_previous: bool = True,
    ) -> dict[str, Any] | None:
        rows = await self._rpc(
            "rpc_sales_summary",
            store_id,
            {
                "p_start_date": start_date.isoformat() if start_date else None,
                "p_end_date": end_date.isoformat() if end_date else None,
                "p_compare_previous": compare_previous,
            },
        )
        return rows[0] if rows else None

    async def get_sales_timeseries(
        self,
        store_id: int,
        granularity: str,
        start_date: date | None,
        end_date: date | None,
    ) -> list[dict[str, Any]]:
        return await self._rpc(
            "rpc_sales_timeseries",
            store_id,
            {
                "p_granularity": granularity,
                "p_start_date": start_date.isoformat() if start_date else None,
                "p_end_date": end_date.isoformat() if end_date else None,
            },
        )

    async def get_top_products(
        self,
        store_id: int,
        start_date: date | None,
        end_date: date | None,
        sort_by: str = "revenue",
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        return await self._rpc(
            "rpc_top_products",
            store_id,
            {
                "p_start_date": start_date.isoformat() if start_date else None,
                "p_end_date": end_date.isoformat() if end_date else None,
                "p_sort_by": sort_by,
                "p_limit": limit,
            },
        )

    async def get_inventory_status(
        self,
        store_id: int,
        filter_mode: str = "all",
        category: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return await self._rpc(
            "rpc_inventory_status",
            store_id,
            {
                "p_filter": filter_mode,
                "p_category": category,
                "p_limit": limit,
            },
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
        return await self._rpc(
            "rpc_orders",
            store_id,
            {
                "p_status": status,
                "p_start_date": start_date.isoformat() if start_date else None,
                "p_end_date": end_date.isoformat() if end_date else None,
                "p_order_id": order_id,
                "p_limit": limit,
            },
        )

    async def get_customer_summary(
        self,
        store_id: int,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        return await self._rpc(
            "rpc_customer_summary",
            store_id,
            {
                "p_start_date": start_date.isoformat() if start_date else None,
                "p_end_date": end_date.isoformat() if end_date else None,
                "p_limit": limit,
            },
        )
