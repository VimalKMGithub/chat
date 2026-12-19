"""Unit tests for agent tool execution and structured UI block output."""

import pytest

from app.agent.tools import execute_tool, run_preview_preset


class FakeAdapter:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int]] = []

    async def get_sales_summary(self, store_id, start_date, end_date, compare_previous=True, db_mode=None):
        self.calls.append(("get_sales_summary", store_id))
        return {
            "store_name": "UrbanMart Electronics",
            "currency": "INR",
            "timezone": "Asia/Kolkata",
            "total_revenue": 15499.0,
            "completed_orders": 3,
            "avg_order_value": 5166.33,
            "total_items_sold": 5,
            "pending_orders": 1,
            "cancelled_orders": 0,
            "refunded_orders": 0,
            "revenue_change_pct": 12.5,
            "orders_change_pct": 50.0,
        }

    async def get_sales_timeseries(self, store_id, granularity, start_date, end_date, db_mode=None):
        self.calls.append(("get_sales_timeseries", store_id))
        return [
            {"period_label": "2026-12-01", "completed_orders": 2, "revenue": 10000.0},
            {"period_label": "2026-12-02", "completed_orders": 1, "revenue": 5499.0},
        ]

    async def get_top_products(self, store_id, start_date, end_date, sort_by="revenue", limit=10, db_mode=None):
        self.calls.append(("get_top_products", store_id))
        return [
            {
                "product_id": 1,
                "sku": "EL-101",
                "name": "Wireless ANC Headphones",
                "category": "Audio",
                "units_sold": 4,
                "revenue": 19996.0,
                "current_stock": 34,
            }
        ]

    async def get_inventory_status(self, store_id, filter_mode="all", category=None, limit=50, db_mode=None):
        self.calls.append(("get_inventory_status", store_id))
        return [
            {
                "product_id": 7,
                "sku": "EL-107",
                "name": "Laptop Cooling Stand",
                "category": "Accessories",
                "stock_qty": 0,
                "reorder_level": 10,
                "stock_status": "out_of_stock",
            }
        ]

    async def get_orders(self, store_id, status=None, start_date=None, end_date=None, order_id=None, limit=25, db_mode=None):
        self.calls.append(("get_orders", store_id))
        return []


@pytest.mark.asyncio
async def test_this_month_preview_emits_kpi_and_chart_blocks() -> None:
    adapter = FakeAdapter()
    store_profile = {"id": 1, "name": "UrbanMart Electronics", "timezone": "Asia/Kolkata", "currency": "INR"}

    res = await run_preview_preset("this_month", store_profile, adapter)  # type: ignore[arg-type]

    assert adapter.calls == [("get_sales_summary", 1), ("get_sales_timeseries", 1)]
    assert [b["type"] for b in res.ui_blocks] == ["kpi_cards", "chart"]
    assert res.ui_blocks[0]["cards"][0]["value"] == "₹15,499.00"
    assert len(res.ui_blocks[1]["data"]) == 2


@pytest.mark.asyncio
async def test_low_stock_tool_produces_table_block() -> None:
    adapter = FakeAdapter()
    store_profile = {"id": 2, "name": "FreshBasket Groceries", "timezone": "America/New_York", "currency": "USD"}

    res = await execute_tool(
        "get_inventory_status", {"filter_mode": "low_stock"}, store_profile, adapter  # type: ignore[arg-type]
    )
    assert adapter.calls == [("get_inventory_status", 2)]
    assert res.ui_blocks[0]["type"] == "table"
    assert res.ui_blocks[0]["rows"][0]["stock_status"] == "out_of_stock"
