"""Timezone helpers. All display is Asia/Kolkata; the database stores timestamptz (UTC)."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def now_ist() -> datetime:
    return datetime.now(IST)


def parse_ts(value) -> datetime | None:
    """Parse an ISO timestamp from Supabase into an aware IST datetime."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, date) and not isinstance(value, datetime) else date.fromisoformat(str(value)[:10])


def parse_time(value) -> time:
    if isinstance(value, time):
        return value
    parts = [int(p) for p in str(value).split(":")[:3]]
    return time(*parts)


def combine_ist(d: date, t: time) -> datetime:
    return datetime.combine(d, t.replace(tzinfo=None)).replace(tzinfo=IST)


def fmt_time(dt: datetime | None) -> str:
    return dt.astimezone(IST).strftime("%-I:%M %p") if dt else "TBC"


def fmt_date(d, long: bool = False) -> str:
    d = parse_date(d)
    if not d:
        return "TBC"
    return d.strftime("%a %-d %b %Y" if long else "%-d %b %Y")


def minutes(n: int) -> timedelta:
    return timedelta(minutes=n)
