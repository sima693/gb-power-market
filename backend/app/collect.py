"""Pull Agile prices and Elexon market data.

Re-running this is safe. Each series is upserted on its natural key, so a
second run updates the row instead of inserting a duplicate.

Examples:
  python -m app.collect --source all
  python -m app.collect --source octopus --region C
  python -m app.collect --source elexon --from-date 2026-12-02 --to-date 2026-12-03
  python -m app.collect --source carbon --region all

After Agile prices are collected, confirmed price alerts are emailed (when
EMAIL_BACKEND is set). Each subscriber gets at most one email per day.
"""

import argparse
import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session, sessionmaker

from app.alerts import alerts_enabled, build_sender, send_due_alerts
from app.collectors.carbon import CarbonCollector
from app.collectors.elexon import ElexonCollector
from app.collectors.octopus import OctopusCollector
from app.config import Settings
from app.db import build_session_factory
from app.errors import CollectorError
from app.http import JsonClient
from app.regions import GSP_GROUPS, carbon_region_id, parse_gsp
from app.services.ingest import (
    store_agile,
    store_carbon,
    store_demand,
    store_generation,
    store_system_prices,
)
from app.settlement import agile_query_window, as_london, default_settlement_dates

logger = logging.getLogger("gbpower.collect")


def collect_octopus(
    factory: sessionmaker[Session],
    settings: Settings,
    regions: list[str],
    now: datetime,
) -> bool:
    """Collect every region. The product catalogue is read once.

    Returns True when any region failed. One failure does not skip the rest.
    """
    start, end = agile_query_window(now)
    failed = False
    try:
        with JsonClient(settings.octopus_base_url) as client:
            collector = OctopusCollector(client, settings.agile_product_code)
            product = collector.resolve_product()
            for gsp in regions:
                try:
                    tariff, payload = collector.fetch_rates(gsp, start, end, product=product)
                    with factory() as session:
                        count = store_agile(session, payload, tariff, gsp)
                    logger.info(
                        "Agile %s: upserted %s half-hours (%s to %s)",
                        tariff,
                        count,
                        start,
                        end,
                    )
                except CollectorError as exc:
                    logger.error("Agile region %s: %s", gsp, exc)
                    failed = True
    except CollectorError as exc:
        logger.error("%s", exc)
        return True
    return failed


def collect_elexon(session: Session, settings: Settings, start: date, end: date) -> None:
    with JsonClient(settings.elexon_base_url) as client:
        collector = ElexonCollector(client)
        day = start
        while day <= end:
            bundle = collector.fetch_day(day)
            prices = store_system_prices(session, bundle["prices"])
            demand = store_demand(session, bundle["demand"])
            generation = store_generation(session, bundle["generation"])
            logger.info(
                "%s: system prices=%s demand=%s generation rows=%s",
                day,
                prices,
                demand,
                generation,
            )
            day += timedelta(days=1)


def collect_carbon(
    factory: sessionmaker[Session],
    settings: Settings,
    regions: list[str],
    now: datetime,
) -> bool:
    """48-hour carbon forecast for each region. Returns True when any region failed."""
    failed = False
    try:
        with JsonClient(settings.carbon_base_url) as client:
            collector = CarbonCollector(client)
            for gsp in regions:
                try:
                    payload = collector.fetch_forecast(carbon_region_id(gsp), now)
                    with factory() as session:
                        count = store_carbon(session, payload)
                    logger.info("Carbon %s: upserted %s half-hours", gsp, count)
                except CollectorError as exc:
                    logger.error("Carbon region %s: %s", gsp, exc)
                    failed = True
    except CollectorError as exc:
        logger.error("%s", exc)
        return True
    return failed


def run_alerts(factory: sessionmaker[Session], settings: Settings, now: datetime) -> None:
    """Email confirmed subscribers about cheap prices. Never fails collection."""
    if not alerts_enabled(settings):
        return
    sender = build_sender(settings)
    if sender is None:
        return
    try:
        with factory() as session:
            sent = send_due_alerts(session, sender, settings, now)
        logger.info("Price alerts: sent %s", sent)
    except Exception:
        logger.exception("Price alerts failed")


def resolve_regions(argument: str | None, default_gsp: str) -> list[str]:
    """One GSP letter, or every letter when the argument is `all`."""
    if argument is None or argument.strip() == "":
        return [parse_gsp(default_gsp)]
    if argument.strip().lower() == "all":
        return sorted(GSP_GROUPS)
    return [parse_gsp(argument)]


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Collect GB power market data")
    parser.add_argument("--source", choices=("octopus", "elexon", "carbon", "all"), default="all")
    parser.add_argument("--region", help="GSP letter, or 'all'. Defaults to DEFAULT_GSP.")
    parser.add_argument("--from-date", type=date.fromisoformat, dest="from_date")
    parser.add_argument("--to-date", type=date.fromisoformat, dest="to_date")
    args = parser.parse_args(argv)

    settings = Settings()
    try:
        regions = resolve_regions(args.region, settings.default_gsp)
    except ValueError as exc:
        logger.error("%s", exc)
        return 2

    today = as_london(datetime.now(UTC)).date()
    start = args.from_date or default_settlement_dates(today)[0]
    end = args.to_date or default_settlement_dates(today)[1]
    if start > end:
        logger.error("--from-date is after --to-date")
        return 2

    engine, factory = build_session_factory(settings)
    failed = False
    try:
        if args.source in ("octopus", "all"):
            failed = collect_octopus(factory, settings, regions, datetime.now(UTC))
            run_alerts(factory, settings, datetime.now(UTC))
        if args.source == "carbon" or (args.source == "all" and settings.collect_carbon):
            failed = collect_carbon(factory, settings, regions, datetime.now(UTC)) or failed
        if args.source in ("elexon", "all"):
            try:
                with factory() as session:
                    collect_elexon(session, settings, start, end)
            except CollectorError as exc:
                logger.error("%s", exc)
                failed = True
    finally:
        engine.dispose()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
