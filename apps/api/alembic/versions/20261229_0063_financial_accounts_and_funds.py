"""Batch 1 payroll/cashbook: financial accounts, contributions, transfers, and permissions.

Revision ID: 20261229_0063
Revises: 20261228_0062
Create Date: 2026-12-29 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "20261229_0063"
down_revision: str | None = "20261228_0062"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SAME_SCHOOL = "school_id = current_setting('app.current_school_id', true)::uuid"
ACCOUNTS = "financial_accounts"
CONTRIBUTIONS = "financial_contributions"
TRANSFERS = "financial_account_transfers"
CASHBOOK = "cashbook_entries"
SEQUENCES = "financial_number_sequences"

NEW_OWNER_PERMS = (
    "payroll.manage",
    "payroll.prepare",
    "payroll.approve",
    "payroll.pay",
    "payroll.reverse",
    "finance.accounts.manage",
    "finance.funds.add",
    "finance.transfer",
    "finance.overdraft.manage",
)
NEW_ACCOUNTANT_PERMS = (
    "payroll.prepare",
    "finance.transfer",
)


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
        sa.Column("account_type", sa.String(32), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("receiving_account_id", UUID(as_uuid=True), nullable=True),
        sa.Column("account_number", sa.String(64), nullable=True),
        sa.Column("bank_name", sa.String(120), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_financial_accounts_school_id_id"),
        sa.UniqueConstraint("school_id", "name", name="uq_financial_accounts_school_name"),
        sa.CheckConstraint(
            "account_type IN ('cash', 'bank', 'easypaisa', 'jazzcash', 'other')",
            name="ck_fa_account_type",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "campus_id"], ["campuses.school_id", "campuses.id"],
            name="fk_fa_campus_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "receiving_account_id"],
            ["school_payment_accounts.school_id", "school_payment_accounts.id"],
            name="fk_fa_receiving_account_school", ondelete="SET NULL",
        ),
    )
    op.create_index("ix_financial_accounts_school", ACCOUNTS, ["school_id"])
    _apply_rls(ACCOUNTS)

    op.create_unique_constraint("uq_cashbook_entries_school_id_id", CASHBOOK, ["school_id", "id"])
    op.add_column(CASHBOOK, sa.Column("financial_account_id", UUID(as_uuid=True), nullable=True))
    op.create_index("ix_cashbook_entries_financial_account_id", CASHBOOK, ["financial_account_id"])
    op.create_foreign_key(
        "fk_cashbook_financial_account_school",
        CASHBOOK,
        ACCOUNTS,
        ["school_id", "financial_account_id"],
        ["school_id", "id"],
        ondelete="RESTRICT",
    )
    op.drop_constraint("ck_cashbook_type", CASHBOOK, type_="check")
    op.create_check_constraint(
        "ck_cashbook_type",
        CASHBOOK,
        "entry_type IN ('receipt', 'other_income', 'expense', 'refund', "
        "'opening_balance', 'owner_contribution', 'owner_loan', 'transfer_in', 'transfer_out')",
    )

    op.drop_constraint("ck_fin_seq_type", SEQUENCES, type_="check")
    op.create_check_constraint(
        "ck_fin_seq_type",
        SEQUENCES,
        "seq_type IN ('receipt', 'challan', 'payment_ref', 'funding_ref', 'transfer_ref')",
    )

    op.create_table(
        CONTRIBUTIONS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("campus_id", UUID(as_uuid=True), nullable=True),
        sa.Column("financial_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column("entry_type", sa.String(32), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("cashbook_entry_id", UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_financial_contributions_school_id_id"),
        sa.UniqueConstraint("school_id", "reference", name="uq_financial_contributions_school_ref"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fc_amount_pos"),
        sa.CheckConstraint(
            "entry_type IN ('opening_balance', 'owner_contribution', 'owner_loan', 'other_income')",
            name="ck_fc_entry_type",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "campus_id"], ["campuses.school_id", "campuses.id"],
            name="fk_fc_campus_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "financial_account_id"], ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fc_account_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "cashbook_entry_id"], ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fc_cashbook_school", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_financial_contributions_school", CONTRIBUTIONS, ["school_id"])
    op.create_index("ix_financial_contributions_account", CONTRIBUTIONS, ["financial_account_id"])
    op.create_index("ix_financial_contributions_date", CONTRIBUTIONS, ["entry_date"])
    _apply_rls(CONTRIBUTIONS)

    op.create_table(
        TRANSFERS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("from_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column("to_account_id", UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("transfer_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(64), nullable=False),
        sa.Column("description", sa.String(300), nullable=False),
        sa.Column("created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_fat_school_id_id"),
        sa.UniqueConstraint("school_id", "reference", name="uq_fat_school_ref"),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fat_amount_pos"),
        sa.CheckConstraint("from_account_id <> to_account_id", name="ck_fat_distinct_accounts"),
        sa.ForeignKeyConstraint(
            ["school_id", "from_account_id"], ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fat_from_account_school", ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "to_account_id"], ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fat_to_account_school", ondelete="RESTRICT",
        ),
    )
    op.create_index("ix_financial_account_transfers_school", TRANSFERS, ["school_id"])
    op.create_index("ix_financial_account_transfers_from", TRANSFERS, ["from_account_id"])
    op.create_index("ix_financial_account_transfers_to", TRANSFERS, ["to_account_id"])
    op.create_index("ix_financial_account_transfers_date", TRANSFERS, ["transfer_date"])
    _apply_rls(TRANSFERS)

    for role_code, perms in (("owner", NEW_OWNER_PERMS), ("accountant", NEW_ACCOUNTANT_PERMS)):
        for pkey in perms:
            op.execute(
                f"""
                INSERT INTO role_permissions (id, school_id, role_id, permission_key)
                SELECT gen_random_uuid(), r.school_id, r.id, '{pkey}'
                FROM roles r
                WHERE r.code = '{role_code}' AND r.is_system = true
                ON CONFLICT (school_id, role_id, permission_key) DO NOTHING
                """
            )


def downgrade() -> None:
    op.execute(
        f"DELETE FROM role_permissions WHERE permission_key IN ({', '.join(repr(p) for p in NEW_OWNER_PERMS)})"
    )
    op.drop_table(TRANSFERS)
    op.drop_table(CONTRIBUTIONS)
    op.drop_constraint("ck_fin_seq_type", SEQUENCES, type_="check")
    op.create_check_constraint(
        "ck_fin_seq_type", SEQUENCES, "seq_type IN ('receipt', 'challan', 'payment_ref')"
    )
    op.drop_constraint("ck_cashbook_type", CASHBOOK, type_="check")
    op.create_check_constraint(
        "ck_cashbook_type",
        CASHBOOK,
        "entry_type IN ('receipt', 'other_income', 'expense', 'refund')",
    )
    op.drop_constraint("fk_cashbook_financial_account_school", CASHBOOK, type_="foreignkey")
    op.drop_index("ix_cashbook_entries_financial_account_id", table_name=CASHBOOK)
    op.drop_column(CASHBOOK, "financial_account_id")
    op.drop_constraint("uq_cashbook_entries_school_id_id", CASHBOOK, type_="unique")
    op.drop_table(ACCOUNTS)
