"""Add staff_attendance_records, staff_leave_balances, staff_leave_requests, and staff_leave_days with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0033"
down_revision = "20261224_0032"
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
        "staff_attendance_records",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attendance_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("check_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("correction_reason", sa.String(300), nullable=True),
        sa.Column("corrected_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("school_id", "staff_id", "attendance_date", name="uq_staff_att_day"),
        sa.CheckConstraint("status IN ('present', 'late', 'absent', 'on_leave')", name="ck_staff_att_status"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_staff_att_staff_school", ondelete="CASCADE"),
    )
    op.create_index("ix_staff_attendance_records_school_id", "staff_attendance_records", ["school_id"])

    op.create_table(
        "staff_leave_balances",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("leave_type", sa.String(32), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("allocated_days", sa.Integer(), nullable=False, server_default="12"),
        sa.Column("used_days", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("school_id", "staff_id", "leave_type", "year", name="uq_staff_leave_bal"),
        sa.CheckConstraint("allocated_days >= 0 AND used_days >= 0", name="ck_staff_leave_bal_nonneg"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_staff_bal_staff_school", ondelete="CASCADE"),
    )
    op.create_index("ix_staff_leave_balances_school_id", "staff_leave_balances", ["school_id"])

    op.create_table(
        "staff_leave_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("leave_type", sa.String(32), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("days_count", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_staff_leave_req_school_id_id"),
        sa.CheckConstraint("end_date >= start_date", name="ck_staff_leave_req_dates"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'cancelled')", name="ck_staff_leave_req_status"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_staff_req_staff_school", ondelete="CASCADE"),
    )
    op.create_index("ix_staff_leave_requests_school_id", "staff_leave_requests", ["school_id"])

    op.create_table(
        "staff_leave_days",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("leave_request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("leave_date", sa.Date(), nullable=False),
        sa.UniqueConstraint("school_id", "staff_id", "leave_date", name="uq_staff_leave_days_unique"),
        sa.ForeignKeyConstraint(["school_id", "leave_request_id"], ["staff_leave_requests.school_id", "staff_leave_requests.id"], name="fk_staff_leave_days_req_school", ondelete="CASCADE"),
    )
    op.create_index("ix_staff_leave_days_school_id", "staff_leave_days", ["school_id"])

    _enable_school_rls("staff_attendance_records")
    _enable_school_rls("staff_leave_balances")
    _enable_school_rls("staff_leave_requests")
    _enable_school_rls("staff_leave_days")


def downgrade() -> None:
    op.drop_table("staff_leave_days")
    op.drop_table("staff_leave_requests")
    op.drop_table("staff_leave_balances")
    op.drop_table("staff_attendance_records")
