"""Batch 1 finance: school payment accounts, number sequences, and extended payment fields.

Revision ID: 20261228_0060
Revises: 20261227_0059
Create Date: 2026-12-28 19:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261228_0060"
down_revision: str | None = "20261227_0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = current_setting('app.current_school_id', true)::uuid"
ACCOUNTS = "school_payment_accounts"
SEQUENCES = "financial_number_sequences"
INVOICES = "fee_invoices"
PAYMENTS = "fee_payments"


def _apply_rls(table: str) -> None:
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def upgrade() -> None:
    op.create_table(
        ACCOUNTS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("campus_id", UUID(as_uuid=True), nullable=True),
        sa.Column("method_type", sa.String(32), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("account_title", sa.String(200), nullable=False),
        sa.Column("bank_name", sa.String(120), nullable=True),
        sa.Column("account_number", sa.String(64), nullable=True),
        sa.Column("iban", sa.String(64), nullable=True),
        sa.Column("mobile_number", sa.String(32), nullable=True),
        sa.Column("instructions_en", sa.Text(), nullable=True),
        sa.Column("instructions_ur", sa.Text(), nullable=True),
        sa.Column("qr_file_id", UUID(as_uuid=True), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_school_payment_accounts_school_id_id"),
        sa.CheckConstraint(
            "method_type IN ('bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'other')",
            name="ck_spa_method_type",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "campus_id"], ["campuses.school_id", "campuses.id"],
            name="fk_spa_campus_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "qr_file_id"], ["stored_files.school_id", "stored_files.id"],
            name="fk_spa_qr_file_school", ondelete="SET NULL",
        ),
    )
    op.create_index("ix_school_payment_accounts_school", ACCOUNTS, ["school_id"])
    _apply_rls(ACCOUNTS)

    op.create_table(
        SEQUENCES,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("seq_type", sa.String(32), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("prefix", sa.String(24), nullable=False),
        sa.Column("last_value", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("school_id", "seq_type", "period_year", name="uq_fin_seq_school_type_year"),
        sa.CheckConstraint("seq_type IN ('receipt', 'challan', 'payment_ref')", name="ck_fin_seq_type"),
        sa.CheckConstraint("last_value >= 0", name="ck_fin_seq_nonneg"),
    )
    op.create_index("ix_financial_number_sequences_school", SEQUENCES, ["school_id"])
    _apply_rls(SEQUENCES)

    op.add_column(INVOICES, sa.Column("payment_reference", sa.String(64), nullable=True))
    op.execute(
        f"CREATE UNIQUE INDEX uq_fee_invoices_payment_ref ON {INVOICES} (school_id, payment_reference) "
        "WHERE payment_reference IS NOT NULL"
    )

    op.drop_constraint("ck_fee_payments_method", PAYMENTS, type_="check")
    op.create_check_constraint(
        "ck_fee_payments_method",
        PAYMENTS,
        "payment_method IN ('cash', 'bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'cheque', 'online')",
    )
    op.drop_constraint("ck_fee_payments_status", PAYMENTS, type_="check")
    op.create_check_constraint(
        "ck_fee_payments_status",
        PAYMENTS,
        "status IN ('pending_clearance', 'confirmed', 'reversed')",
    )
    op.add_column(PAYMENTS, sa.Column("receiving_account_id", UUID(as_uuid=True), nullable=True))
    op.add_column(PAYMENTS, sa.Column("cheque_number", sa.String(64), nullable=True))
    op.add_column(PAYMENTS, sa.Column("cheque_date", sa.Date(), nullable=True))
    op.add_column(PAYMENTS, sa.Column("bank_name", sa.String(120), nullable=True))
    op.add_column(PAYMENTS, sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_fp_receiving_account_school",
        PAYMENTS,
        ACCOUNTS,
        ["school_id", "receiving_account_id"],
        ["school_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_fp_receiving_account_school", PAYMENTS, type_="foreignkey")
    op.drop_column(PAYMENTS, "cleared_at")
    op.drop_column(PAYMENTS, "bank_name")
    op.drop_column(PAYMENTS, "cheque_date")
    op.drop_column(PAYMENTS, "cheque_number")
    op.drop_column(PAYMENTS, "receiving_account_id")
    op.drop_constraint("ck_fee_payments_status", PAYMENTS, type_="check")
    op.create_check_constraint("ck_fee_payments_status", PAYMENTS, "status IN ('confirmed', 'reversed')")
    op.drop_constraint("ck_fee_payments_method", PAYMENTS, type_="check")
    op.create_check_constraint(
        "ck_fee_payments_method",
        PAYMENTS,
        "payment_method IN ('cash', 'bank_transfer', 'cheque', 'online')",
    )

    op.execute("DROP INDEX uq_fee_invoices_payment_ref")
    op.drop_column(INVOICES, "payment_reference")
    op.drop_table(SEQUENCES)
    op.drop_table(ACCOUNTS)
