"""Octopus Agile unit rates. The product catalogue needs no API key."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.errors import CollectorError
from app.http import JsonClient
from app.regions import agile_tariff_code
from app.settlement import parse_api_datetime


def _pence(value: object) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def select_agile_import_product(catalogue: dict) -> str:
    """Current household Agile import product.

    Octopus retires product codes. Outgoing (export) tariffs and closed
    products share the word Agile, so the filter is stricter than a name match.
    """
    candidates = []
    for product in catalogue.get("results", []):
        code = product.get("code") or ""
        if product.get("direction") != "IMPORT":
            continue
        if "AGILE" not in code or "OUTGOING" in code:
            continue
        if product.get("available_to") is not None:
            continue
        if product.get("is_business"):
            continue
        candidates.append(product)
    if not candidates:
        raise CollectorError("No current Agile import product in the catalogue")
    candidates.sort(key=lambda product: product.get("available_from") or "")
    return candidates[-1]["code"]


def parse_agile_rates(
    payload: dict,
    tariff_code: str,
    gsp: str,
    fetched_at: datetime,
) -> list[dict]:
    """One row per (tariff, valid_from). A repeated slot in the payload keeps the last copy."""
    if "results" not in payload:
        raise CollectorError("Octopus response has no results list")
    rows: dict[tuple[str, datetime], dict] = {}
    try:
        for item in payload["results"]:
            valid_from = parse_api_datetime(item["valid_from"])
            if not item.get("valid_to"):
                raise CollectorError(f"Agile slot at {item.get('valid_from')} has no valid_to")
            valid_to = parse_api_datetime(item["valid_to"])
            rows[(tariff_code, valid_from)] = {
                "tariff_code": tariff_code,
                "gsp": gsp,
                "valid_from": valid_from,
                "valid_to": valid_to,
                "value_exc_vat": _pence(item["value_exc_vat"]),
                "value_inc_vat": _pence(item["value_inc_vat"]),
                "fetched_at": fetched_at,
            }
    except CollectorError:
        raise
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectorError(f"Could not parse Agile rates: {exc}") from exc
    return list(rows.values())


class OctopusCollector:
    def __init__(self, client: JsonClient, product_code: str) -> None:
        self.client = client
        self.product_code = product_code

    def resolve_product(self) -> str:
        if self.product_code != "auto":
            return self.product_code
        catalogue = self.client.get_paginated("/products/", {"page_size": 100})
        return select_agile_import_product(catalogue)

    def fetch_rates(
        self,
        gsp: str,
        period_from: datetime,
        period_to: datetime,
        product: str | None = None,
    ) -> tuple[str, dict]:
        # Pass a product resolved once per run. Otherwise every region asks
        # /products/ again.
        product = product or self.resolve_product()
        tariff = agile_tariff_code(product, gsp)
        path = f"/products/{product}/electricity-tariffs/{tariff}/standard-unit-rates/"
        payload = self.client.get_paginated(
            path,
            {
                "period_from": _stamp(period_from),
                "period_to": _stamp(period_to),
                "page_size": 1500,
            },
        )
        return tariff, payload
