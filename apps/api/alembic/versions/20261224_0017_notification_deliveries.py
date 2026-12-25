"""Add notification_deliveries and provider_callback_events tables with PostgreSQL RLS.

Revision ID: 20261224_0017
Revises: 20261224_0016
Create Date: 2026-12-25 00:10:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0017"
down_revision: Union[str, Sequence[str], None] = "20261224_0016"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("notification_deliveries", "provider_callback_events")


def upgrade() -> None:
    op.create_table(
        "notification_deliveries",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("outbox_event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("purpose", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("recipient_ref", sa.String(length=255), nullable=False),
        sa.Column("rendered_body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("provider_ref", sa.String(length=128), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_notification_deliveries_channel",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'delivered', 'failed', 'unknown', 'cancelled', 'operator_review')",
            name="ck_notification_deliveries_status",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_nd_guardian_school",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_notification_deliveries_school_id_id"),
        sa.UniqueConstraint(
            "school_id",
            "outbox_event_id",
            "guardian_id",
            "purpose",
            name="uq_notification_deliveries_logical",
        ),
    )
    op.create_index("ix_notification_deliveries_school_id", "notification_deliveries", ["school_id"], unique=False)
    op.create_index("ix_notification_deliveries_outbox_event_id", "notification_deliveries", ["outbox_event_id"], unique=False)
    op.create_index("ix_notification_deliveries_guardian_id", "notification_deliveries", ["guardian_id"], unique=False)
    op.create_index("ix_notification_deliveries_provider_ref", "notification_deliveries", ["provider_ref"], unique=False)

    op.create_table(
        "provider_callback_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("delivery_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider_event_id", sa.String(length=128), nullable=False),
        sa.Column("provider_ref", sa.String(length=128), nullable=False),
        sa.Column("event_status", sa.String(length=32), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "provider_event_id", name="uq_provider_callback_events_id"),
    )
    op.create_index("ix_provider_callback_events_school_id", "provider_callback_events", ["school_id"], unique=False)

    for table in SCHOOL_OWNED_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
                current_setting('app.current_school_id', true) IS NOT NULL
                AND current_setting('app.current_school_id', true) <> ''
                AND school_id = current_setting('app.current_school_id', true)::uuid
            )
            WITH CHECK (
                current_setting('app.current_school_id', true) IS NOT NULL
                AND current_setting('app.current_school_id', true) <> ''
                AND school_id = current_setting('app.current_school_id', true)::uuid
            )
            """
        )


def downgrade() -> None:
    for table in reversed(SCHOOL_OWNED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON {table} FROM taleemos_runtime")

    op.drop_index("ix_provider_callback_events_school_id", table_name="provider_callback_events")
    op.drop_table("provider_callback_events")
    op.drop_index("ix_notification_deliveries_provider_ref", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_guardian_id", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_outbox_event_id", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_school_id", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
