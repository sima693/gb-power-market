"""Elexon Insights Solution: system prices, FUELHH generation, and demand.

Market Index (wholesale exchange) prices are not collected. Elexon's open
licence does not cover that series; it is owned by the power exchanges.
"""

from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.errors import CollectorError
from app.http import JsonClient
from app.settlement import parse_api_datetime


def _money(value: object) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _mw(value: object) -> int:
    return int(Decimal(str(value)).to_integral_value(rounding=ROUND_HALF_UP))


def _period(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise CollectorError(f"Settlement period {value!r} is not a number")
    period = int(value)
    if not 1 <= period <= 50:
        raise CollectorError(f"Settlement period {period} is outside 1-50")
    return period


def _data(payload: dict) -> list:
    if "data" not in payload:
        raise CollectorError("Elexon response has no data list")
    data = payload["data"]
    if not isinstance(data, list):
        raise CollectorError("Elexon data field is not a list")
    return data


def _run_at(value: datetime | None) -> datetime:
    return value if value is not None else datetime.min.replace(tzinfo=UTC)


def parse_system_prices(payload: dict, fetched_at: datetime) -> list[dict]:
    """Keep the latest settlement run when a period appears more than once.

    startTime is stored as published. It is not recomputed from the period
    number, because period 1 in summer starts at 23:00 UTC the evening before.
    """
    rows: dict[datetime, dict] = {}
    try:
        for item in _data(payload):
            start = parse_api_datetime(item["startTime"])
            run_at = (
                parse_api_datetime(item["createdDateTime"]) if item.get("createdDateTime") else None
            )
            row = {
                "start_time": start,
                "settlement_date": date.fromisoformat(item["settlementDate"]),
                "settlement_period": _period(item["settlementPeriod"]),
                "system_buy_price": _money(item["systemBuyPrice"]),
                "system_sell_price": _money(item["systemSellPrice"]),
                "net_imbalance_volume": _money(item["netImbalanceVolume"]),
                "price_derivation_code": item.get("priceDerivationCode"),
                "settlement_run_at": run_at,
                "fetched_at": fetched_at,
            }
            current = rows.get(start)
            if current is None or _run_at(run_at) >= _run_at(current["settlement_run_at"]):
                rows[start] = row
    except CollectorError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectorError(f"Could not parse system prices: {exc}") from exc
    return list(rows.values())


def parse_generation(payload: dict, fetched_at: datetime) -> list[dict]:
    rows: dict[tuple[datetime, str], dict] = {}
    try:
        for item in _data(payload):
            start = parse_api_datetime(item["startTime"])
            fuel_type = str(item["fuelType"])
            rows[(start, fuel_type)] = {
                "start_time": start,
                "fuel_type": fuel_type,
                "settlement_date": date.fromisoformat(item["settlementDate"]),
                "settlement_period": _period(item["settlementPeriod"]),
                "generation_mw": _mw(item["generation"]),
                "fetched_at": fetched_at,
            }
    except CollectorError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectorError(f"Could not parse generation: {exc}") from exc
    return list(rows.values())


def parse_demand(payload: dict, fetched_at: datetime) -> list[dict]:
    rows: dict[datetime, dict] = {}
    try:
        for item in _data(payload):
            start = parse_api_datetime(item["startTime"])
            rows[start] = {
                "start_time": start,
                "settlement_date": date.fromisoformat(item["settlementDate"]),
                "settlement_period": _period(item["settlementPeriod"]),
                "indo_mw": _mw(item["initialDemandOutturn"]),
                "itsdo_mw": _mw(item["initialTransmissionSystemDemandOutturn"]),
                "fetched_at": fetched_at,
            }
    except CollectorError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectorError(f"Could not parse demand: {exc}") from exc
    return list(rows.values())


class ElexonCollector:
    def __init__(self, client: JsonClient) -> None:
        self.client = client

    def fetch_day(self, settlement_date: date) -> dict:
        day = settlement_date.isoformat()
        window = {
            "settlementDateFrom": day,
            "settlementDateTo": day,
            "format": "json",
        }
        return {
            "prices": self.client.get_json(
                f"/balancing/settlement/system-prices/{day}",
                {"format": "json"},
            ),
            "demand": self.client.get_json("/demand/outturn", window),
            "generation": self.client.get_json("/datasets/FUELHH", window),
        }
