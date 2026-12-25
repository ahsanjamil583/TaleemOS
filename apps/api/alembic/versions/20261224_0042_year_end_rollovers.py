"""Add rollover_batches and rollover_items tables with PostgreSQL RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0042"
down_revision = "20261224_0041"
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
        "rollover_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_key", sa.String(64), nullable=False),
        sa.Column("from_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_year_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(24), nullable=False, server_default="draft"),
        sa.Column("exceptions_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("recovery_snapshot_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("committed_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_rollover_batches_school_id_id"),
        sa.UniqueConstraint("school_id", "batch_key", name="uq_rollover_batches_key"),
        sa.CheckConstraint("status IN ('draft', 'committed', 'reversed')", name="ck_rollover_batches_status"),
        sa.ForeignKeyConstraint(["school_id", "from_year_id"], ["school_years.school_id", "school_years.id"], name="fk_rb_from_year_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "to_year_id"], ["school_years.school_id", "school_years.id"], name="fk_rb_to_year_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_rollover_batches_school_id", "rollover_batches", ["school_id"])

    op.create_table(
        "rollover_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_enrolment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False),
        sa.Column("target_section_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("target_roll_no", sa.String(32), nullable=True),
        sa.Column("new_enrolment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.UniqueConstraint("school_id", "batch_id", "student_id", name="uq_rollover_items_student"),
        sa.CheckConstraint("decision IN ('promote', 'retain', 'graduate', 'transfer', 'withdraw')", name="ck_rollover_items_decision"),
        sa.ForeignKeyConstraint(["school_id", "batch_id"], ["rollover_batches.school_id", "rollover_batches.id"], name="fk_ri_batch_school", ondelete="CASCADE"),
    )
    op.create_index("ix_rollover_items_school_id", "rollover_items", ["school_id"])

    _enable_school_rls("rollover_batches")
    _enable_school_rls("rollover_items")


def downgrade() -> None:
    op.drop_table("rollover_items")
    op.drop_table("rollover_batches")
