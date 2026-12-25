"""Add platform plans, subscriptions, SaaS invoices, usage metrics, and school_modules with RLS.

Revision ID: 20261224_0005
Revises: 20261224_0004
Create Date: 2026-12-24 20:48:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0005"
down_revision: Union[str, Sequence[str], None] = "20261224_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("monthly_price_paisa", sa.Integer(), nullable=False),
        sa.Column("max_students", sa.Integer(), nullable=False),
        sa.Column("max_campuses", sa.Integer(), nullable=False),
        sa.Column("included_modules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    op.create_table(
        "subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("plan_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("trial_ends_on", sa.Date(), nullable=True),
        sa.Column("current_period_end", sa.Date(), nullable=True),
        sa.Column("entitlement_overrides", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id"),
    )

    op.create_table(
        "platform_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subscription_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("amount_paisa", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["subscription_id"], ["subscriptions.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number"),
    )
    op.create_index("ix_platform_invoices_school_id", "platform_invoices", ["school_id"], unique=False)
    op.create_index(
        "ix_platform_invoices_subscription_id", "platform_invoices", ["subscription_id"], unique=False
    )

    op.create_table(
        "usage_metrics",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("metric_key", sa.String(length=64), nullable=False),
        sa.Column("metric_value", sa.BigInteger(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usage_metrics_school_id", "usage_metrics", ["school_id"], unique=False)

    op.create_table(
        "school_modules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("module_key", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_school_modules_school_id_id"),
        sa.UniqueConstraint("school_id", "module_key", name="uq_school_modules_school_key"),
    )
    op.create_index("ix_school_modules_school_id", "school_modules", ["school_id"], unique=False)

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON plans, subscriptions, platform_invoices, usage_metrics, school_modules TO taleemos_runtime;"
    )
    op.execute("ALTER TABLE school_modules ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE school_modules FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY school_modules_tenant_isolation ON school_modules
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS school_modules_tenant_isolation ON school_modules;")
    op.execute("ALTER TABLE school_modules NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE school_modules DISABLE ROW LEVEL SECURITY;")
    op.execute(
        "REVOKE SELECT, INSERT, UPDATE, DELETE ON plans, subscriptions, platform_invoices, usage_metrics, school_modules FROM taleemos_runtime;"
    )
    op.drop_index("ix_school_modules_school_id", table_name="school_modules")
    op.drop_table("school_modules")
    op.drop_index("ix_usage_metrics_school_id", table_name="usage_metrics")
    op.drop_table("usage_metrics")
    op.drop_index("ix_platform_invoices_subscription_id", table_name="platform_invoices")
    op.drop_index("ix_platform_invoices_school_id", table_name="platform_invoices")
    op.drop_table("platform_invoices")
    op.drop_table("subscriptions")
    op.drop_table("plans")
