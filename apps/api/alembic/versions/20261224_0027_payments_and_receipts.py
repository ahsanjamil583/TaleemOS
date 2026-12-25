"""Add fee_payments and fee_allocations tables with PostgreSQL RLS.

Revision ID: 20261224_0027
Revises: 20261224_0026
Create Date: 2026-12-25 02:15:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0027"
down_revision: Union[str, Sequence[str], None] = "20261224_0026"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("fee_payments", "fee_allocations")


def upgrade() -> None:
    op.create_table(
        "fee_payments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_number", sa.String(length=64), nullable=False),
        sa.Column("payment_method", sa.String(length=32), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fee_payments_amount_pos"),
        sa.CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'cheque', 'online')",
            name="ck_fee_payments_method",
        ),
        sa.CheckConstraint("status IN ('confirmed', 'reversed')", name="ck_fee_payments_status"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_payments_student_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_fee_payments_school_id_id"),
        sa.UniqueConstraint("school_id", "receipt_number", name="uq_fee_payments_receipt"),
    )
    op.create_index("ix_fee_payments_school_id", "fee_payments", ["school_id"], unique=False)
    op.create_index("ix_fee_payments_student_id", "fee_payments", ["student_id"], unique=False)
    op.create_index("ix_fee_payments_payment_date", "fee_payments", ["payment_date"], unique=False)

    op.create_table(
        "fee_allocations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_line_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fee_allocations_amount_pos"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "payment_id"],
            ["fee_payments.school_id", "fee_payments.id"],
            name="fk_fa_payment_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "invoice_line_id"],
            ["fee_invoice_lines.school_id", "fee_invoice_lines.id"],
            name="fk_fa_line_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fee_allocations_school_id", "fee_allocations", ["school_id"], unique=False)
    op.create_index("ix_fee_allocations_payment_id", "fee_allocations", ["payment_id"], unique=False)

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

    op.drop_index("ix_fee_allocations_payment_id", table_name="fee_allocations")
    op.drop_index("ix_fee_allocations_school_id", table_name="fee_allocations")
    op.drop_table("fee_allocations")
    op.drop_index("ix_fee_payments_payment_date", table_name="fee_payments")
    op.drop_index("ix_fee_payments_student_id", table_name="fee_payments")
    op.drop_index("ix_fee_payments_school_id", table_name="fee_payments")
    op.drop_table("fee_payments")
