"""Tables.

The primary key of each table includes its time column. That is what makes
a re-run an update rather than a second insert, and it is also what Timescale
requires of a hypertable.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Date, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.types import UtcDateTime


class Base(DeclarativeBase):
    pass


class AgilePrice(Base):
    """Half-hourly Octopus Agile unit rate, in pence per kWh."""

    __tablename__ = "agile_prices"

    tariff_code: Mapped[str] = mapped_column(String(64), primary_key=True)
    valid_from: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    gsp: Mapped[str] = mapped_column(String(1), nullable=False)
    valid_to: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    value_exc_vat: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    value_inc_vat: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class SystemPrice(Base):
    """Official imbalance price for one settlement period, in £/MWh.

    This is Elexon's system buy and sell price (DISEBSP), not the power-exchange
    market index. The exchange series is outside the BMRS open licence.
    """

    __tablename__ = "system_prices"

    start_time: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_period: Mapped[int] = mapped_column(Integer, nullable=False)
    system_buy_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    system_sell_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    net_imbalance_volume: Mapped[Decimal] = mapped_column(Numeric(16, 4), nullable=False)
    price_derivation_code: Mapped[str | None] = mapped_column(String(8))
    settlement_run_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class GenerationOutturn(Base):
    """Average MW by fuel type for one settlement period (FUELHH)."""

    __tablename__ = "generation_outturn"

    start_time: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    fuel_type: Mapped[str] = mapped_column(String(16), primary_key=True)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_period: Mapped[int] = mapped_column(Integer, nullable=False)
    generation_mw: Mapped[int] = mapped_column(Integer, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class DemandOutturn(Base):
    """Initial national demand (INDO) and transmission-system demand (ITSDO), in MW."""

    __tablename__ = "demand_outturn"

    start_time: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_period: Mapped[int] = mapped_column(Integer, nullable=False)
    indo_mw: Mapped[int] = mapped_column(Integer, nullable=False)
    itsdo_mw: Mapped[int] = mapped_column(Integer, nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class CarbonIntensity(Base):
    """Forecast grid carbon intensity for one region and half-hour, in gCO2/kWh."""

    __tablename__ = "carbon_intensity"

    region_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    start_time: Mapped[datetime] = mapped_column(UtcDateTime, primary_key=True)
    end_time: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    forecast_g_per_kwh: Mapped[int] = mapped_column(Integer, nullable=False)
    intensity_index: Mapped[str] = mapped_column(String(16), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)


class AlertSubscription(Base):
    """One email address asking to hear about cheap prices in one region.

    Only what the alert needs is kept. The token is stored as a SHA-256 hash,
    so a leaked table cannot be used to confirm or cancel anyone's alert.
    Unsubscribing deletes the row; unconfirmed rows are purged after 48 hours.
    """

    __tablename__ = "alert_subscriptions"
    __table_args__ = (UniqueConstraint("email", name="uq_alert_subscriptions_email"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    gsp: Mapped[str] = mapped_column(String(1), nullable=False)
    threshold_pence: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    confirmation_sent_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(UtcDateTime)
    last_alerted_for: Mapped[date | None] = mapped_column(Date)
