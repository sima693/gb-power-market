"""Lowest-carbon contiguous run of half-hours.

The same search as the cheapest window, on forecast gCO2/kWh instead of price:
slide a window of N half-hours across the forecast, refuse any window with a
gap in it, and keep the lowest average. An equal average keeps the earlier start.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.services.cheapest import periods_for_hours
from app.settlement import HALF_HOUR


@dataclass(frozen=True)
class IntensitySlot:
    start: datetime
    end: datetime
    g_per_kwh: int


@dataclass(frozen=True)
class GreenestWindow:
    start: datetime
    end: datetime
    periods: int
    average_g_per_kwh: Decimal
    slots: tuple[IntensitySlot, ...]


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _contiguous(window: tuple[IntensitySlot, ...]) -> bool:
    return all(
        right.start - left.start == HALF_HOUR and left.end == right.start
        for left, right in zip(window, window[1:])
    )


def greenest_window(
    slots: list[IntensitySlot],
    hours: float,
    not_before: datetime,
) -> GreenestWindow | None:
    count = periods_for_hours(hours)
    not_before = _utc(not_before)
    future = sorted(
        (
            IntensitySlot(_utc(slot.start), _utc(slot.end), slot.g_per_kwh)
            for slot in slots
            if _utc(slot.start) >= not_before
        ),
        key=lambda slot: slot.start,
    )
    best: tuple[IntensitySlot, ...] | None = None
    best_total: int | None = None
    for index in range(len(future) - count + 1):
        window = tuple(future[index : index + count])
        if not _contiguous(window):
            continue
        total = sum(slot.g_per_kwh for slot in window)
        if best_total is None or total < best_total:
            best, best_total = window, total
    if best is None or best_total is None:
        return None
    average = (Decimal(best_total) / count).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return GreenestWindow(best[0].start, best[-1].end, count, average, best)
