"""Add lesson_plan_versions, syllabus_topic_plans, and early_support_flags with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0035"
down_revision = "20261224_0034"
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
        "lesson_plan_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("planned_content", sa.Text(), nullable=False),
        sa.Column("actual_covered", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "section_id", "subject_id", "week_start", "version", name="uq_lesson_plan_ver"),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'reviewed')", name="ck_lesson_plan_status"),
        sa.ForeignKeyConstraint(["school_id", "section_id"], ["sections.school_id", "sections.id"], name="fk_lp_section_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "subject_id"], ["subjects.school_id", "subjects.id"], name="fk_lp_subject_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_lesson_plan_versions_school_id", "lesson_plan_versions", ["school_id"])

    op.create_table(
        "syllabus_topic_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("term", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("total_topics", sa.Integer(), nullable=False),
        sa.Column("covered_topics", sa.Integer(), nullable=False, server_default="0"),
        sa.CheckConstraint("total_topics > 0", name="ck_syllabus_total_pos"),
        sa.CheckConstraint("covered_topics >= 0 AND covered_topics <= total_topics", name="ck_syllabus_covered_bounds"),
        sa.ForeignKeyConstraint(["school_id", "section_id"], ["sections.school_id", "sections.id"], name="fk_syl_section_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "subject_id"], ["subjects.school_id", "subjects.id"], name="fk_syl_subject_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_syllabus_topic_plans_school_id", "syllabus_topic_plans", ["school_id"])

    op.create_table(
        "early_support_flags",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("reason", sa.String(300), nullable=False),
        sa.Column("evidence_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("decision_note", sa.String(300), nullable=True),
        sa.Column("decided_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("source_type IN ('falling_scores', 'repeated_absences', 'unfinished_work')", name="ck_support_flag_source"),
        sa.CheckConstraint("status IN ('open', 'reviewed', 'family_contacted', 'dismissed')", name="ck_support_flag_status"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_esf_student_school", ondelete="CASCADE"),
    )
    op.create_index("ix_early_support_flags_school_id", "early_support_flags", ["school_id"])
    op.create_index("ix_early_support_flags_student_id", "early_support_flags", ["student_id"])

    _enable_school_rls("lesson_plan_versions")
    _enable_school_rls("syllabus_topic_plans")
    _enable_school_rls("early_support_flags")


def downgrade() -> None:
    op.drop_table("early_support_flags")
    op.drop_table("syllabus_topic_plans")
    op.drop_table("lesson_plan_versions")
