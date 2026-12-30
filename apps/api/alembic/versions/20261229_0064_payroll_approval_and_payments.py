"""Batch 2 & 3 payroll/cashbook: payroll approval tracking and salary_payments.

Revision ID: 20261229_0064
Revises: 20261229_0063
Create Date: 2026-12-29 10:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261229_0064"
down_revision: str | None = "20261229_0063"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = current_setting('app.current_school_id', true)::uuid"
RUNS = "payroll_runs"
PAYSLIPS = "payslips"
PAYMENTS = "salary_payments"
SEQUENCES = "financial_number_sequences"


def _apply_rls(table: str) -> None:
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def upgrade() -> None:
    op.add_column(RUNS, sa.Column("approved_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True))
    op.add_column(RUNS, sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(RUNS, sa.Column("paid_paisa", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column(RUNS, sa.Column("payment_status", sa.String(24), nullable=False, server_default="unpaid"))
    op.add_column(RUNS, sa.Column("legacy_review_required", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.create_check_constraint("ck_payroll_run_paid_nonneg", RUNS, "paid_paisa >= 0")
    op.create_check_constraint(
        "ck_payroll_run_payment_status", RUNS, "payment_status IN ('unpaid', 'partial', 'paid')"
    )

    op.create_unique_constraint("uq_payslips_school_id_id", PAYSLIPS, ["school_id", "id"])
    op.add_column(PAYSLIPS, sa.Column("paid_paisa", sa.BigInteger(), nullable=False, server_default="0"))
    op.add_column(PAYSLIPS, sa.Column("payment_status", sa.String(24), nullable=False, server_default="unpaid"))
    op.create_check_constraint("ck_payslip_paid_nonneg", PAYSLIPS, "paid_paisa >= 0")
    op.create_check_constraint(
        "ck_payslip_payment_status", PAYSLIPS, "payment_status IN ('unpaid', 'partial', 'paid')"
    )

    # Preserve historical posted runs without fabricating individual payment evidence; flag for review.
    op.execute("""
        UPDATE payroll_runs
        SET legacy_review_required = true
        WHERE status = 'posted'
    """)

    op.drop_constraint("ck_fin_seq_type", SEQUENCES, type_="check")
    op.create_check_constraint(
        "ck_fin_seq_type",
        SEQUENCES,
        "seq_type IN ('receipt', 'challan', 'payment_ref', 'funding_ref', 'transfer_ref', 'salary_ref')",
    )

    op.create_table(
        PAYMENTS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payroll_run_id", UUID(as_uuid=True), nullable=False),
        sa.Column("payslip_id", UUID(as_uuid=True), nullable=False),
        sa.Column("staff_id", UUID(as_uuid=True), nullable=False),
        sa.Column("financial_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("transaction_reference", sa.String(120), nullable=True),
        sa.Column("notes", sa.String(300), nullable=True),
        sa.Column("cashbook_entry_id", UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="posted"),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_salary_payments_school_id_id"),
        sa.UniqueConstraint("school_id", "reference", name="uq_salary_payments_school_ref"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_sp_amount_pos"),
        sa.CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'easypaisa', 'jazzcash', 'other')",
            name="ck_sp_method",
        ),
        sa.CheckConstraint("status IN ('posted', 'reversed')", name="ck_sp_status"),
        sa.ForeignKeyConstraint(
            ["school_id", "payroll_run_id"], ["payroll_runs.school_id", "payroll_runs.id"],
            name="fk_sp_run_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "payslip_id"], ["payslips.school_id", "payslips.id"],
            name="fk_sp_payslip_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_sp_staff_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "financial_account_id"], ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_sp_account_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "cashbook_entry_id"], ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_sp_cashbook_school", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_salary_payments_school", PAYMENTS, ["school_id"])
    op.create_index("ix_salary_payments_run", PAYMENTS, ["payroll_run_id"])
    op.create_index("ix_salary_payments_payslip", PAYMENTS, ["payslip_id"])
    op.create_index("ix_salary_payments_staff", PAYMENTS, ["staff_id"])
    op.create_index("ix_salary_payments_account", PAYMENTS, ["financial_account_id"])
    op.create_index("ix_salary_payments_date", PAYMENTS, ["payment_date"])
    _apply_rls(PAYMENTS)


def downgrade() -> None:
    op.drop_table(PAYMENTS)
    op.drop_constraint("ck_fin_seq_type", SEQUENCES, type_="check")
    op.create_check_constraint(
        "ck_fin_seq_type",
        SEQUENCES,
        "seq_type IN ('receipt', 'challan', 'payment_ref', 'funding_ref', 'transfer_ref')",
    )
    op.drop_constraint("ck_payslip_payment_status", PAYSLIPS, type_="check")
    op.drop_constraint("ck_payslip_paid_nonneg", PAYSLIPS, type_="check")
    op.drop_column(PAYSLIPS, "payment_status")
    op.drop_column(PAYSLIPS, "paid_paisa")
    op.drop_constraint("uq_payslips_school_id_id", PAYSLIPS, type_="unique")
    op.drop_constraint("ck_payroll_run_payment_status", RUNS, type_="check")
    op.drop_constraint("ck_payroll_run_paid_nonneg", RUNS, type_="check")
    op.drop_column(RUNS, "legacy_review_required", if_exists=True)
    op.drop_column(RUNS, "payment_status")
    op.drop_column(RUNS, "paid_paisa")
    op.drop_column(RUNS, "approved_at")
    op.drop_column(RUNS, "approved_by_user_id")
