"""AST-based SQL guard restricting ad-hoc queries to single safe SELECT statements."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

BLOCKED_SCHEMA_PREFIXES = ("pg_catalog", "information_schema", "pg_temp", "pg_toast")
BLOCKED_TABLE_NAMES = {
    "pg_roles",
    "pg_user",
    "pg_shadow",
    "pg_authid",
    "pg_stat_activity",
    "pg_settings",
    "pg_tables",
    "pg_class",
    "pg_proc",
    "pg_namespace",
}
BLOCKED_FUNCTIONS = {
    "pg_sleep",
    "pg_read_file",
    "pg_read_binary_file",
    "pg_ls_dir",
    "pg_stat_file",
    "dblink",
    "dblink_exec",
    "lo_import",
    "lo_export",
    "set_config",
    "current_setting",
    "inet_server_addr",
}
FORBIDDEN_EXPRESSIONS = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Merge,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Copy,
    exp.Grant,
    exp.Revoke,
    exp.Into,
)
MAX_ROW_LIMIT = 100


class SqlGuardError(ValueError):
    """Raised when a query violates read-only safety constraints."""


def validate_and_clamp_select(sql: str, max_limit: int = MAX_ROW_LIMIT) -> str:
    """Validate that `sql` is a single read-only SELECT and enforce a row LIMIT."""
    if not sql or not sql.strip():
        raise SqlGuardError("SQL query cannot be empty.")

    cleaned = sql.strip().rstrip(";").strip()
    if not cleaned:
        raise SqlGuardError("SQL query cannot be empty.")

    try:
        statements = sqlglot.parse(cleaned, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SqlGuardError(f"Invalid SQL syntax: {exc}") from exc

    if len(statements) != 1 or statements[0] is None:
        raise SqlGuardError("Exactly one SQL statement is allowed.")

    ast = statements[0]
    if not isinstance(ast, exp.Select) and not (
        isinstance(ast, exp.Union) and all(isinstance(s, exp.Select) for s in ast.find_all(exp.Select))
    ):
        # Allow top-level CTEs attached to Select (sqlglot attaches `with_` onto Select)
        raise SqlGuardError("Only SELECT queries are permitted.")

    for node in ast.walk():
        if isinstance(node, FORBIDDEN_EXPRESSIONS):
            raise SqlGuardError(f"Forbidden SQL operation: {type(node).__name__}")

        if isinstance(node, exp.Table):
            schema_name = (node.db or "").lower()
            table_name = (node.name or "").lower()
            if schema_name in BLOCKED_SCHEMA_PREFIXES or table_name.startswith("pg_"):
                raise SqlGuardError(f"Access to system table '{node.sql()}' is blocked.")
            if table_name in BLOCKED_TABLE_NAMES:
                raise SqlGuardError(f"Access to system table '{table_name}' is blocked.")

        if isinstance(node, exp.Anonymous):
            fn_name = (node.name or "").lower()
            if fn_name in BLOCKED_FUNCTIONS:
                raise SqlGuardError(f"Function '{fn_name}' is not allowed.")

        if isinstance(node, exp.Func):
            fn_name = node.sql_name().lower()
            if fn_name in BLOCKED_FUNCTIONS:
                raise SqlGuardError(f"Function '{fn_name}' is not allowed.")

    # Enforce LIMIT <= max_limit
    existing_limit = ast.args.get("limit")
    if existing_limit is not None and isinstance(existing_limit.expression, exp.Literal):
        try:
            limit_val = int(existing_limit.expression.this)
        except ValueError as exc:
            raise SqlGuardError("LIMIT must be an integer literal.") from exc
        if limit_val <= 0:
            raise SqlGuardError("LIMIT must be positive.")
        if limit_val > max_limit:
            existing_limit.set("expression", exp.Literal.number(max_limit))
    elif existing_limit is None:
        ast = ast.limit(max_limit)

    return ast.sql(dialect="postgres")
