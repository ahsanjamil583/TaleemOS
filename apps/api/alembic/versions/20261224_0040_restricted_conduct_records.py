"""Add conduct_cases and conduct_actions tables with PostgreSQL RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0040"
down_revision = "20261224_0039"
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
        "conduct_cases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("incident_date", sa.Date(), nullable=False),
        sa.Column("category", sa.String(64), nullable=False),
        sa.Column("private_narrative", sa.Text(), nullable=False),
        sa.Column("guardian_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("share_with_guardian", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_conduct_cases_school_id_id"),
        sa.CheckConstraint("status IN ('open', 'monitoring', 'closed')", name="ck_conduct_case_status"),
        sa.ForeignKeyConstraint(["school_id", "student_id"], ["students.school_id", "students.id"], name="fk_cc_student_school", ondelete="CASCADE"),
    )
    op.create_index("ix_conduct_cases_school_id", "conduct_cases", ["school_id"])

    op.create_table(
        "conduct_actions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("case_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_taken", sa.String(300), nullable=False),
        sa.Column("follow_up_date", sa.Date(), nullable=True),
        sa.Column("recorded_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["school_id", "case_id"], ["conduct_cases.school_id", "conduct_cases.id"], name="fk_ca_case_school", ondelete="CASCADE"),
    )
    op.create_index("ix_conduct_actions_school_id", "conduct_actions", ["school_id"])

    _enable_school_rls("conduct_cases")
    _enable_school_rls("conduct_actions")


def downgrade() -> None:
    op.drop_table("conduct_actions")
    op.drop_table("conduct_cases")
