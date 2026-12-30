"""Trace each payment to its submission and settlement, including sibling payments."""

import sqlalchemy as sa
from alembic import op

revision = "20261228_0062"
down_revision = "20261228_0061"
branch_labels = None
depends_on = None

LINKS = (
    ("bank_settlement_lines", "receiving_account_id", "school_payment_accounts"),
    ("fee_payments", "submission_id", "fee_payment_submissions"),
    ("fee_payments", "settlement_id", "bank_settlement_lines"),
)


def upgrade() -> None:
    op.create_unique_constraint("uq_settlement_school_id", "bank_settlement_lines", ["school_id", "id"])
    for table, column, target in LINKS:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            f"fk_{table}_{column}", table, target, ["school_id", column], ["school_id", "id"], ondelete="RESTRICT"
        )
        op.create_index(f"ix_{table}_{column}", table, [column])
    # Historical rows only identify the primary payment. Never infer siblings by reference alone.
    op.execute("""
        UPDATE fee_payments p SET submission_id = s.id FROM fee_payment_submissions s
        WHERE s.school_id = p.school_id AND s.approved_payment_id = p.id
    """)
    op.execute("""
        UPDATE fee_payments p SET settlement_id = l.id FROM bank_settlement_lines l
        WHERE l.school_id = p.school_id AND l.matched_payment_id = p.id
        AND NOT EXISTS (SELECT 1 FROM bank_settlement_lines other
            WHERE other.school_id = p.school_id AND other.matched_payment_id = p.id AND other.id <> l.id)
    """)


def downgrade() -> None:
    for table, column, _ in reversed(LINKS):
        op.drop_constraint(f"fk_{table}_{column}", table, type_="foreignkey")
        op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_column(table, column)
    op.drop_constraint("uq_settlement_school_id", "bank_settlement_lines", type_="unique")
