"""Add result_snapshots table for T37 approved result publication with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0031"
down_revision = "20261224_0030"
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
        "result_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("exam_session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("snapshot_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("marks_version_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("percentage_text", sa.String(16), nullable=False),
        sa.Column("grade_label", sa.String(16), nullable=False),
        sa.Column("teacher_comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("review_comment", sa.Text(), nullable=True),
        sa.Column("attendance_summary_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("template_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("template_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("signature_snapshot", sa.String(200), nullable=False, server_default="Principal"),
        sa.Column("pdf_bytes", sa.LargeBinary(), nullable=True),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_result_snapshots_school_id_id"),
        sa.UniqueConstraint("school_id", "exam_session_id", "student_id", "snapshot_version", name="uq_result_snapshots_ver"),
        sa.CheckConstraint("status IN ('submitted', 'approved', 'rejected', 'published')", name="ck_result_snapshots_status"),
        sa.ForeignKeyConstraint(["school_id", "exam_session_id"], ["exam_sessions.school_id", "exam_sessions.id"], name="fk_result_snapshots_session_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_result_snapshots_student_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_result_snapshots_school_id", "result_snapshots", ["school_id"])
    op.create_index("ix_result_snapshots_session_id", "result_snapshots", ["exam_session_id"])
    op.create_index("ix_result_snapshots_student_id", "result_snapshots", ["student_id"])

    _enable_school_rls("result_snapshots")


def downgrade() -> None:
    op.drop_table("result_snapshots")
