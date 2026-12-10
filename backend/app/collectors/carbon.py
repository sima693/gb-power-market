"""Regional carbon-intensity forecasts from the Carbon Intensity API.

Free, no key, licensed CC BY 4.0 (api.carbonintensity.org.uk). One request
per region returns about 48 hours of half-hourly forecasts in gCO2/kWh.
"""

from datetime import UTC, datetime

from app.errors import CollectorError
from app.http import JsonClient
from app.settlement import floor_half_hour, parse_api_datetime


def _stamp(value: datetime) -> str:
    return floor_half_hour(value).astimezone(UTC).strftime("%Y-%m-%dT%H:%MZ")


def _region_block(payload: dict) -> dict:
    """The live API returns `data` as one object; the docs show a one-item list."""
    data = payload.get("data")
    if isinstance(data, list):
        if not data:
            raise CollectorError("Carbon Intensity response had no region data")
        data = data[0]
    if not isinstance(data, dict):
        raise CollectorError("Carbon Intensity response had an unexpected shape")
    return data


def parse_carbon(payload: dict, fetched_at: datetime) -> list[dict]:
    block = _region_block(payload)
    try:
        region_id = int(block["regionid"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectorError("Carbon Intensity response had no regionid") from exc
    rows = []
    for period in block.get("data", []):
        intensity = period.get("intensity") or {}
        forecast = intensity.get("forecast")
        if forecast is None:
            continue
        rows.append(
            {
                "region_id": region_id,
                "start_time": parse_api_datetime(period["from"]),
                "end_time": parse_api_datetime(period["to"]),
                "forecast_g_per_kwh": int(forecast),
                "intensity_index": str(intensity.get("index") or "")[:16],
                "fetched_at": fetched_at,
            }
        )
    return rows


class CarbonCollector:
    def __init__(self, client: JsonClient) -> None:
        self.client = client

    def fetch_forecast(self, region_id: int, start: datetime) -> dict:
        return self.client.get_json(
            f"/regional/intensity/{_stamp(start)}/fw48h/regionid/{region_id}"
        )
