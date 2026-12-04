"""UK settlement-day rules.

A GB settlement day is a Europe/London calendar day split into half-hours.
Most days have 48 periods. The clocks-forward day has 46 and the clocks-back
day has 50. Period 1 is 00:00 London time, which is 23:00 UTC the previous
evening while BST is in force. Callers must keep the API's startTime rather
than rebuilding it as (period - 1) * 30 minutes from UTC midnight.
"""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
HALF_HOUR = timedelta(minutes=30)


def settlement_period_count(settlement_date: date) -> int:
    """How many half-hour settlement periods that London calendar day contains.

    Both instants are converted to UTC before subtracting. Subtracting two
    Europe/London datetimes directly ignores the offset, because they share
    a tzinfo, so a 23-hour or 25-hour day would look like 24 hours.
    """
    start = datetime.combine(settlement_date, time.min, tzinfo=LONDON).astimezone(UTC)
    end_local = datetime.combine(settlement_date + timedelta(days=1), time.min, tzinfo=LONDON)
    end = end_local.astimezone(UTC)
    return int((end - start) // HALF_HOUR)


def as_london(value: datetime) -> datetime:
    """Treat a naive datetime as London local time. Convert an aware one."""
    if value.tzinfo is None:
        return value.replace(tzinfo=LONDON)
    return value.astimezone(LONDON)


def parse_api_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp from Elexon or Octopus into UTC."""
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def floor_half_hour(value: datetime) -> datetime:
    """Start of the half-hour that contains `value`, in UTC."""
    utc = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
    minute = 0 if utc.minute < 30 else 30
    return utc.replace(minute=minute, second=0, microsecond=0)


def default_settlement_dates(today: date) -> tuple[date, date]:
    """Yesterday and today.

    The newest half-hour is published shortly after it ends, and a run just
    before midnight would otherwise miss the last periods of the day.
    """
    return today - timedelta(days=1), today


def london_day_bounds(day: date) -> tuple[datetime, datetime]:
    """UTC instants covering a London calendar day, start inclusive, end exclusive."""
    start = datetime.combine(day, time.min, tzinfo=LONDON)
    end = datetime.combine(day + timedelta(days=1), time.min, tzinfo=LONDON)
    return start.astimezone(UTC), end.astimezone(UTC)


def agile_query_window(now: datetime) -> tuple[datetime, datetime]:
    """London start of today through London start of the day after tomorrow.

    Agile publishes the next day's half-hours in advance, so this window is
    the rest of today plus tomorrow when those prices exist.
    """
    london_date = as_london(now).date()
    start = datetime.combine(london_date, time.min, tzinfo=LONDON)
    end = datetime.combine(london_date + timedelta(days=2), time.min, tzinfo=LONDON)
    return start, end
