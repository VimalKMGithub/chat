"""Unit tests for the AST-based read-only SQL guard."""

import pytest

from app.db.sql_guard import SqlGuardError, validate_and_clamp_select


def test_valid_select_gets_default_limit() -> None:
    out = validate_and_clamp_select("SELECT id, total FROM orders WHERE status = 'completed'")
    assert "SELECT" in out.upper()
    assert "LIMIT 100" in out.upper()


def test_large_limit_is_clamped() -> None:
    out = validate_and_clamp_select("SELECT id FROM orders LIMIT 5000")
    assert "LIMIT 100" in out.upper()
    assert "5000" not in out


def test_cte_select_is_allowed() -> None:
    out = validate_and_clamp_select(
        "WITH paid AS (SELECT total FROM orders WHERE status = 'completed') SELECT SUM(total) FROM paid"
    )
    assert "LIMIT 100" in out.upper()


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE orders",
        "DELETE FROM orders",
        "UPDATE orders SET total = 0",
        "INSERT INTO stores (name) VALUES ('hack')",
        "SELECT * INTO backup_orders FROM orders",
        "SELECT * FROM orders; DROP TABLE orders",
        "WITH d AS (DELETE FROM orders RETURNING *) SELECT * FROM d",
        "SELECT * FROM pg_catalog.pg_roles",
        "SELECT * FROM information_schema.tables",
        "SELECT pg_sleep(5)",
    ],
)
def test_dangerous_queries_are_rejected(bad_sql: str) -> None:
    with pytest.raises(SqlGuardError):
        validate_and_clamp_select(bad_sql)
