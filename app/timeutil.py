"""Time rules of the platform: stored times are UTC, "today" for a user is the date in Riyadh.

Columns are naive `DateTime` holding UTC (docs/DECISIONS.md: moving them to timestamptz is
debt before production), so `utc_now()` returns a naive UTC datetime to compare with them.
Saudi Arabia has one offset all year (UTC+3, no daylight saving), so a fixed offset is exact
and needs no tz database (Windows has none without the `tzdata` package).
"""
from datetime import UTC, date, datetime, time, timedelta, timezone

RIYADH = timezone(timedelta(hours=3), "Asia/Riyadh")


def utc_now() -> datetime:
    """Now in UTC, naive: the form every DateTime column stores."""
    return datetime.now(UTC).replace(tzinfo=None)


def as_utc(value: datetime) -> datetime:
    """An aware UTC datetime: a naive value is UTC (the stored form), an aware one is
    converted."""
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def riyadh_date(at: datetime) -> date:
    """The Riyadh calendar date of a moment (naive = UTC)."""
    return as_utc(at).astimezone(RIYADH).date()


def riyadh_today(now: datetime | None = None) -> date:
    """Today for a user: license days left, SLA days, case opening at 90 days."""
    return riyadh_date(now or utc_now())


def riyadh_day_bounds(day: date) -> tuple[datetime, datetime]:
    """The Riyadh calendar day `day` as a naive UTC range [start, end), to filter stored
    times."""
    start = datetime.combine(day, time.min, RIYADH).astimezone(UTC).replace(tzinfo=None)
    return start, start + timedelta(days=1)
