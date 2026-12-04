"""Initial market tables.

Revision ID: 0001
Revises:
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agile_prices",
        sa.Column("tariff_code", sa.String(length=64), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gsp", sa.String(length=1), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value_exc_vat", sa.Numeric(10, 4), nullable=False),
        sa.Column("value_inc_vat", sa.Numeric(10, 4), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("tariff_code", "valid_from"),
    )
    op.create_table(
        "system_prices",
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("settlement_period", sa.Integer(), nullable=False),
        sa.Column("system_buy_price", sa.Numeric(12, 4), nullable=False),
        sa.Column("system_sell_price", sa.Numeric(12, 4), nullable=False),
        sa.Column("net_imbalance_volume", sa.Numeric(16, 4), nullable=False),
        sa.Column("price_derivation_code", sa.String(length=8), nullable=True),
        sa.Column("settlement_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("start_time"),
    )
    op.create_table(
        "generation_outturn",
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fuel_type", sa.String(length=16), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("settlement_period", sa.Integer(), nullable=False),
        sa.Column("generation_mw", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("start_time", "fuel_type"),
    )
    op.create_table(
        "demand_outturn",
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("settlement_period", sa.Integer(), nullable=False),
        sa.Column("indo_mw", sa.Integer(), nullable=False),
        sa.Column("itsdo_mw", sa.Integer(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("start_time"),
    )


def downgrade() -> None:
    op.drop_table("demand_outturn")
    op.drop_table("generation_outturn")
    op.drop_table("system_prices")
    op.drop_table("agile_prices")
