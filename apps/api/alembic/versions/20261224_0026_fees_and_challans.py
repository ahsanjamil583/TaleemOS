"""Add fee_rules, fee_concessions, fee_invoices, and fee_invoice_lines tables with RLS.

Revision ID: 20261224_0026
Revises: 20261224_0025
Create Date: 2026-12-25 02:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0026"
down_revision: Union[str, Sequence[str], None] = "20261224_0025"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("fee_rules", "fee_concessions", "fee_invoices", "fee_invoice_lines")


def upgrade() -> None:
    op.create_table(
        "fee_rules",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("billing_frequency", sa.String(length=32), nullable=False),
        sa.Column("class_level_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("late_fee_paisa", sa.BigInteger(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fee_rules_amount_pos"),
        sa.CheckConstraint("late_fee_paisa >= 0", name="ck_fee_rules_late_nonneg"),
        sa.CheckConstraint(
            "billing_frequency IN ('monthly', 'quarterly', 'annual', 'one_off')",
            name="ck_fee_rules_freq",
        ),
        sa.CheckConstraint(
            "category IN ('tuition', 'transport', 'computer', 'laboratory', 'examination', 'admission', 'other')",
            name="ck_fee_rules_category",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "class_level_id"],
            ["class_levels.school_id", "class_levels.id"],
            name="fk_fee_rules_class_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_rules_student_school",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_fee_rules_school_id_id"),
    )
    op.create_index("ix_fee_rules_school_id", "fee_rules", ["school_id"], unique=False)

    op.create_table(
        "fee_concessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fee_rule_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("concession_type", sa.String(length=32), nullable=False),
        sa.Column("amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paisa > 0", name="ck_fee_concessions_amount_pos"),
        sa.CheckConstraint(
            "concession_type IN ('sibling', 'scholarship', 'concession')",
            name="ck_fee_concessions_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_fee_concessions_status",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_concessions_student_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_fee_concessions_school_id_id"),
    )
    op.create_index("ix_fee_concessions_school_id", "fee_concessions", ["school_id"], unique=False)
    op.create_index("ix_fee_concessions_student_id", "fee_concessions", ["student_id"], unique=False)

    op.create_table(
        "fee_invoices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("enrolment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_number", sa.String(length=64), nullable=False),
        sa.Column("period_key", sa.String(length=32), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("subtotal_paisa", sa.BigInteger(), nullable=False),
        sa.Column("discount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("net_amount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("paid_paisa", sa.BigInteger(), nullable=False),
        sa.Column("prior_arrears_paisa", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('issued', 'partial', 'paid', 'void')",
            name="ck_fee_invoices_status",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_invoices_student_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "enrolment_id"],
            ["enrolments.school_id", "enrolments.id"],
            name="fk_fee_invoices_enr_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_fee_invoices_school_id_id"),
        sa.UniqueConstraint("school_id", "invoice_number", name="uq_fee_invoices_number"),
        sa.UniqueConstraint("school_id", "enrolment_id", "period_key", name="uq_fee_invoices_enr_period"),
    )
    op.create_index("ix_fee_invoices_school_id", "fee_invoices", ["school_id"], unique=False)
    op.create_index("ix_fee_invoices_student_id", "fee_invoices", ["student_id"], unique=False)

    op.create_table(
        "fee_invoice_lines",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invoice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("enrolment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fee_rule_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_key", sa.String(length=32), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("concession_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("gross_paisa", sa.BigInteger(), nullable=False),
        sa.Column("discount_paisa", sa.BigInteger(), nullable=False),
        sa.Column("net_paisa", sa.BigInteger(), nullable=False),
        sa.Column("paid_paisa", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "invoice_id"],
            ["fee_invoices.school_id", "fee_invoices.id"],
            name="fk_fil_invoice_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "fee_rule_id"],
            ["fee_rules.school_id", "fee_rules.id"],
            name="fk_fil_rule_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_fee_invoice_lines_school_id_id"),
        sa.UniqueConstraint(
            "school_id", "enrolment_id", "fee_rule_id", "period_key", name="uq_fee_invoice_lines_unique_charge"
        ),
    )
    op.create_index("ix_fee_invoice_lines_school_id", "fee_invoice_lines", ["school_id"], unique=False)
    op.create_index("ix_fee_invoice_lines_invoice_id", "fee_invoice_lines", ["invoice_id"], unique=False)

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

    op.drop_index("ix_fee_invoice_lines_invoice_id", table_name="fee_invoice_lines")
    op.drop_index("ix_fee_invoice_lines_school_id", table_name="fee_invoice_lines")
    op.drop_table("fee_invoice_lines")
    op.drop_index("ix_fee_invoices_student_id", table_name="fee_invoices")
    op.drop_index("ix_fee_invoices_school_id", table_name="fee_invoices")
    op.drop_table("fee_invoices")
    op.drop_index("ix_fee_concessions_student_id", table_name="fee_concessions")
    op.drop_index("ix_fee_concessions_school_id", table_name="fee_concessions")
    op.drop_table("fee_concessions")
    op.drop_index("ix_fee_rules_school_id", table_name="fee_rules")
    op.drop_table("fee_rules")
