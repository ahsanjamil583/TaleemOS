"""Add ocr_register_batches and ocr_register_rows tables for T55 with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0045"
down_revision = "20261224_0044"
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
        "ocr_register_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_type", sa.String(24), nullable=False),
        sa.Column("source_filename", sa.String(255), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="staged"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_ocr_batches_school_id_id"),
        sa.CheckConstraint("batch_type IN ('students', 'fees')", name="ck_ocr_batch_type"),
        sa.CheckConstraint("status IN ('staged', 'reviewed', 'committed', 'expired')", name="ck_ocr_batch_status"),
    )
    op.create_index("ix_ocr_register_batches_school_id", "ocr_register_batches", ["school_id"])

    op.create_table(
        "ocr_register_rows",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("parsed_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("confidence_score", sa.Numeric(4, 3), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("human_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("corrected_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.ForeignKeyConstraint(["school_id", "batch_id"], ["ocr_register_batches.school_id", "ocr_register_batches.id"], name="fk_ocr_rows_batch_school", ondelete="CASCADE"),
    )
    op.create_index("ix_ocr_register_rows_school_id", "ocr_register_rows", ["school_id"])

    _enable_school_rls("ocr_register_batches")
    _enable_school_rls("ocr_register_rows")


def downgrade() -> None:
    op.drop_table("ocr_register_rows")
    op.drop_table("ocr_register_batches")
