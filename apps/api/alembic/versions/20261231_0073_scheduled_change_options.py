"""Scheduled subscription change options, version guard, and retry backoff.

Revision ID: 20261231_0073
Revises: 20261231_0072
Create Date: 2026-12-31 00:25:00.000000
"""

from alembic import op
import sqlalchemy as sa

revision = "20261231_0073"
down_revision = "20261231_0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column(
            "keep_current_status",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column("target_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column(
            "billing_method",
            sa.String(length=32),
            nullable=False,
            server_default="no_invoice",
        ),
    )
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column("expected_subscription_version", sa.Integer(), nullable=True),
    )
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
    )
    op.add_column(
        "scheduled_subscription_changes",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    for col in (
        "next_attempt_at",
        "max_attempts",
        "expected_subscription_version",
        "billing_method",
        "target_status",
        "keep_current_status",
    ):
        op.drop_column("scheduled_subscription_changes", col)
