"""Cheapest contiguous run of Agile half-hours.

Cost model: `kwh` is the energy the job uses across the whole window
(a 2 kW load for 3 hours is 6 kWh). The estimate is the average inc-VAT
unit rate times that energy. Slots must be 30 minutes apart. A gap, including
a missing period, cannot sit inside the chosen window.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.settlement import HALF_HOUR


@dataclass(frozen=True)
class PriceSlot:
    valid_from: datetime
    valid_to: datetime
    value_inc_vat: Decimal
    value_exc_vat: Decimal


@dataclass(frozen=True)
class CheapestWindow:
    start: datetime
    end: datetime
    periods: int
    average_inc_vat: Decimal
    slots: tuple[PriceSlot, ...]

    def cost_pence(self, kwh: Decimal) -> Decimal:
        return (self.average_inc_vat * kwh).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


def periods_for_hours(hours: float) -> int:
    periods = Decimal(str(hours)) * 2
    if periods != periods.to_integral_value() or periods <= 0:
        raise ValueError("hours must be a positive multiple of 0.5")
    return int(periods)


def _contiguous(window: tuple[PriceSlot, ...]) -> bool:
    for left, right in zip(window, window[1:]):
        if right.valid_from - left.valid_from != HALF_HOUR:
            return False
        if left.valid_to != right.valid_from:
            return False
    return True


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def cheapest_window(
    slots: list[PriceSlot],
    hours: float,
    not_before: datetime,
) -> CheapestWindow | None:
    """Lowest average inc-VAT price. An equal average keeps the earlier start."""
    count = periods_for_hours(hours)
    not_before = _utc(not_before)
    ordered = [
        PriceSlot(
            _utc(slot.valid_from),
            _utc(slot.valid_to),
            slot.value_inc_vat,
            slot.value_exc_vat,
        )
        for slot in slots
    ]
    future = sorted(
        (slot for slot in ordered if slot.valid_from >= not_before),
        key=lambda slot: slot.valid_from,
    )
    best_total: Decimal | None = None
    best: tuple[PriceSlot, ...] | None = None
    for index in range(len(future) - count + 1):
        window = tuple(future[index : index + count])
        if not _contiguous(window):
            continue
        total = sum((slot.value_inc_vat for slot in window), Decimal("0"))
        if (
            best is None
            or best_total is None
            or total < best_total
            or (total == best_total and window[0].valid_from < best[0].valid_from)
        ):
            best_total = total
            best = window
    if best is None or best_total is None:
        return None
    average = (best_total / count).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return CheapestWindow(
        start=best[0].valid_from,
        end=best[-1].valid_to,
        periods=count,
        average_inc_vat=average,
        slots=best,
    )
