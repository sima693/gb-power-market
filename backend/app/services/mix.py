"""Shape FUELHH rows into one record per settlement period."""

from collections import defaultdict
from datetime import datetime

from app.fuels import fuel_kind, fuel_label
from app.models import GenerationOutturn


def generation_periods(rows: list[GenerationOutturn]) -> list[dict]:
    grouped: dict[datetime, list[GenerationOutturn]] = defaultdict(list)
    for row in rows:
        grouped[row.start_time].append(row)

    periods = []
    for start_time in sorted(grouped):
        items = sorted(grouped[start_time], key=lambda row: row.fuel_type)
        fuels = []
        generation_mw = 0
        storage_mw = 0
        net_interconnector_mw = 0
        for item in items:
            kind = fuel_kind(item.fuel_type)
            fuels.append(
                {
                    "fuel_type": item.fuel_type,
                    "label": fuel_label(item.fuel_type),
                    "generation_mw": item.generation_mw,
                    "kind": kind,
                }
            )
            if kind == "generation":
                generation_mw += item.generation_mw
            elif kind == "storage":
                storage_mw += item.generation_mw
            else:
                net_interconnector_mw += item.generation_mw
        first = items[0]
        periods.append(
            {
                "settlement_date": first.settlement_date,
                "settlement_period": first.settlement_period,
                "start_time": start_time,
                "fuels": fuels,
                "generation_mw": generation_mw,
                "storage_mw": storage_mw,
                "net_interconnector_mw": net_interconnector_mw,
            }
        )
    return periods
