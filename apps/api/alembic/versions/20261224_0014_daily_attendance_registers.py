"""Add daily attendance registers, marks, revisions, and student leave requests with PostgreSQL RLS.

Revision ID: 20261224_0014
Revises: 20261224_0013
Create Date: 2026-12-24 23:55:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0014"
down_revision: Union[str, Sequence[str], None] = "20261224_0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = (
    "student_leave_requests",
    "attendance_registers",
    "attendance_marks",
    "attendance_revisions",
)


def upgrade() -> None:
    op.create_table(
        "student_leave_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("ends_on >= starts_on", name="ck_student_leave_dates"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_student_leave_status"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_student_leave_student_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_student_leave_requests_school_id_id"),
    )
    op.create_index("ix_student_leave_requests_school_id", "student_leave_requests", ["school_id"], unique=False)
    op.create_index("ix_student_leave_requests_student_id", "student_leave_requests", ["student_id"], unique=False)

    op.create_table(
        "attendance_registers",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("register_date", sa.Date(), nullable=False),
        sa.Column("slot_key", sa.String(length=32), nullable=False),
        sa.Column("roster_version", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("policy_mode", sa.String(length=16), nullable=False),
        sa.Column("notify_on_submit", sa.Boolean(), nullable=False),
        sa.Column("late_cutoff_minutes", sa.Integer(), nullable=False),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("confirmed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("state IN ('submitted', 'confirmed', 'corrected')", name="ck_attendance_registers_state"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_attendance_registers_section_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["confirmed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_attendance_registers_school_id_id"),
        sa.UniqueConstraint(
            "school_id", "section_id", "register_date", "slot_key", name="uq_attendance_registers_slot"
        ),
    )
    op.create_index("ix_attendance_registers_school_id", "attendance_registers", ["school_id"], unique=False)
    op.create_index("ix_attendance_registers_section_id", "attendance_registers", ["section_id"], unique=False)
    op.create_index("ix_attendance_registers_register_date", "attendance_registers", ["register_date"], unique=False)

    op.create_table(
        "attendance_marks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("register_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("enrolment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=8), nullable=False),
        sa.Column("minutes_late", sa.Integer(), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('P', 'A', 'L', 'LV', 'H')", name="ck_attendance_marks_status"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "register_id"],
            ["attendance_registers.school_id", "attendance_registers.id"],
            name="fk_attendance_marks_register_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "enrolment_id"],
            ["enrolments.school_id", "enrolments.id"],
            name="fk_attendance_marks_enrolment_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_attendance_marks_student_school",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_attendance_marks_school_id_id"),
        sa.UniqueConstraint(
            "school_id", "register_id", "enrolment_id", name="uq_attendance_marks_register_enrolment"
        ),
    )
    op.create_index("ix_attendance_marks_school_id", "attendance_marks", ["school_id"], unique=False)
    op.create_index("ix_attendance_marks_register_id", "attendance_marks", ["register_id"], unique=False)
    op.create_index("ix_attendance_marks_student_id", "attendance_marks", ["student_id"], unique=False)

    op.create_table(
        "attendance_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("register_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("changes", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "register_id"],
            ["attendance_registers.school_id", "attendance_registers.id"],
            name="fk_attendance_revisions_register_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_attendance_revisions_school_id", "attendance_revisions", ["school_id"], unique=False)
    op.create_index("ix_attendance_revisions_register_id", "attendance_revisions", ["register_id"], unique=False)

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

    op.drop_index("ix_attendance_revisions_register_id", table_name="attendance_revisions")
    op.drop_index("ix_attendance_revisions_school_id", table_name="attendance_revisions")
    op.drop_table("attendance_revisions")
    op.drop_index("ix_attendance_marks_student_id", table_name="attendance_marks")
    op.drop_index("ix_attendance_marks_register_id", table_name="attendance_marks")
    op.drop_index("ix_attendance_marks_school_id", table_name="attendance_marks")
    op.drop_table("attendance_marks")
    op.drop_index("ix_attendance_registers_register_date", table_name="attendance_registers")
    op.drop_index("ix_attendance_registers_section_id", table_name="attendance_registers")
    op.drop_index("ix_attendance_registers_school_id", table_name="attendance_registers")
    op.drop_table("attendance_registers")
    op.drop_index("ix_student_leave_requests_student_id", table_name="student_leave_requests")
    op.drop_index("ix_student_leave_requests_school_id", table_name="student_leave_requests")
    op.drop_table("student_leave_requests")
