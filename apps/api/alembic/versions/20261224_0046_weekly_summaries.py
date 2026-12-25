"""Add weekly_student_summaries table for T56 reviewed weekly summaries with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0046"
down_revision = "20261224_0045"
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
        "weekly_student_summaries",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("deterministic_metrics_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("source_refs_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("draft_narrative", sa.Text(), nullable=False, server_default=""),
        sa.Column("teacher_edited_narrative", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_ai_assisted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("approved_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "student_id", "week_start", name="uq_weekly_summary_student_week"),
        sa.CheckConstraint("status IN ('draft', 'approved', 'published')", name="ck_weekly_summary_status"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_wss_student_school", ondelete="CASCADE"),
    )
    op.create_index("ix_weekly_student_summaries_school_id", "weekly_student_summaries", ["school_id"])
    _enable_school_rls("weekly_student_summaries")


def downgrade() -> None:
    op.drop_table("weekly_student_summaries")
