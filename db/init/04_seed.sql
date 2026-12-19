-- ============================================================================
-- 04_seed.sql
-- Multi-store, 120-day rolling seed data relative to CURRENT_DATE so that
-- today, yesterday, this month, last month, and all-time queries always have
-- realistic, verifiable rows.
-- ============================================================================

INSERT INTO public.stores (id, name, timezone, currency) VALUES
    (1, 'UrbanMart Electronics', 'Asia/Kolkata', 'INR'),
    (2, 'FreshBasket Groceries', 'America/New_York', 'USD')
ON CONFLICT (id) DO NOTHING;

-- Store 1 Products (Electronics)
INSERT INTO public.products (store_id, sku, name, category, price, cost, stock_qty, reorder_level) VALUES
    (1, 'EL-101', 'Wireless ANC Headphones', 'Audio', 4999.00, 2900.00, 34, 10),
    (1, 'EL-102', 'USB-C 65W GaN Charger', 'Accessories', 1799.00, 900.00, 58, 15),
    (1, 'EL-103', 'Mechanical Keyboard 75%', 'Peripherals', 5499.00, 3100.00, 6, 10),
    (1, 'EL-104', '27-inch 4K IPS Monitor', 'Displays', 24999.00, 17500.00, 9, 8),
    (1, 'EL-105', 'Ergonomic Wireless Mouse', 'Peripherals', 2199.00, 1100.00, 45, 12),
    (1, 'EL-106', 'NVMe SSD 1TB Gen4', 'Storage', 6999.00, 4400.00, 3, 10),
    (1, 'EL-107', 'Laptop Cooling Stand', 'Accessories', 1299.00, 550.00, 0, 10),
    (1, 'EL-108', '1080p Streaming Webcam', 'Peripherals', 3299.00, 1800.00, 19, 8),
    (1, 'EL-109', 'Bluetooth Portable Speaker', 'Audio', 2999.00, 1650.00, 4, 8),
    (1, 'EL-110', 'USB-C Multiport Hub 7-in-1', 'Accessories', 2499.00, 1200.00, 28, 10),
    (1, 'EL-111', 'Smart Wi-Fi Power Strip', 'Smart Home', 1499.00, 750.00, 0, 10),
    (1, 'EL-112', '20000mAh Power Bank', 'Accessories', 2299.00, 1250.00, 41, 15)
ON CONFLICT (store_id, sku) DO NOTHING;

-- Store 2 Products (Groceries)
INSERT INTO public.products (store_id, sku, name, category, price, cost, stock_qty, reorder_level) VALUES
    (2, 'GR-201', 'Organic Cold-Pressed Olive Oil 1L', 'Pantry', 18.50, 11.00, 42, 12),
    (2, 'GR-202', 'Arabica Whole Bean Coffee 500g', 'Beverages', 14.99, 8.20, 7, 15),
    (2, 'GR-203', 'Artisan Sourdough Loaf', 'Bakery', 6.50, 2.80, 18, 10),
    (2, 'GR-204', 'Almond Milk Unsweetened 1L', 'Dairy Alt', 4.25, 2.10, 0, 15),
    (2, 'GR-205', 'Raw Wildflower Honey 500g', 'Pantry', 12.00, 6.50, 26, 8),
    (2, 'GR-206', 'Greek Yogurt Plain 750g', 'Dairy', 5.99, 3.10, 5, 10),
    (2, 'GR-207', 'Rolled Oats Organic 1kg', 'Breakfast', 7.49, 3.90, 52, 12),
    (2, 'GR-208', 'Extra Virgin Avocado Oil 500ml', 'Pantry', 16.00, 9.40, 14, 8),
    (2, 'GR-209', 'Matcha Ceremonial Tin 50g', 'Beverages', 22.00, 12.50, 3, 6),
    (2, 'GR-210', 'Dark Chocolate 85% Bar', 'Snacks', 4.50, 2.00, 64, 20)
ON CONFLICT (store_id, sku) DO NOTHING;

-- Generate Customers for Store 1 & Store 2
INSERT INTO public.customers (store_id, name, email, segment, created_at)
SELECT
    1,
    'Customer ' || i || ' (IN)',
    'in_customer_' || i || '@example.com',
    CASE WHEN i % 4 = 0 THEN 'vip' WHEN i % 3 = 0 THEN 'repeat' ELSE 'regular' END,
    NOW() - ((150 - i * 3) || ' days')::INTERVAL
FROM generate_series(1, 24) AS i
ON CONFLICT (store_id, email) DO NOTHING;

INSERT INTO public.customers (store_id, name, email, segment, created_at)
SELECT
    2,
    'Customer ' || i || ' (US)',
    'us_customer_' || i || '@example.com',
    CASE WHEN i % 4 = 0 THEN 'vip' WHEN i % 3 = 0 THEN 'repeat' ELSE 'regular' END,
    NOW() - ((140 - i * 4) || ' days')::INTERVAL
FROM generate_series(1, 18) AS i
ON CONFLICT (store_id, email) DO NOTHING;

-- Deterministic multi-month orders & line items for both stores up to current store local date
DO $$
DECLARE
    v_day INTEGER;
    v_ord_idx INTEGER;
    v_orders_today INTEGER;
    v_store_id INTEGER;
    v_tz TEXT;
    v_local_today DATE;
    v_order_ts TIMESTAMPTZ;
    v_order_id INTEGER;
    v_cust_ids INTEGER[];
    v_prod_ids INTEGER[];
    v_prod_prices NUMERIC[];
    v_cust_id INTEGER;
    v_prod_idx INTEGER;
    v_qty INTEGER;
    v_prod_idx2 INTEGER;
    v_qty2 INTEGER;
    v_subtotal NUMERIC(12, 2);
    v_discount NUMERIC(12, 2);
    v_tax NUMERIC(12, 2);
    v_total NUMERIC(12, 2);
    v_status TEXT;
    v_seq INTEGER := 1000;
BEGIN
    IF EXISTS (SELECT 1 FROM public.orders LIMIT 1) THEN
        RETURN;
    END IF;

    FOR v_store_id, v_tz IN SELECT id, timezone FROM public.stores ORDER BY id LOOP
        v_local_today := (NOW() AT TIME ZONE v_tz)::DATE;

        SELECT ARRAY_AGG(id ORDER BY id) INTO v_cust_ids
        FROM public.customers WHERE store_id = v_store_id;

        SELECT ARRAY_AGG(id ORDER BY id), ARRAY_AGG(price ORDER BY id)
        INTO v_prod_ids, v_prod_prices
        FROM public.products WHERE store_id = v_store_id;

        -- Roll back 119 days through today (120 days total)
        FOR v_day IN REVERSE 119..0 LOOP
            -- More orders on recent days & weekends; guaranteed >= 2 orders today & yesterday
            IF v_day = 0 THEN
                v_orders_today := 4;
            ELSIF v_day = 1 THEN
                v_orders_today := 3;
            ELSIF (v_day % 7) IN (0, 6) THEN
                v_orders_today := 3;
            ELSIF (v_day % 5) = 0 THEN
                v_orders_today := 0; -- occasional quiet day to test zero-fill
            ELSE
                v_orders_today := 1 + ((v_day + v_store_id) % 3);
            END IF;

            FOR v_ord_idx IN 1..v_orders_today LOOP
                v_seq := v_seq + 1;
                -- Place timestamp during business hours (10:00..19:00) in store local timezone,
                -- capped at NOW() for today so today's orders aren't in the future
                v_order_ts := LEAST(
                    ((v_local_today - v_day) + TIME '09:30:00' + ((v_ord_idx * 95) || ' minutes')::INTERVAL) AT TIME ZONE v_tz,
                    NOW() - INTERVAL '5 minutes'
                );

                v_cust_id := v_cust_ids[1 + ((v_day * 3 + v_ord_idx) % ARRAY_LENGTH(v_cust_ids, 1))];
                v_prod_idx := 1 + ((v_day + v_ord_idx * 2) % ARRAY_LENGTH(v_prod_ids, 1));
                v_qty := 1 + ((v_day + v_ord_idx) % 3);

                v_subtotal := v_prod_prices[v_prod_idx] * v_qty;

                -- Add a second line item on even orders
                v_prod_idx2 := NULL;
                IF (v_ord_idx % 2) = 0 THEN
                    v_prod_idx2 := 1 + ((v_prod_idx + 2) % ARRAY_LENGTH(v_prod_ids, 1));
                    v_qty2 := 1 + (v_day % 2);
                    v_subtotal := v_subtotal + (v_prod_prices[v_prod_idx2] * v_qty2);
                END IF;

                v_discount := CASE WHEN (v_seq % 5) = 0 THEN ROUND(v_subtotal * 0.10, 2) ELSE 0 END;
                v_tax := ROUND((v_subtotal - v_discount) * (CASE WHEN v_store_id = 1 THEN 0.18 ELSE 0.08 END), 2);
                v_total := (v_subtotal - v_discount) + v_tax;

                -- Keep today's orders mostly completed (plus 1 pending), historical mix of statuses
                IF v_day = 0 AND v_ord_idx = v_orders_today THEN
                    v_status := 'pending';
                ELSIF v_day > 0 AND (v_seq % 19) = 0 THEN
                    v_status := 'cancelled';
                ELSIF v_day > 1 AND (v_seq % 23) = 0 THEN
                    v_status := 'refunded';
                ELSIF v_day <= 2 AND (v_seq % 11) = 0 THEN
                    v_status := 'pending';
                ELSE
                    v_status := 'completed';
                END IF;

                INSERT INTO public.orders (
                    store_id, customer_id, order_number, status,
                    subtotal, discount, tax, total, created_at
                ) VALUES (
                    v_store_id,
                    v_cust_id,
                    'ORD-' || v_store_id || '-' || v_seq,
                    v_status,
                    v_subtotal,
                    v_discount,
                    v_tax,
                    v_total,
                    v_order_ts
                )
                RETURNING id INTO v_order_id;

                INSERT INTO public.order_items (
                    store_id, order_id, product_id, quantity, unit_price, line_total
                ) VALUES (
                    v_store_id,
                    v_order_id,
                    v_prod_ids[v_prod_idx],
                    v_qty,
                    v_prod_prices[v_prod_idx],
                    v_prod_prices[v_prod_idx] * v_qty
                );

                IF v_prod_idx2 IS NOT NULL THEN
                    INSERT INTO public.order_items (
                        store_id, order_id, product_id, quantity, unit_price, line_total
                    ) VALUES (
                        v_store_id,
                        v_order_id,
                        v_prod_ids[v_prod_idx2],
                        v_qty2,
                        v_prod_prices[v_prod_idx2],
                        v_prod_prices[v_prod_idx2] * v_qty2
                    );
                END IF;
            END LOOP;
        END LOOP;
    END LOOP;

    -- Sync serial sequences
    PERFORM setval('public.stores_id_seq', COALESCE((SELECT MAX(id) FROM public.stores), 1));
    PERFORM setval('public.products_id_seq', COALESCE((SELECT MAX(id) FROM public.products), 1));
    PERFORM setval('public.customers_id_seq', COALESCE((SELECT MAX(id) FROM public.customers), 1));
    PERFORM setval('public.orders_id_seq', COALESCE((SELECT MAX(id) FROM public.orders), 1));
    PERFORM setval('public.order_items_id_seq', COALESCE((SELECT MAX(id) FROM public.order_items), 1));
END
$$;
