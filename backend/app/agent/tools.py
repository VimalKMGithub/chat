"""Tool catalog, execution handlers, and structured UI block builders."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.agent.date_resolver import resolve_period
from app.db.adapter import DbMode, StoreDataAdapter


def format_currency(amount: float | int | None, currency: str) -> str:
    val = float(amount or 0.0)
    symbol = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get(currency.upper(), f"{currency} ")
    return f"{symbol}{val:,.2f}"


@dataclass
class ToolExecutionResult:
    data: dict[str, Any]
    ui_blocks: list[dict[str, Any]]
    summary_text: str


TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "get_sales_summary",
        "description": (
            "Get store revenue, completed orders, average order value, items sold, "
            "pending/cancelled/refunded counts, and period-over-period comparison."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "period": {
                    "type": "string",
                    "description": (
                        "Preset period: today, yesterday, this_week, last_week, this_month, "
                        "last_month, this_year, last_year, last_7_days, last_30_days, last_90_days, all_time."
                    ),
                },
                "start_date": {
                    "type": "string",
                    "description": "Optional explicit start date (YYYY-MM-DD or YYYY-MM).",
                },
                "end_date": {
                    "type": "string",
                    "description": "Optional explicit end date (YYYY-MM-DD or YYYY-MM).",
                },
                "compare_previous": {
                    "type": "boolean",
                    "description": "Compare against previous equal-length period (default true).",
                },
            },
        },
    },
    {
        "name": "get_sales_timeseries",
        "description": (
            "Get gap-filled revenue and order counts grouped by day, week, month, or year "
            "for charts and trend breakdowns."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "granularity": {
                    "type": "string",
                    "enum": ["day", "week", "month", "year"],
                    "description": "Bucket granularity: day, week, month, or year.",
                },
                "period": {
                    "type": "string",
                    "description": (
                        "Preset period (e.g., today, last_7_days, this_month, last_month, "
                        "last_30_days, this_year, all_time)."
                    ),
                },
                "start_date": {"type": "string", "description": "Optional YYYY-MM-DD or YYYY-MM."},
                "end_date": {"type": "string", "description": "Optional YYYY-MM-DD or YYYY-MM."},
            },
            "required": ["granularity"],
        },
    },
    {
        "name": "get_top_products",
        "description": "Get top selling products ranked by revenue or units sold for a period.",
        "parameters": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "description": "Preset period or all_time."},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "sort_by": {"type": "string", "enum": ["revenue", "units"]},
                "limit": {"type": "integer", "description": "Max products to return (1-50)."},
            },
        },
    },
    {
        "name": "get_inventory_status",
        "description": "Check product inventory levels, low-stock alerts, and out-of-stock SKUs.",
        "parameters": {
            "type": "object",
            "properties": {
                "filter_mode": {
                    "type": "string",
                    "enum": ["all", "low_stock", "out_of_stock"],
                    "description": "Filter by all, low_stock (<= reorder_level), or out_of_stock.",
                },
                "category": {"type": "string", "description": "Optional product category filter."},
                "limit": {"type": "integer", "description": "Max rows (default 50)."},
            },
        },
    },
    {
        "name": "get_orders",
        "description": "List or inspect individual orders filtered by status, date range, or order ID.",
        "parameters": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["completed", "pending", "cancelled", "refunded"],
                },
                "period": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "order_id": {"type": "integer"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "get_customer_summary",
        "description": "Get top customers by spend and order frequency for a date range or all time.",
        "parameters": {
            "type": "object",
            "properties": {
                "period": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "run_safe_sql",
        "description": (
            "Fallback read-only PostgreSQL SELECT query (max 100 rows, store RLS enforced) "
            "when parameterized tools cannot answer an ad-hoc analytical question."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "sql": {
                    "type": "string",
                    "description": "Single read-only PostgreSQL SELECT statement.",
                }
            },
            "required": ["sql"],
        },
    },
]


def get_enabled_tool_schemas(enable_adhoc_sql: bool) -> list[dict[str, Any]]:
    if enable_adhoc_sql:
        return TOOL_SCHEMAS
    return [t for t in TOOL_SCHEMAS if t["name"] != "run_safe_sql"]


async def execute_tool(
    name: str,
    args: dict[str, Any],
    store_profile: dict[str, Any],
    adapter: StoreDataAdapter,
    db_mode: DbMode | None = None,
) -> ToolExecutionResult:
    store_id = int(store_profile["id"])
    tz = str(store_profile.get("timezone") or "UTC")
    currency = str(store_profile.get("currency") or "USD")
    store_name = str(store_profile.get("name") or f"Store {store_id}")

    if name == "get_sales_summary":
        resolved = resolve_period(
            args.get("period"), args.get("start_date"), args.get("end_date"), tz
        )
        compare = bool(args.get("compare_previous", True))
        row = await adapter.get_sales_summary(
            store_id, resolved.start_date, resolved.end_date, compare, db_mode=db_mode
        )
        if not row:
            return ToolExecutionResult(
                data={"period": resolved.label, "summary": None},
                ui_blocks=[],
                summary_text=f"No sales data found for {store_name} ({resolved.label}).",
            )

        rev = float(row.get("total_revenue") or 0)
        orders_cnt = int(row.get("completed_orders") or 0)
        aov = float(row.get("avg_order_value") or 0)
        items_sold = int(row.get("total_items_sold") or 0)
        rev_chg = row.get("revenue_change_pct")
        ord_chg = row.get("orders_change_pct")

        ui_blocks = [
            {
                "type": "kpi_cards",
                "title": f"{store_name} — {resolved.label}",
                "cards": [
                    {
                        "label": "Completed Revenue",
                        "value": format_currency(rev, currency),
                        "changePercent": rev_chg,
                    },
                    {
                        "label": "Completed Orders",
                        "value": f"{orders_cnt:,}",
                        "changePercent": ord_chg,
                    },
                    {
                        "label": "Avg Order Value",
                        "value": format_currency(aov, currency),
                        "changePercent": None,
                    },
                    {
                        "label": "Items Sold",
                        "value": f"{items_sold:,}",
                        "subtitle": (
                            f"Pending: {row.get('pending_orders', 0)} · "
                            f"Cancelled: {row.get('cancelled_orders', 0)} · "
                            f"Refunded: {row.get('refunded_orders', 0)}"
                        ),
                    },
                ],
            }
        ]
        summary_text = (
            f"**{store_name}** ({resolved.label}, `{tz}`): "
            f"**{format_currency(rev, currency)}** across **{orders_cnt}** completed orders "
            f"(AOV {format_currency(aov, currency)}, {items_sold} items sold)."
        )
        return ToolExecutionResult(
            data={"period": resolved.label, "timezone": tz, "currency": currency, "summary": row},
            ui_blocks=ui_blocks,
            summary_text=summary_text,
        )

    if name == "get_sales_timeseries":
        granularity = str(args.get("granularity") or "day").lower()
        default_period = "this_year" if granularity == "month" else "this_month"
        resolved = resolve_period(
            args.get("period") or (None if (args.get("start_date") or args.get("end_date")) else default_period),
            args.get("start_date"),
            args.get("end_date"),
            tz,
        )
        rows = await adapter.get_sales_timeseries(
            store_id, granularity, resolved.start_date, resolved.end_date, db_mode=db_mode
        )
        granularity_label = {
            "day": "Daily",
            "week": "Weekly",
            "month": "Monthly",
            "year": "Yearly",
        }.get(granularity, f"{granularity.capitalize()}ly")
        ui_blocks = [
            {
                "type": "chart",
                "title": f"{granularity_label} Sales Trend — {resolved.label}",
                "chartType": "bar" if len(rows) <= 31 else "line",
                "xKey": "period_label",
                "currency": currency,
                "series": [
                    {"key": "revenue", "label": f"Revenue ({currency})"},
                    {"key": "completed_orders", "label": "Orders"},
                ],
                "data": rows,
            }
        ]
        total_rev = sum(float(r.get("revenue") or 0) for r in rows)
        total_ord = sum(int(r.get("completed_orders") or 0) for r in rows)
        return ToolExecutionResult(
            data={
                "granularity": granularity,
                "period": resolved.label,
                "currency": currency,
                "rows": rows,
            },
            ui_blocks=ui_blocks,
            summary_text=(
                f"{granularity_label} breakdown for **{resolved.label}**: "
                f"**{len(rows)}** buckets totaling **{format_currency(total_rev, currency)}** "
                f"and **{total_ord}** completed orders."
            ),
        )

    if name == "get_top_products":
        resolved = resolve_period(
            args.get("period") or "all_time", args.get("start_date"), args.get("end_date"), tz
        )
        sort_by = str(args.get("sort_by") or "revenue")
        limit = int(args.get("limit") or 10)
        rows = await adapter.get_top_products(
            store_id, resolved.start_date, resolved.end_date, sort_by, limit, db_mode=db_mode
        )
        ui_blocks = [
            {
                "type": "table",
                "title": f"Top Products by {sort_by.capitalize()} — {resolved.label}",
                "columns": [
                    {"key": "sku", "label": "SKU"},
                    {"key": "name", "label": "Product"},
                    {"key": "category", "label": "Category"},
                    {"key": "units_sold", "label": "Units Sold", "align": "right"},
                    {"key": "revenue", "label": f"Revenue ({currency})", "align": "right", "format": "currency"},
                    {"key": "current_stock", "label": "Stock", "align": "right"},
                ],
                "currency": currency,
                "rows": rows,
            }
        ]
        return ToolExecutionResult(
            data={"period": resolved.label, "sort_by": sort_by, "currency": currency, "rows": rows},
            ui_blocks=ui_blocks,
            summary_text=f"Found **{len(rows)}** top products for **{resolved.label}**.",
        )

    if name == "get_inventory_status":
        filter_mode = str(args.get("filter_mode") or "all")
        category = args.get("category")
        limit = int(args.get("limit") or 50)
        rows = await adapter.get_inventory_status(
            store_id, filter_mode, category, limit, db_mode=db_mode
        )
        title_map = {
            "all": "All Active Product Inventory",
            "low_stock": "Low Stock & Out-of-Stock Alerts",
            "out_of_stock": "Out-of-Stock Products",
        }
        ui_blocks = [
            {
                "type": "table",
                "title": title_map.get(filter_mode, "Inventory Status"),
                "columns": [
                    {"key": "sku", "label": "SKU"},
                    {"key": "name", "label": "Product"},
                    {"key": "category", "label": "Category"},
                    {"key": "stock_qty", "label": "Stock Qty", "align": "right"},
                    {"key": "reorder_level", "label": "Reorder At", "align": "right"},
                    {"key": "stock_status", "label": "Status"},
                ],
                "currency": currency,
                "rows": rows,
            }
        ]
        return ToolExecutionResult(
            data={"filter_mode": filter_mode, "count": len(rows), "rows": rows},
            ui_blocks=ui_blocks,
            summary_text=f"Found **{len(rows)}** products matching `{filter_mode}`.",
        )

    if name == "get_orders":
        resolved = resolve_period(
            args.get("period") or "all_time", args.get("start_date"), args.get("end_date"), tz
        )
        status = args.get("status")
        order_id = args.get("order_id")
        limit = int(args.get("limit") or 25)
        rows = await adapter.get_orders(
            store_id,
            status=status,
            start_date=resolved.start_date,
            end_date=resolved.end_date,
            order_id=int(order_id) if order_id is not None else None,
            limit=limit,
            db_mode=db_mode,
        )
        ui_blocks = [
            {
                "type": "table",
                "title": f"Orders ({status or 'All statuses'}) — {resolved.label}",
                "columns": [
                    {"key": "order_number", "label": "Order #"},
                    {"key": "order_date_local", "label": "Date"},
                    {"key": "customer_name", "label": "Customer"},
                    {"key": "status", "label": "Status"},
                    {"key": "item_count", "label": "Items", "align": "right"},
                    {"key": "total", "label": f"Total ({currency})", "align": "right", "format": "currency"},
                ],
                "currency": currency,
                "rows": rows,
            }
        ]
        return ToolExecutionResult(
            data={"period": resolved.label, "status": status, "count": len(rows), "rows": rows},
            ui_blocks=ui_blocks,
            summary_text=f"Retrieved **{len(rows)}** orders for **{resolved.label}**.",
        )

    if name == "get_customer_summary":
        resolved = resolve_period(
            args.get("period") or "all_time", args.get("start_date"), args.get("end_date"), tz
        )
        limit = int(args.get("limit") or 10)
        rows = await adapter.get_customer_summary(
            store_id, resolved.start_date, resolved.end_date, limit, db_mode=db_mode
        )
        ui_blocks = [
            {
                "type": "table",
                "title": f"Top Customers — {resolved.label}",
                "columns": [
                    {"key": "customer_name", "label": "Customer"},
                    {"key": "segment", "label": "Segment"},
                    {"key": "completed_orders", "label": "Orders", "align": "right"},
                    {"key": "total_spent", "label": f"Total Spent ({currency})", "align": "right", "format": "currency"},
                    {"key": "last_order_date", "label": "Last Order"},
                ],
                "currency": currency,
                "rows": rows,
            }
        ]
        return ToolExecutionResult(
            data={"period": resolved.label, "count": len(rows), "rows": rows},
            ui_blocks=ui_blocks,
            summary_text=f"Retrieved top **{len(rows)}** customers for **{resolved.label}**.",
        )

    if name == "run_safe_sql":
        sql = str(args.get("sql") or "")
        rows = await adapter.run_safe_sql(store_id, sql)
        columns = [{"key": col, "label": col} for col in (rows[0].keys() if rows else [])]
        ui_blocks = (
            [
                {
                    "type": "table",
                    "title": "Custom Query Results",
                    "columns": columns,
                    "currency": currency,
                    "rows": rows,
                }
            ]
            if rows
            else []
        )
        return ToolExecutionResult(
            data={"row_count": len(rows), "rows": rows},
            ui_blocks=ui_blocks,
            summary_text=f"Custom read-only query returned **{len(rows)}** rows.",
        )

    raise ValueError(f"Unknown tool: {name}")


async def run_preview_preset(
    preset: str,
    store_profile: dict[str, Any],
    adapter: StoreDataAdapter,
    db_mode: DbMode | None = None,
) -> ToolExecutionResult:
    """Direct non-LLM preview presets so users can verify DB & PostgREST data before adding an API key."""
    key = preset.strip().lower()
    if key == "today":
        sum_res = await execute_tool(
            "get_sales_summary", {"period": "today"}, store_profile, adapter, db_mode
        )
        ord_res = await execute_tool(
            "get_orders", {"period": "today", "limit": 20}, store_profile, adapter, db_mode
        )
        return ToolExecutionResult(
            data={"summary": sum_res.data, "orders": ord_res.data},
            ui_blocks=sum_res.ui_blocks + ord_res.ui_blocks,
            summary_text=f"{sum_res.summary_text} {ord_res.summary_text}",
        )

    if key == "this_month":
        sum_res = await execute_tool(
            "get_sales_summary", {"period": "this_month"}, store_profile, adapter, db_mode
        )
        ts_res = await execute_tool(
            "get_sales_timeseries",
            {"granularity": "day", "period": "this_month"},
            store_profile,
            adapter,
            db_mode,
        )
        return ToolExecutionResult(
            data={"summary": sum_res.data, "timeseries": ts_res.data},
            ui_blocks=sum_res.ui_blocks + ts_res.ui_blocks,
            summary_text=f"{sum_res.summary_text} {ts_res.summary_text}",
        )

    if key == "last_month":
        sum_res = await execute_tool(
            "get_sales_summary", {"period": "last_month"}, store_profile, adapter, db_mode
        )
        ts_res = await execute_tool(
            "get_sales_timeseries",
            {"granularity": "day", "period": "last_month"},
            store_profile,
            adapter,
            db_mode,
        )
        return ToolExecutionResult(
            data={"summary": sum_res.data, "timeseries": ts_res.data},
            ui_blocks=sum_res.ui_blocks + ts_res.ui_blocks,
            summary_text=f"{sum_res.summary_text} {ts_res.summary_text}",
        )

    if key in ("all_time", "monthly_trend"):
        sum_res = await execute_tool(
            "get_sales_summary",
            {"period": "all_time", "compare_previous": False},
            store_profile,
            adapter,
            db_mode,
        )
        ts_res = await execute_tool(
            "get_sales_timeseries",
            {"granularity": "month", "period": "all_time"},
            store_profile,
            adapter,
            db_mode,
        )
        prod_res = await execute_tool(
            "get_top_products",
            {"period": "all_time", "limit": 8},
            store_profile,
            adapter,
            db_mode,
        )
        return ToolExecutionResult(
            data={"summary": sum_res.data, "timeseries": ts_res.data, "products": prod_res.data},
            ui_blocks=sum_res.ui_blocks + ts_res.ui_blocks + prod_res.ui_blocks,
            summary_text=f"{sum_res.summary_text} {ts_res.summary_text}",
        )

    if key == "low_stock":
        return await execute_tool(
            "get_inventory_status", {"filter_mode": "low_stock"}, store_profile, adapter, db_mode
        )

    if key == "top_products":
        return await execute_tool(
            "get_top_products", {"period": "all_time", "limit": 10}, store_profile, adapter, db_mode
        )

    raise ValueError(f"Unsupported preview preset: {preset}")
