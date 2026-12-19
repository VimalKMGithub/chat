"""Timezone-aware date range resolver for natural-language store periods."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

MONTH_RE = re.compile(r"^(\d{4})-(\d{2})$")
DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


@dataclass(frozen=True)
class ResolvedDateRange:
    start_date: date | None
    end_date: date | None
    label: str
    timezone_name: str


def get_store_local_today(timezone_name: str, now_override: datetime | None = None) -> date:
    tz = ZoneInfo(timezone_name or "UTC")
    now = now_override.astimezone(tz) if now_override else datetime.now(tz)
    return now.date()


def _parse_single_date(raw: str, is_end: bool = False) -> date:
    text = raw.strip()
    if m := DATE_RE.match(text):
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    if m := MONTH_RE.match(text):
        year, month = int(m.group(1)), int(m.group(2))
        if not 1 <= month <= 12:
            raise ValueError(f"Invalid month in '{raw}'.")
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, last_day if is_end else 1)
    raise ValueError(f"Unsupported date format '{raw}'. Use YYYY-MM-DD or YYYY-MM.")


def resolve_period(
    period: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    timezone_name: str = "UTC",
    now_override: datetime | None = None,
) -> ResolvedDateRange:
    """Resolve a preset period or explicit YYYY-MM-DD / YYYY-MM range in store timezone."""
    today = get_store_local_today(timezone_name, now_override)

    # Explicit date strings take precedence when provided
    if start_date or end_date:
        if start_date and not end_date and MONTH_RE.match(start_date.strip()):
            parsed_start = _parse_single_date(start_date, is_end=False)
            parsed_end = _parse_single_date(start_date, is_end=True)
            return ResolvedDateRange(
                parsed_start,
                parsed_end,
                f"{parsed_start.isoformat()} to {parsed_end.isoformat()}",
                timezone_name,
            )

        parsed_start = _parse_single_date(start_date, is_end=False) if start_date else None
        parsed_end = _parse_single_date(end_date, is_end=True) if end_date else today
        if parsed_start and parsed_end and parsed_start > parsed_end:
            raise ValueError(
                f"start_date ({parsed_start.isoformat()}) cannot be after end_date ({parsed_end.isoformat()})."
            )
        label = (
            f"{parsed_start.isoformat()} to {parsed_end.isoformat()}"
            if parsed_start
            else f"Up to {parsed_end.isoformat()}"
        )
        return ResolvedDateRange(parsed_start, parsed_end, label, timezone_name)

    key = (period or "all_time").strip().lower().replace("-", "_").replace(" ", "_")

    if key in ("all", "all_time", "lifetime", "ever"):
        return ResolvedDateRange(None, None, "All time", timezone_name)

    if key == "today":
        return ResolvedDateRange(today, today, f"Today ({today.isoformat()})", timezone_name)

    if key == "yesterday":
        y = today - timedelta(days=1)
        return ResolvedDateRange(y, y, f"Yesterday ({y.isoformat()})", timezone_name)

    if key in ("this_week", "wtd"):
        start = today - timedelta(days=today.weekday())
        return ResolvedDateRange(
            start, today, f"This week ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    if key == "last_week":
        this_monday = today - timedelta(days=today.weekday())
        start = this_monday - timedelta(days=7)
        end = this_monday - timedelta(days=1)
        return ResolvedDateRange(
            start, end, f"Last week ({start.isoformat()} to {end.isoformat()})", timezone_name
        )

    if key in ("this_month", "mtd", "current_month"):
        start = today.replace(day=1)
        return ResolvedDateRange(
            start, today, f"This month ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    if key in ("last_month", "previous_month"):
        first_this_month = today.replace(day=1)
        end = first_this_month - timedelta(days=1)
        start = end.replace(day=1)
        return ResolvedDateRange(
            start, end, f"Last month ({start.isoformat()} to {end.isoformat()})", timezone_name
        )

    if key in ("this_year", "ytd"):
        start = today.replace(month=1, day=1)
        return ResolvedDateRange(
            start, today, f"This year ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    if key == "last_year":
        start = date(today.year - 1, 1, 1)
        end = date(today.year - 1, 12, 31)
        return ResolvedDateRange(
            start, end, f"Last year ({start.isoformat()} to {end.isoformat()})", timezone_name
        )

    if key == "last_7_days":
        start = today - timedelta(days=6)
        return ResolvedDateRange(
            start, today, f"Last 7 days ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    if key == "last_30_days":
        start = today - timedelta(days=29)
        return ResolvedDateRange(
            start, today, f"Last 30 days ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    if key == "last_90_days":
        start = today - timedelta(days=89)
        return ResolvedDateRange(
            start, today, f"Last 90 days ({start.isoformat()} to {today.isoformat()})", timezone_name
        )

    raise ValueError(
        f"Unknown period '{period}'. Use today, yesterday, this_week, last_week, "
        "this_month, last_month, this_year, last_year, last_7_days, last_30_days, "
        "last_90_days, or all_time."
    )
