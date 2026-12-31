"""Subscription & Plan Management (Phases 1–4).

Revision ID: 20261231_0072
Revises: 20261230_0071
Create Date: 2026-12-31 00:10:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261231_0072"
down_revision = "20261230_0071"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Extend existing plans table ---
    op.add_column("plans", sa.Column("description", sa.String(length=500), nullable=True))
    op.add_column("plans", sa.Column("annual_price_paisa", sa.Integer(), nullable=True))
    op.add_column(
        "plans",
        sa.Column("trial_days", sa.Integer(), nullable=False, server_default="14"),
    )
    op.add_column(
        "plans",
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "plans",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "plans",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # --- Extend existing subscriptions table ---
    op.add_column(
        "subscriptions",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "subscriptions",
        sa.Column(
            "billing_cycle", sa.String(length=32), nullable=False, server_default="monthly"
        ),
    )
    op.add_column("subscriptions", sa.Column("current_period_start", sa.Date(), nullable=True))
    op.add_column(
        "subscriptions",
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("subscriptions", sa.Column("cancellation_reason", sa.Text(), nullable=True))
    op.add_column(
        "subscriptions",
        sa.Column("suspended_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("subscriptions", sa.Column("suspension_reason", sa.Text(), nullable=True))
    op.add_column("subscriptions", sa.Column("previous_status", sa.String(length=32), nullable=True))
    op.add_column("subscriptions", sa.Column("grace_period_ends_on", sa.Date(), nullable=True))

    # --- Extend existing platform_invoices table ---
    op.add_column(
        "platform_invoices",
        sa.Column(
            "invoice_type",
            sa.String(length=32),
            nullable=False,
            server_default="subscription",
        ),
    )
    op.add_column(
        "platform_invoices",
        sa.Column("plan_code_snapshot", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "platform_invoices",
        sa.Column("plan_name_snapshot", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "platform_invoices",
        sa.Column("original_amount_paisa", sa.Integer(), nullable=True),
    )
    op.add_column(
        "platform_invoices",
        sa.Column("discount_paisa", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "platform_invoices",
        sa.Column("paid_amount_paisa", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("platform_invoices", sa.Column("due_date", sa.Date(), nullable=True))
    op.add_column(
        "platform_invoices",
        sa.Column("billing_cycle", sa.String(length=32), nullable=True),
    )
    op.add_column("platform_invoices", sa.Column("notes", sa.Text(), nullable=True))
    op.add_column(
        "platform_invoices",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "uq_platform_invoices_idempotency_key",
        "platform_invoices",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    # --- Permanent subscription change history ---
    op.create_table(
        "subscription_changes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column(
            "previous_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "new_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("previous_plan_code", sa.String(length=64), nullable=True),
        sa.Column("new_plan_code", sa.String(length=64), nullable=True),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=True),
        sa.Column("previous_trial_ends_on", sa.Date(), nullable=True),
        sa.Column("new_trial_ends_on", sa.Date(), nullable=True),
        sa.Column("previous_period_start", sa.Date(), nullable=True),
        sa.Column("new_period_start", sa.Date(), nullable=True),
        sa.Column("previous_period_end", sa.Date(), nullable=True),
        sa.Column("new_period_end", sa.Date(), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "operator_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "invoice_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("platform_invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_subscription_changes_school_id", "subscription_changes", ["school_id"])
    op.create_index(
        "ix_subscription_changes_subscription_id", "subscription_changes", ["subscription_id"]
    )
    op.create_index("ix_subscription_changes_action_type", "subscription_changes", ["action_type"])
    op.create_index("ix_subscription_changes_created_at", "subscription_changes", ["created_at"])

    # --- Scheduled subscription changes (worker executed) ---
    op.create_table(
        "scheduled_subscription_changes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("change_type", sa.String(length=32), nullable=False),
        sa.Column(
            "target_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_scheduled_sub_changes_status_date",
        "scheduled_subscription_changes",
        ["status", "effective_date"],
    )
    op.create_index(
        "ix_scheduled_sub_changes_school_id",
        "scheduled_subscription_changes",
        ["school_id"],
    )

    # --- School owner upgrade/downgrade requests (platform-level, separate from school approvals) ---
    op.create_table(
        "subscription_change_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "current_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "requested_plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("request_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="submitted"),
        sa.Column("preferred_effective_date", sa.Date(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("owner_remarks", sa.Text(), nullable=True),
        sa.Column("admin_notes", sa.Text(), nullable=True),
        sa.Column("info_request_message", sa.Text(), nullable=True),
        sa.Column("owner_response", sa.Text(), nullable=True),
        sa.Column(
            "reviewed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "scheduled_change_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("scheduled_subscription_changes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_sub_change_requests_school_id", "subscription_change_requests", ["school_id"]
    )
    op.create_index("ix_sub_change_requests_status", "subscription_change_requests", ["status"])
    op.create_index(
        "uq_sub_change_requests_one_pending_per_school",
        "subscription_change_requests",
        ["school_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('submitted','under_review','awaiting_payment',"
            "'awaiting_information','approved','scheduled')"
        ),
    )

    # --- Platform SaaS payments (completely separate from school cashbook) ---
    op.create_table(
        "platform_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "invoice_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("platform_invoices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("payment_reference", sa.String(length=64), unique=True, nullable=False),
        sa.Column("amount_paisa", sa.Integer(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("payment_method", sa.String(length=32), nullable=False),
        sa.Column(
            "recorded_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("remarks", sa.Text(), nullable=True),
        sa.Column("is_reversal", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "reversed_payment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("platform_payments.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_platform_payments_invoice_id", "platform_payments", ["invoice_id"])
    op.create_index("ix_platform_payments_school_id", "platform_payments", ["school_id"])
    op.create_index(
        "uq_platform_payments_idempotency_key",
        "platform_payments",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    # --- Durable trial reminder deduplication ---
    op.create_table(
        "subscription_reminders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscriptions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reminder_stage", sa.String(length=16), nullable=False),
        sa.Column("target_expiry_date", sa.Date(), nullable=False),
        sa.Column(
            "recipient_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="sent"),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "subscription_id",
            "target_expiry_date",
            "reminder_stage",
            "recipient_user_id",
            name="uq_sub_reminders_dedupe",
        ),
    )
    op.create_index("ix_sub_reminders_school_id", "subscription_reminders", ["school_id"])

    # --- Platform idempotency receipts (platform-wide, separate from school RLS receipts) ---
    op.create_table(
        "platform_command_receipts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "actor_user_id",
            "operation",
            "idempotency_key",
            name="uq_platform_cmd_receipts_key",
        ),
    )

    # --- Platform-level settings (e.g. configurable expiry enforcement / grace period) ---
    op.create_table(
        "platform_settings",
        sa.Column("key", sa.String(length=64), primary_key=True),
        sa.Column(
            "value_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "updated_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )

    # --- Immutable plan versions for price & entitlement history ---
    op.create_table(
        "plan_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("monthly_price_paisa", sa.Integer(), nullable=False),
        sa.Column("annual_price_paisa", sa.Integer(), nullable=True),
        sa.Column("max_students", sa.Integer(), nullable=False),
        sa.Column("max_campuses", sa.Integer(), nullable=False),
        sa.Column("trial_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("included_modules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "changed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("plan_id", "version", name="uq_plan_versions_plan_version"),
    )


def downgrade() -> None:
    op.drop_table("plan_versions")
    op.drop_table("platform_settings")
    op.drop_table("platform_command_receipts")
    op.drop_table("subscription_reminders")
    op.drop_table("platform_payments")
    op.drop_table("subscription_change_requests")
    op.drop_table("scheduled_subscription_changes")
    op.drop_table("subscription_changes")

    op.drop_index("uq_platform_invoices_idempotency_key", table_name="platform_invoices")
    for col in (
        "idempotency_key",
        "notes",
        "billing_cycle",
        "due_date",
        "paid_amount_paisa",
        "discount_paisa",
        "original_amount_paisa",
        "plan_name_snapshot",
        "plan_code_snapshot",
        "invoice_type",
    ):
        op.drop_column("platform_invoices", col)

    for col in (
        "grace_period_ends_on",
        "previous_status",
        "suspension_reason",
        "suspended_at",
        "cancellation_reason",
        "cancelled_at",
        "current_period_start",
        "billing_cycle",
        "version",
    ):
        op.drop_column("subscriptions", col)

    for col in (
        "updated_at",
        "version",
        "display_order",
        "trial_days",
        "annual_price_paisa",
        "description",
    ):
        op.drop_column("plans", col)
