"""Store scanned register pages, and link a reviewed scan to its roster import.

Adds one table and a few columns; existing rows are not changed.

Revision ID: 20261227_0054
Revises: 20261226_0053
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261227_0054"
down_revision = "20261226_0053"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "ocr_register_pages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("school_id", UUID, sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("batch_id", UUID, nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("source_filename", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(255), nullable=False, unique=True),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error", sa.String(500), nullable=True),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("school_id", "batch_id", "page_number", name="uq_ocr_pages_batch_page"),
        sa.CheckConstraint(
            "status IN ('pending', 'reading', 'done', 'failed')", name="ck_ocr_page_status"
        ),
        sa.ForeignKeyConstraint(
            ["school_id", "batch_id"],
            ["ocr_register_batches.school_id", "ocr_register_batches.id"],
            name="fk_ocr_pages_batch_school",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_ocr_register_pages_school_id", "ocr_register_pages", ["school_id"])
    op.execute("ALTER TABLE ocr_register_pages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE ocr_register_pages FORCE ROW LEVEL SECURITY")
    op.execute(
        """
        CREATE POLICY ocr_register_pages_school_isolation ON ocr_register_pages
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ocr_register_pages TO taleemos_runtime")

    op.add_column("ocr_register_batches", sa.Column("import_batch_id", UUID, nullable=True))
    op.create_foreign_key(
        "fk_ocr_batches_import_school",
        "ocr_register_batches",
        "import_batches",
        ["school_id", "import_batch_id"],
        ["school_id", "id"],
        ondelete="RESTRICT",
    )
    op.add_column("ocr_register_rows", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column(
        "ocr_register_rows",
        sa.Column("unsure_fields", postgresql.JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("ocr_register_rows", "unsure_fields")
    op.drop_column("ocr_register_rows", "page_number")
    op.drop_constraint("fk_ocr_batches_import_school", "ocr_register_batches", type_="foreignkey")
    op.drop_column("ocr_register_batches", "import_batch_id")
    op.drop_table("ocr_register_pages")
