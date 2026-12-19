-- ============================================================================
-- 03_views_and_rpcs.sql
-- Security-invoker views and PostgREST/PostgreSQL RPC analytics functions
-- Canonical rule: revenue includes 'completed' orders only; cancelled/refunded
-- and pending orders are tracked separately.
-- ============================================================================

CREATE OR REPLACE VIEW api.v_store_profile
WITH (security_invoker = true) AS
SELECT
    id,
    name,
    timezone,
    currency,
    created_at
FROM public.stores;

CREATE OR REPLACE VIEW api.v_daily_sales
WITH (security_invoker = true) AS
SELECT
    o.store_id,
    (o.created_at AT TIME ZONE s.timezone)::DATE AS sale_date,
    COUNT(*) FILTER (WHERE o.status = 'completed') AS completed_orders,
    COUNT(*) FILTER (WHERE o.status = 'pending') AS pending_orders,
    COUNT(*) FILTER (WHERE o.status = 'cancelled') AS cancelled_orders,
    COUNT(*) FILTER (WHERE o.status = 'refunded') AS refunded_orders,
    COALESCE(SUM(o.subtotal) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS gross_revenue,
    COALESCE(SUM(o.discount) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS total_discount,
    COALESCE(SUM(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS net_revenue,
    COALESCE(AVG(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS avg_order_value
FROM public.orders o
JOIN public.stores s ON s.id = o.store_id
GROUP BY o.store_id, (o.created_at AT TIME ZONE s.timezone)::DATE;

CREATE OR REPLACE VIEW api.v_monthly_sales
WITH (security_invoker = true) AS
SELECT
    o.store_id,
    DATE_TRUNC('month', o.created_at AT TIME ZONE s.timezone)::DATE AS sale_month,
    TO_CHAR(DATE_TRUNC('month', o.created_at AT TIME ZONE s.timezone), 'YYYY-MM') AS month_label,
    COUNT(*) FILTER (WHERE o.status = 'completed') AS completed_orders,
    COUNT(*) FILTER (WHERE o.status = 'pending') AS pending_orders,
    COUNT(*) FILTER (WHERE o.status = 'cancelled') AS cancelled_orders,
    COUNT(*) FILTER (WHERE o.status = 'refunded') AS refunded_orders,
    COALESCE(SUM(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS net_revenue,
    COALESCE(AVG(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS avg_order_value
FROM public.orders o
JOIN public.stores s ON s.id = o.store_id
GROUP BY o.store_id, DATE_TRUNC('month', o.created_at AT TIME ZONE s.timezone);

CREATE OR REPLACE VIEW api.v_product_inventory
WITH (security_invoker = true) AS
SELECT
    id AS product_id,
    store_id,
    sku,
    name,
    category,
    price,
    cost,
    stock_qty,
    reorder_level,
    is_active,
    CASE
        WHEN stock_qty = 0 THEN 'out_of_stock'
        WHEN stock_qty <= reorder_level THEN 'low_stock'
        ELSE 'in_stock'
    END AS stock_status
FROM public.products;

-- ----------------------------------------------------------------------------
-- RPC 1: Sales summary with optional previous-period comparison
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_sales_summary(
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL,
    p_compare_previous BOOLEAN DEFAULT TRUE
)
RETURNS TABLE (
    store_name TEXT,
    currency TEXT,
    timezone TEXT,
    start_date DATE,
    end_date DATE,
    total_revenue NUMERIC(12, 2),
    completed_orders BIGINT,
    avg_order_value NUMERIC(12, 2),
    total_items_sold BIGINT,
    pending_orders BIGINT,
    cancelled_orders BIGINT,
    refunded_orders BIGINT,
    prev_start_date DATE,
    prev_end_date DATE,
    prev_total_revenue NUMERIC(12, 2),
    prev_completed_orders BIGINT,
    revenue_change_pct NUMERIC(8, 2),
    orders_change_pct NUMERIC(8, 2)
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_store_id INTEGER := api.current_store_id();
    v_store_name TEXT;
    v_currency TEXT;
    v_tz TEXT;
    v_start DATE;
    v_end DATE;
    v_prev_start DATE;
    v_prev_end DATE;
    v_span INTEGER;
    v_is_all_time BOOLEAN := FALSE;
BEGIN
    SELECT s.name, s.currency, s.timezone
    INTO v_store_name, v_currency, v_tz
    FROM public.stores s
    WHERE s.id = v_store_id;

    IF v_store_name IS NULL THEN
        RETURN;
    END IF;

    v_end := COALESCE(p_end_date, (NOW() AT TIME ZONE v_tz)::DATE);

    IF p_start_date IS NULL THEN
        v_is_all_time := TRUE;
        SELECT COALESCE(MIN((o.created_at AT TIME ZONE v_tz)::DATE), v_end)
        INTO v_start
        FROM public.orders o
        WHERE o.store_id = v_store_id;
    ELSE
        v_start := p_start_date;
    END IF;

    IF p_compare_previous AND NOT v_is_all_time THEN
        v_span := GREATEST((v_end - v_start) + 1, 1);
        v_prev_end := v_start - 1;
        v_prev_start := v_prev_end - (v_span - 1);
    END IF;

    RETURN QUERY
    WITH curr AS (
        SELECT
            COALESCE(SUM(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS rev,
            COUNT(*) FILTER (WHERE o.status = 'completed') AS comp_cnt,
            COALESCE(AVG(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS aov,
            COUNT(*) FILTER (WHERE o.status = 'pending') AS pend_cnt,
            COUNT(*) FILTER (WHERE o.status = 'cancelled') AS canc_cnt,
            COUNT(*) FILTER (WHERE o.status = 'refunded') AS ref_cnt
        FROM public.orders o
        WHERE o.store_id = v_store_id
          AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_start AND v_end
    ),
    curr_items AS (
        SELECT COALESCE(SUM(oi.quantity), 0)::BIGINT AS items
        FROM public.order_items oi
        JOIN public.orders o ON o.id = oi.order_id
        WHERE o.store_id = v_store_id
          AND o.status = 'completed'
          AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_start AND v_end
    ),
    prev AS (
        SELECT
            COALESCE(SUM(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS rev,
            COUNT(*) FILTER (WHERE o.status = 'completed') AS comp_cnt
        FROM public.orders o
        WHERE v_prev_start IS NOT NULL
          AND o.store_id = v_store_id
          AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_prev_start AND v_prev_end
    )
    SELECT
        v_store_name,
        v_currency,
        v_tz,
        v_start,
        v_end,
        curr.rev,
        curr.comp_cnt,
        curr.aov,
        curr_items.items,
        curr.pend_cnt,
        curr.canc_cnt,
        curr.ref_cnt,
        v_prev_start,
        v_prev_end,
        CASE WHEN v_prev_start IS NULL THEN NULL ELSE prev.rev END,
        CASE WHEN v_prev_start IS NULL THEN NULL ELSE prev.comp_cnt END,
        CASE
            WHEN v_prev_start IS NULL OR prev.rev = 0 THEN NULL
            ELSE ROUND(((curr.rev - prev.rev) / prev.rev) * 100, 2)
        END,
        CASE
            WHEN v_prev_start IS NULL OR prev.comp_cnt = 0 THEN NULL
            ELSE ROUND(((curr.comp_cnt - prev.comp_cnt)::NUMERIC / prev.comp_cnt) * 100, 2)
        END
    FROM curr, curr_items, prev;
END;
$$;

-- ----------------------------------------------------------------------------
-- RPC 2: Gap-filled sales time series ('day' | 'week' | 'month' | 'year')
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_sales_timeseries(
    p_granularity TEXT DEFAULT 'day',
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL
)
RETURNS TABLE (
    period_start DATE,
    period_label TEXT,
    completed_orders BIGINT,
    revenue NUMERIC(12, 2),
    avg_order_value NUMERIC(12, 2)
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_store_id INTEGER := api.current_store_id();
    v_tz TEXT;
    v_gran TEXT := LOWER(COALESCE(p_granularity, 'day'));
    v_start DATE;
    v_end DATE;
    v_step INTERVAL;
    v_fmt TEXT;
BEGIN
    IF v_gran NOT IN ('day', 'week', 'month', 'year') THEN
        RAISE EXCEPTION 'Invalid granularity: %. Must be day, week, month, or year.', p_granularity;
    END IF;

    SELECT s.timezone INTO v_tz FROM public.stores s WHERE s.id = v_store_id;
    IF v_tz IS NULL THEN
        RETURN;
    END IF;

    v_end := COALESCE(p_end_date, (NOW() AT TIME ZONE v_tz)::DATE);
    IF p_start_date IS NULL THEN
        SELECT COALESCE(MIN((o.created_at AT TIME ZONE v_tz)::DATE), v_end)
        INTO v_start
        FROM public.orders o
        WHERE o.store_id = v_store_id;
    ELSE
        v_start := p_start_date;
    END IF;

    v_step := CASE v_gran
        WHEN 'day' THEN INTERVAL '1 day'
        WHEN 'week' THEN INTERVAL '1 week'
        WHEN 'month' THEN INTERVAL '1 month'
        ELSE INTERVAL '1 year'
    END;

    v_fmt := CASE v_gran
        WHEN 'day' THEN 'YYYY-MM-DD'
        WHEN 'week' THEN 'IYYY-"W"IW'
        WHEN 'month' THEN 'YYYY-MM'
        ELSE 'YYYY'
    END;

    RETURN QUERY
    WITH buckets AS (
        SELECT gs::DATE AS b_start
        FROM generate_series(
            DATE_TRUNC(v_gran, v_start::TIMESTAMP),
            DATE_TRUNC(v_gran, v_end::TIMESTAMP),
            v_step
        ) AS gs
    ),
    agg AS (
        SELECT
            DATE_TRUNC(v_gran, (o.created_at AT TIME ZONE v_tz))::DATE AS b_start,
            COUNT(*) FILTER (WHERE o.status = 'completed') AS ord_cnt,
            COALESCE(SUM(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS rev,
            COALESCE(AVG(o.total) FILTER (WHERE o.status = 'completed'), 0)::NUMERIC(12, 2) AS aov
        FROM public.orders o
        WHERE o.store_id = v_store_id
          AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_start AND v_end
        GROUP BY DATE_TRUNC(v_gran, (o.created_at AT TIME ZONE v_tz))::DATE
    )
    SELECT
        b.b_start,
        TO_CHAR(b.b_start, v_fmt),
        COALESCE(a.ord_cnt, 0),
        COALESCE(a.rev, 0)::NUMERIC(12, 2),
        COALESCE(a.aov, 0)::NUMERIC(12, 2)
    FROM buckets b
    LEFT JOIN agg a ON a.b_start = b.b_start
    ORDER BY b.b_start;
END;
$$;

-- ----------------------------------------------------------------------------
-- RPC 3: Top / worst products by revenue or units
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_top_products(
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL,
    p_sort_by TEXT DEFAULT 'revenue',
    p_limit INTEGER DEFAULT 10
)
RETURNS TABLE (
    product_id INTEGER,
    sku TEXT,
    name TEXT,
    category TEXT,
    units_sold BIGINT,
    revenue NUMERIC(12, 2),
    current_stock INTEGER
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_store_id INTEGER := api.current_store_id();
    v_tz TEXT;
    v_start DATE;
    v_end DATE;
    v_lim INTEGER := LEAST(GREATEST(COALESCE(p_limit, 10), 1), 100);
BEGIN
    SELECT s.timezone INTO v_tz FROM public.stores s WHERE s.id = v_store_id;
    IF v_tz IS NULL THEN
        RETURN;
    END IF;

    v_end := COALESCE(p_end_date, (NOW() AT TIME ZONE v_tz)::DATE);
    IF p_start_date IS NULL THEN
        SELECT COALESCE(MIN((o.created_at AT TIME ZONE v_tz)::DATE), v_end)
        INTO v_start
        FROM public.orders o
        WHERE o.store_id = v_store_id;
    ELSE
        v_start := p_start_date;
    END IF;

    RETURN QUERY
    SELECT
        p.id,
        p.sku,
        p.name,
        p.category,
        COALESCE(SUM(oi.quantity), 0)::BIGINT AS units,
        COALESCE(SUM(oi.line_total), 0)::NUMERIC(12, 2) AS rev,
        p.stock_qty
    FROM public.products p
    LEFT JOIN public.order_items oi ON oi.product_id = p.id AND oi.store_id = p.store_id
    LEFT JOIN public.orders o ON o.id = oi.order_id
        AND o.status = 'completed'
        AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_start AND v_end
    WHERE p.store_id = v_store_id
      AND (o.id IS NOT NULL OR p_start_date IS NULL)
    GROUP BY p.id, p.sku, p.name, p.category, p.stock_qty
    ORDER BY
        CASE WHEN LOWER(COALESCE(p_sort_by, 'revenue')) = 'units' THEN COALESCE(SUM(oi.quantity), 0) ELSE 0 END DESC,
        COALESCE(SUM(oi.line_total), 0) DESC,
        p.id ASC
    LIMIT v_lim;
END;
$$;

-- ----------------------------------------------------------------------------
-- RPC 4: Inventory status ('all' | 'low_stock' | 'out_of_stock')
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_inventory_status(
    p_filter TEXT DEFAULT 'all',
    p_category TEXT DEFAULT NULL,
    p_limit INTEGER DEFAULT 50
)
RETURNS TABLE (
    product_id INTEGER,
    sku TEXT,
    name TEXT,
    category TEXT,
    price NUMERIC(12, 2),
    stock_qty INTEGER,
    reorder_level INTEGER,
    stock_status TEXT
)
LANGUAGE sql
STABLE
AS $$
    SELECT
        v.product_id,
        v.sku,
        v.name,
        v.category,
        v.price,
        v.stock_qty,
        v.reorder_level,
        v.stock_status
    FROM api.v_product_inventory v
    WHERE v.is_active = TRUE
      AND (p_category IS NULL OR LOWER(v.category) = LOWER(p_category))
      AND (
          LOWER(COALESCE(p_filter, 'all')) = 'all'
          OR (LOWER(p_filter) = 'low_stock' AND v.stock_qty <= v.reorder_level)
          OR (LOWER(p_filter) = 'out_of_stock' AND v.stock_qty = 0)
      )
    ORDER BY v.stock_qty ASC, v.name ASC
    LIMIT LEAST(GREATEST(COALESCE(p_limit, 50), 1), 100);
$$;

-- ----------------------------------------------------------------------------
-- RPC 5: Filtered orders lookup
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_orders(
    p_status TEXT DEFAULT NULL,
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL,
    p_order_id INTEGER DEFAULT NULL,
    p_limit INTEGER DEFAULT 25
)
RETURNS TABLE (
    order_id INTEGER,
    order_number TEXT,
    customer_name TEXT,
    status TEXT,
    subtotal NUMERIC(12, 2),
    discount NUMERIC(12, 2),
    tax NUMERIC(12, 2),
    total NUMERIC(12, 2),
    item_count BIGINT,
    order_date_local DATE,
    created_at TIMESTAMPTZ
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_store_id INTEGER := api.current_store_id();
    v_tz TEXT;
    v_lim INTEGER := LEAST(GREATEST(COALESCE(p_limit, 25), 1), 100);
BEGIN
    SELECT s.timezone INTO v_tz FROM public.stores s WHERE s.id = v_store_id;
    IF v_tz IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    SELECT
        o.id,
        o.order_number,
        COALESCE(c.name, 'Guest')::TEXT,
        o.status,
        o.subtotal,
        o.discount,
        o.tax,
        o.total,
        COALESCE(SUM(oi.quantity), 0)::BIGINT,
        (o.created_at AT TIME ZONE v_tz)::DATE,
        o.created_at
    FROM public.orders o
    LEFT JOIN public.customers c ON c.id = o.customer_id
    LEFT JOIN public.order_items oi ON oi.order_id = o.id
    WHERE o.store_id = v_store_id
      AND (p_order_id IS NULL OR o.id = p_order_id)
      AND (p_status IS NULL OR LOWER(o.status) = LOWER(p_status))
      AND (p_start_date IS NULL OR (o.created_at AT TIME ZONE v_tz)::DATE >= p_start_date)
      AND (p_end_date IS NULL OR (o.created_at AT TIME ZONE v_tz)::DATE <= p_end_date)
    GROUP BY o.id, o.order_number, c.name, o.status, o.subtotal, o.discount, o.tax, o.total, o.created_at
    ORDER BY o.created_at DESC
    LIMIT v_lim;
END;
$$;

-- ----------------------------------------------------------------------------
-- RPC 6: Customer insights summary
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION api.rpc_customer_summary(
    p_start_date DATE DEFAULT NULL,
    p_end_date DATE DEFAULT NULL,
    p_limit INTEGER DEFAULT 10
)
RETURNS TABLE (
    customer_id INTEGER,
    customer_name TEXT,
    segment TEXT,
    completed_orders BIGINT,
    total_spent NUMERIC(12, 2),
    first_order_date DATE,
    last_order_date DATE
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_store_id INTEGER := api.current_store_id();
    v_tz TEXT;
    v_start DATE;
    v_end DATE;
    v_lim INTEGER := LEAST(GREATEST(COALESCE(p_limit, 10), 1), 100);
BEGIN
    SELECT s.timezone INTO v_tz FROM public.stores s WHERE s.id = v_store_id;
    IF v_tz IS NULL THEN
        RETURN;
    END IF;

    v_end := COALESCE(p_end_date, (NOW() AT TIME ZONE v_tz)::DATE);
    IF p_start_date IS NULL THEN
        SELECT COALESCE(MIN((o.created_at AT TIME ZONE v_tz)::DATE), v_end)
        INTO v_start
        FROM public.orders o
        WHERE o.store_id = v_store_id;
    ELSE
        v_start := p_start_date;
    END IF;

    RETURN QUERY
    SELECT
        c.id,
        c.name,
        c.segment,
        COUNT(o.id)::BIGINT AS ord_cnt,
        COALESCE(SUM(o.total), 0)::NUMERIC(12, 2) AS spent,
        MIN((o.created_at AT TIME ZONE v_tz)::DATE),
        MAX((o.created_at AT TIME ZONE v_tz)::DATE)
    FROM public.customers c
    JOIN public.orders o ON o.customer_id = c.id
        AND o.store_id = c.store_id
        AND o.status = 'completed'
        AND (o.created_at AT TIME ZONE v_tz)::DATE BETWEEN v_start AND v_end
    WHERE c.store_id = v_store_id
    GROUP BY c.id, c.name, c.segment
    ORDER BY spent DESC, ord_cnt DESC
    LIMIT v_lim;
END;
$$;

GRANT SELECT ON api.v_store_profile, api.v_daily_sales, api.v_monthly_sales, api.v_product_inventory
    TO chat_agent_ro, store_user;

GRANT EXECUTE ON FUNCTION
    api.rpc_sales_summary(DATE, DATE, BOOLEAN),
    api.rpc_sales_timeseries(TEXT, DATE, DATE),
    api.rpc_top_products(DATE, DATE, TEXT, INTEGER),
    api.rpc_inventory_status(TEXT, TEXT, INTEGER),
    api.rpc_orders(TEXT, DATE, DATE, INTEGER, INTEGER),
    api.rpc_customer_summary(DATE, DATE, INTEGER)
    TO chat_agent_ro, store_user;
