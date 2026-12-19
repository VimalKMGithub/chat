"""Unit tests for timezone-aware date range resolution."""

from datetime import date, datetime, timezone

import pytest

from app.agent.date_resolver import resolve_period


def test_timezone_day_boundary() -> None:
    utc_instant = datetime(2026, 12, 13, 20, 30, tzinfo=timezone.utc)
    ist = resolve_period("today", timezone_name="Asia/Kolkata", now_override=utc_instant)
    nyc = resolve_period("today", timezone_name="America/New_York", now_override=utc_instant)

    assert ist.start_date == date(2026, 12, 14)
    assert ist.end_date == date(2026, 12, 14)
    assert nyc.start_date == date(2026, 12, 13)
    assert nyc.end_date == date(2026, 12, 13)


def test_last_month_january_rollover() -> None:
    jan_15 = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    res = resolve_period("last_month", timezone_name="UTC", now_override=jan_15)
    assert res.start_date == date(2025, 12, 1)
    assert res.end_date == date(2025, 12, 31)


def test_leap_year_month_string_expansion() -> None:
    res = resolve_period(start_date="2024-02", timezone_name="UTC")
    assert res.start_date == date(2024, 2, 1)
    assert res.end_date == date(2024, 2, 29)


def test_all_time_returns_open_bounds() -> None:
    res = resolve_period("all_time", timezone_name="Asia/Kolkata")
    assert res.start_date is None
    assert res.end_date is None


def test_invalid_date_order_raises() -> None:
    with pytest.raises(ValueError, match="cannot be after"):
        resolve_period(start_date="2026-12-10", end_date="2026-12-01")
