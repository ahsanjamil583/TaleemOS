"""Add grading_scales, exam_sessions, exam_assessments, and score_entries with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0030"
down_revision = "20261224_0029"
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
        "grading_scales",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("bands_json", postgresql.JSONB(), nullable=False),
        sa.Column("rounding_decimals", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_grading_scales_school_id_id"),
        sa.UniqueConstraint("school_id", "name", "version", name="uq_grading_scales_name_ver"),
    )
    op.create_index("ix_grading_scales_school_id", "grading_scales", ["school_id"])

    op.create_table(
        "exam_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("term", sa.String(64), nullable=False),
        sa.Column("grading_scale_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("require_approval", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_exam_sessions_school_id_id"),
        sa.CheckConstraint("status IN ('draft', 'published', 'locked')", name="ck_exam_sessions_status"),
        sa.ForeignKeyConstraint(["school_id", "grading_scale_id"], ["grading_scales.school_id", "grading_scales.id"], name="fk_exam_sessions_scale_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_exam_sessions_school_id", "exam_sessions", ["school_id"])

    op.create_table(
        "exam_assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("exam_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(120), nullable=False),
        sa.Column("assessment_type", sa.String(32), nullable=False),
        sa.Column("exam_date", sa.Date(), nullable=False),
        sa.Column("room", sa.String(64), nullable=True),
        sa.Column("theory_max_marks", sa.Numeric(7, 2), nullable=False),
        sa.Column("practical_max_marks", sa.Numeric(7, 2), nullable=False, server_default="0"),
        sa.Column("weight_percent", sa.Numeric(5, 2), nullable=False),
        sa.Column("pass_marks", sa.Numeric(7, 2), nullable=False, server_default="0"),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_exam_assessments_school_id_id"),
        sa.CheckConstraint("assessment_type IN ('quiz', 'class_test', 'practical', 'midterm', 'final')", name="ck_exam_assessments_type"),
        sa.CheckConstraint("theory_max_marks >= 0", name="ck_exam_assessments_theory_nonneg"),
        sa.CheckConstraint("practical_max_marks >= 0", name="ck_exam_assessments_practical_nonneg"),
        sa.CheckConstraint("weight_percent > 0 AND weight_percent <= 100", name="ck_exam_assessments_weight"),
        sa.ForeignKeyConstraint(["school_id", "exam_session_id"], ["exam_sessions.school_id", "exam_sessions.id"], name="fk_exam_assessments_session_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "section_id"], ["sections.school_id", "sections.id"], name="fk_exam_assessments_section_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "subject_id"], ["subjects.school_id", "subjects.id"], name="fk_exam_assessments_subject_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_exam_assessments_school_id", "exam_assessments", ["school_id"])
    op.create_index("ix_exam_assessments_session_id", "exam_assessments", ["exam_session_id"])

    op.create_table(
        "score_entries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="missing"),
        sa.Column("theory_marks", sa.Numeric(7, 2), nullable=True),
        sa.Column("practical_marks", sa.Numeric(7, 2), nullable=True),
        sa.Column("remarks", sa.String(300), nullable=True),
        sa.Column("entered_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "assessment_id", "student_id", name="uq_score_entries_pupil"),
        sa.CheckConstraint("status IN ('scored', 'absent', 'missing', 'exempt')", name="ck_score_entries_status"),
        sa.ForeignKeyConstraint(["school_id", "assessment_id"], ["exam_assessments.school_id", "exam_assessments.id"], name="fk_score_entries_assessment_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_score_entries_student_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_score_entries_school_id", "score_entries", ["school_id"])
    op.create_index("ix_score_entries_assessment_id", "score_entries", ["assessment_id"])
    op.create_index("ix_score_entries_student_id", "score_entries", ["student_id"])

    _enable_school_rls("grading_scales")
    _enable_school_rls("exam_sessions")
    _enable_school_rls("exam_assessments")
    _enable_school_rls("score_entries")


def downgrade() -> None:
    op.drop_table("score_entries")
    op.drop_table("exam_assessments")
    op.drop_table("exam_sessions")
    op.drop_table("grading_scales")
