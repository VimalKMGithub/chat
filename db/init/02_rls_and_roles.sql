-- ============================================================================
-- 02_rls_and_roles.sql
-- Least-privilege read-only roles, PostgREST authenticator, and Row-Level Security
-- ============================================================================

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'chat_agent_ro') THEN
        CREATE ROLE chat_agent_ro LOGIN PASSWORD 'chat_ro_password' NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pgrst_authenticator') THEN
        CREATE ROLE pgrst_authenticator LOGIN PASSWORD 'pgrst_auth_password' NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pgrst_anon') THEN
        CREATE ROLE pgrst_anon NOLOGIN;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'store_user') THEN
        CREATE ROLE store_user NOLOGIN;
    END IF;
END
$$;

GRANT pgrst_anon TO pgrst_authenticator;
GRANT store_user TO pgrst_authenticator;

-- Helper returning the active store_id from either direct PG session var or PostgREST JWT claim
CREATE OR REPLACE FUNCTION api.current_store_id()
RETURNS INTEGER
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    session_val TEXT;
    jwt_raw TEXT;
    jwt_claims JSONB;
BEGIN
    session_val := NULLIF(current_setting('app.current_store_id', TRUE), '');
    IF session_val IS NOT NULL THEN
        RETURN session_val::INTEGER;
    END IF;

    jwt_raw := NULLIF(current_setting('request.jwt.claims', TRUE), '');
    IF jwt_raw IS NOT NULL THEN
        jwt_claims := jwt_raw::JSONB;
        RETURN NULLIF(jwt_claims ->> 'store_id', '')::INTEGER;
    END IF;

    RETURN NULL;
END;
$$;

-- Non-sensitive store directory for UI store switcher (returns only id, name, timezone, currency)
CREATE OR REPLACE FUNCTION api.list_stores()
RETURNS TABLE (
    id INTEGER,
    name TEXT,
    timezone TEXT,
    currency TEXT
)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT s.id, s.name, s.timezone, s.currency
    FROM public.stores s
    ORDER BY s.id;
$$;

-- Enable Row-Level Security on all store tables
ALTER TABLE public.stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS stores_isolation ON public.stores;
CREATE POLICY stores_isolation ON public.stores
    FOR SELECT
    USING (id = api.current_store_id());

DROP POLICY IF EXISTS products_isolation ON public.products;
CREATE POLICY products_isolation ON public.products
    FOR SELECT
    USING (store_id = api.current_store_id());

DROP POLICY IF EXISTS customers_isolation ON public.customers;
CREATE POLICY customers_isolation ON public.customers
    FOR SELECT
    USING (store_id = api.current_store_id());

DROP POLICY IF EXISTS orders_isolation ON public.orders;
CREATE POLICY orders_isolation ON public.orders
    FOR SELECT
    USING (store_id = api.current_store_id());

DROP POLICY IF EXISTS order_items_isolation ON public.order_items;
CREATE POLICY order_items_isolation ON public.order_items
    FOR SELECT
    USING (store_id = api.current_store_id());

-- Grant schema & read-only table permissions
GRANT USAGE ON SCHEMA public, api TO chat_agent_ro, store_user;
GRANT USAGE ON SCHEMA api TO pgrst_anon;

GRANT SELECT ON public.stores, public.products, public.customers, public.orders, public.order_items
    TO chat_agent_ro, store_user;

REVOKE ALL ON public.stores, public.products, public.customers, public.orders, public.order_items
    FROM pgrst_anon;

GRANT EXECUTE ON FUNCTION api.current_store_id() TO chat_agent_ro, store_user;
GRANT EXECUTE ON FUNCTION api.list_stores() TO chat_agent_ro, store_user, pgrst_anon;
