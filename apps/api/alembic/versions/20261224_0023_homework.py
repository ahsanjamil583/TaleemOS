"""Add homework_tasks, homework_revisions, and homework_completions tables with PostgreSQL RLS.

Revision ID: 20261224_0023
Revises: 20261224_0022
Create Date: 2026-12-25 01:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0023"
down_revision: Union[str, Sequence[str], None] = "20261224_0022"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("homework_tasks", "homework_revisions", "homework_completions")


def upgrade() -> None:
    op.create_table(
        "homework_tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("frozen_recipient_count", sa.Integer(), nullable=False),
        sa.Column("attachments", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'published', 'cancelled')", name="ck_homework_status"),
        sa.CheckConstraint("locale IN ('en', 'ur')", name="ck_homework_locale"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_homework_section_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_homework_subject_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_homework_tasks_school_id_id"),
    )
    op.create_index("ix_homework_tasks_school_id", "homework_tasks", ["school_id"], unique=False)
    op.create_index("ix_homework_tasks_section_id", "homework_tasks", ["section_id"], unique=False)
    op.create_index("ix_homework_tasks_due_date", "homework_tasks", ["due_date"], unique=False)

    op.create_table(
        "homework_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("homework_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "homework_id"],
            ["homework_tasks.school_id", "homework_tasks.id"],
            name="fk_hw_rev_hw_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_homework_revisions_school_id", "homework_revisions", ["school_id"], unique=False)
    op.create_index("ix_homework_revisions_homework_id", "homework_revisions", ["homework_id"], unique=False)

    op.create_table(
        "homework_completions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("homework_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("enrolment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("completion_status", sa.String(length=32), nullable=False),
        sa.Column("marks_awarded", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("teacher_comment", sa.String(length=500), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "completion_status IN ('unreviewed', 'completed', 'late', 'incomplete', 'exempt')",
            name="ck_homework_completion_status",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "homework_id"],
            ["homework_tasks.school_id", "homework_tasks.id"],
            name="fk_hw_comp_hw_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "enrolment_id"],
            ["enrolments.school_id", "enrolments.id"],
            name="fk_hw_comp_enr_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_hw_comp_stu_school",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "school_id", "homework_id", "enrolment_id", name="uq_homework_completions_hw_enr"
        ),
    )
    op.create_index("ix_homework_completions_school_id", "homework_completions", ["school_id"], unique=False)
    op.create_index("ix_homework_completions_homework_id", "homework_completions", ["homework_id"], unique=False)
    op.create_index("ix_homework_completions_student_id", "homework_completions", ["student_id"], unique=False)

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

    op.drop_index("ix_homework_completions_student_id", table_name="homework_completions")
    op.drop_index("ix_homework_completions_homework_id", table_name="homework_completions")
    op.drop_index("ix_homework_completions_school_id", table_name="homework_completions")
    op.drop_table("homework_completions")
    op.drop_index("ix_homework_revisions_homework_id", table_name="homework_revisions")
    op.drop_index("ix_homework_revisions_school_id", table_name="homework_revisions")
    op.drop_table("homework_revisions")
    op.drop_index("ix_homework_tasks_due_date", table_name="homework_tasks")
    op.drop_index("ix_homework_tasks_section_id", table_name="homework_tasks")
    op.drop_index("ix_homework_tasks_school_id", table_name="homework_tasks")
    op.drop_table("homework_tasks")
