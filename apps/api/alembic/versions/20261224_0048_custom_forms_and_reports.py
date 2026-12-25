"""Add custom_form_definitions and custom_form_submissions tables with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0048"
down_revision = "20261224_0047"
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
        "custom_form_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("form_key", sa.String(64), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("fields_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_cfd_school_id_id"),
        sa.UniqueConstraint("school_id", "form_key", "version", name="uq_cfd_key_ver"),
    )
    op.create_index("ix_custom_form_definitions_school_id", "custom_form_definitions", ["school_id"])

    op.create_table(
        "custom_form_submissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("form_definition_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("form_version", sa.Integer(), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("answers_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["school_id", "form_definition_id"], ["custom_form_definitions.school_id", "custom_form_definitions.id"], name="fk_cfs_def_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_custom_form_submissions_school_id", "custom_form_submissions", ["school_id"])

    _enable_school_rls("custom_form_definitions")
    _enable_school_rls("custom_form_submissions")


def downgrade() -> None:
    op.drop_table("custom_form_submissions")
    op.drop_table("custom_form_definitions")
