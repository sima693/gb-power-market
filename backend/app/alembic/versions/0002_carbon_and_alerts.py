"""Carbon intensity forecasts and price-alert subscriptions.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "carbon_intensity",
        sa.Column("region_id", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("forecast_g_per_kwh", sa.Integer(), nullable=False),
        sa.Column("intensity_index", sa.String(length=16), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("region_id", "start_time"),
    )
    op.create_table(
        "alert_subscriptions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("gsp", sa.String(length=1), nullable=False),
        sa.Column("threshold_pence", sa.Numeric(8, 3), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmation_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_alerted_for", sa.Date(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_alert_subscriptions_email"),
    )
    op.create_index("ix_alert_subscriptions_token_hash", "alert_subscriptions", ["token_hash"])


def downgrade() -> None:
    op.drop_index("ix_alert_subscriptions_token_hash", table_name="alert_subscriptions")
    op.drop_table("alert_subscriptions")
    op.drop_table("carbon_intensity")
