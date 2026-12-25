"""Add salary_structures, payroll_runs, and payslips tables with PostgreSQL RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0037"
down_revision = "20261224_0036"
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
        "salary_structures",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("base_salary_paisa", sa.BigInteger(), nullable=False),
        sa.Column("allowances_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("deductions_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("base_salary_paisa >= 0 AND allowances_paisa >= 0 AND deductions_paisa >= 0", name="ck_salary_nonneg"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_sal_staff_school", ondelete="CASCADE"),
    )
    op.create_index("ix_salary_structures_school_id", "salary_structures", ["school_id"])

    op.create_table(
        "payroll_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("period_key", sa.String(32), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="prepared"),
        sa.Column("total_net_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("prepared_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("posted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_payroll_runs_school_id_id"),
        sa.UniqueConstraint("school_id", "period_key", name="uq_payroll_runs_period"),
        sa.CheckConstraint("status IN ('prepared', 'approved', 'posted')", name="ck_payroll_run_status"),
    )
    op.create_index("ix_payroll_runs_school_id", "payroll_runs", ["school_id"])

    op.create_table(
        "payslips",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payroll_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("base_salary_paisa", sa.BigInteger(), nullable=False),
        sa.Column("allowances_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("deductions_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("unpaid_leave_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("leave_deduction_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("net_pay_paisa", sa.BigInteger(), nullable=False),
        sa.UniqueConstraint("school_id", "payroll_run_id", "staff_id", name="uq_payslips_run_staff"),
        sa.ForeignKeyConstraint(["school_id", "payroll_run_id"], ["payroll_runs.school_id", "payroll_runs.id"], name="fk_ps_run_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_ps_staff_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_payslips_school_id", "payslips", ["school_id"])

    _enable_school_rls("salary_structures")
    _enable_school_rls("payroll_runs")
    _enable_school_rls("payslips")


def downgrade() -> None:
    op.drop_table("payslips")
    op.drop_table("payroll_runs")
    op.drop_table("salary_structures")
