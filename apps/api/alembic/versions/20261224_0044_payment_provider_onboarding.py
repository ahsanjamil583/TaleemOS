"""Add payment_provider_bindings, payment_intents, and payment_provider_events with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0044"
down_revision = "20261224_0043"
branch_labels = None
depends_on = None


def _enable_school_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_school_isolation ON {table_name}
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table_name} TO taleemos_runtime")


def upgrade() -> None:
    op.create_table(
        "payment_provider_bindings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider_code", sa.String(32), nullable=False),
        sa.Column("account_ref", sa.String(120), nullable=False),
        sa.Column("sandbox_mode", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "provider_code", name="uq_ppb_school_provider"),
        sa.UniqueConstraint("provider_code", "account_ref", name="uq_ppb_provider_account"),
        sa.CheckConstraint("provider_code IN ('jazzcash', 'easypaisa', 'bank_sandbox')", name="ck_ppb_provider"),
    )
    op.create_index("ix_payment_provider_bindings_school_id", "payment_provider_bindings", ["school_id"])

    op.create_table(
        "payment_intents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("provider_code", sa.String(32), nullable=False),
        sa.Column("intent_ref", sa.String(80), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "intent_ref", name="uq_pi_intent_ref"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_pi_amount_pos"),
        sa.CheckConstraint("status IN ('pending', 'succeeded', 'failed', 'reversed', 'expired')", name="ck_pi_status"),
    )
    op.create_index("ix_payment_intents_school_id", "payment_intents", ["school_id"])

    op.create_table(
        "payment_provider_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider_code", sa.String(32), nullable=False),
        sa.Column("provider_event_id", sa.String(120), nullable=False),
        sa.Column("intent_ref", sa.String(80), nullable=False),
        sa.Column("event_type", sa.String(48), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("verified", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "provider_code", "provider_event_id", name="uq_ppe_unique_event"),
    )
    op.create_index("ix_payment_provider_events_school_id", "payment_provider_events", ["school_id"])

    _enable_school_rls("payment_provider_bindings")
    _enable_school_rls("payment_intents")
    _enable_school_rls("payment_provider_events")


def downgrade() -> None:
    op.drop_table("payment_provider_events")
    op.drop_table("payment_intents")
    op.drop_table("payment_provider_bindings")
