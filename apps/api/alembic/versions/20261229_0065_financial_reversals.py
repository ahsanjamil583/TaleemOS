"""Batch 4 payroll/cashbook: financial_reversals and salary_reversal cashbook type.

Revision ID: 20261229_0065
Revises: 20261229_0064
Create Date: 2026-12-29 11:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261229_0065"
down_revision: str | None = "20261229_0064"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = current_setting('app.current_school_id', true)::uuid"
REVERSALS = "financial_reversals"
CASHBOOK = "cashbook_entries"


def _apply_rls(table: str) -> None:
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_tenant_isolation ON {table} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def upgrade() -> None:
    op.drop_constraint("ck_cashbook_type", CASHBOOK, type_="check")
    op.create_check_constraint(
        "ck_cashbook_type",
        CASHBOOK,
        "entry_type IN ('receipt', 'other_income', 'expense', 'refund', "
        "'opening_balance', 'owner_contribution', 'owner_loan', 'transfer_in', 'transfer_out', 'salary_reversal')",
    )

    op.create_table(
        REVERSALS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("salary_payment_id", UUID(as_uuid=True), nullable=False),
        sa.Column("original_cashbook_entry_id", UUID(as_uuid=True), nullable=False),
        sa.Column("compensating_cashbook_entry_id", UUID(as_uuid=True), nullable=False),
        sa.Column("financial_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("reversal_date", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_financial_reversals_school_id_id"),
        sa.UniqueConstraint("school_id", "salary_payment_id", name="uq_fin_rev_school_sp"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fr_amount_pos"),
        sa.ForeignKeyConstraint(
            ["school_id", "salary_payment_id"], ["salary_payments.school_id", "salary_payments.id"],
            name="fk_fr_sp_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "original_cashbook_entry_id"], ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fr_orig_cb_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "compensating_cashbook_entry_id"], ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fr_comp_cb_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "financial_account_id"], ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fr_account_school", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_financial_reversals_school", REVERSALS, ["school_id"])
    op.create_index("ix_financial_reversals_sp", REVERSALS, ["salary_payment_id"])
    op.create_index("ix_financial_reversals_date", REVERSALS, ["reversal_date"])
    _apply_rls(REVERSALS)


def downgrade() -> None:
    op.drop_table(REVERSALS)
    op.drop_constraint("ck_cashbook_type", CASHBOOK, type_="check")
    op.create_check_constraint(
        "ck_cashbook_type",
        CASHBOOK,
        "entry_type IN ('receipt', 'other_income', 'expense', 'refund', "
        "'opening_balance', 'owner_contribution', 'owner_loan', 'transfer_in', 'transfer_out')",
    )
