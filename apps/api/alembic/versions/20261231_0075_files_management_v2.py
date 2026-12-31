"""Files, Exports & Retention Management v2 (Phases 1–4).

Revision ID: 20261231_0075
Revises: 20261231_0074
Create Date: 2026-12-31 11:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261231_0075"
down_revision = "20261231_0074"
branch_labels = None
depends_on = None


def _enable_school_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY tenant_isolation_{table_name} ON {table_name}
        USING (school_id = current_setting('app.current_school_id', true)::uuid)
        WITH CHECK (school_id = current_setting('app.current_school_id', true)::uuid)
        """
    )


def upgrade() -> None:
    # --- Extend stored_files ---
    op.add_column("stored_files", sa.Column("display_name", sa.String(length=255), nullable=True))
    op.add_column("stored_files", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "stored_files",
        sa.Column("category", sa.String(length=64), nullable=False, server_default="general"),
    )
    op.add_column(
        "stored_files",
        sa.Column("classification", sa.String(length=32), nullable=False, server_default="internal"),
    )
    op.add_column(
        "stored_files",
        sa.Column("source_module", sa.String(length=64), nullable=False, server_default="files"),
    )
    op.add_column("stored_files", sa.Column("campus_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("stored_files", sa.Column("document_date", sa.Date(), nullable=True))
    op.add_column("stored_files", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "stored_files",
        sa.Column("archived_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column("stored_files", sa.Column("archive_reason", sa.String(length=255), nullable=True))
    op.add_column(
        "stored_files",
        sa.Column("malware_scan_status", sa.String(length=32), nullable=False, server_default="not_configured"),
    )
    op.add_column(
        "stored_files",
        sa.Column("malware_scan_engine", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "stored_files",
        sa.Column("malware_scanned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "stored_files",
        sa.Column("cleanup_status", sa.String(length=32), nullable=False, server_default="active"),
    )
    op.add_column(
        "stored_files",
        sa.Column("edit_version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column(
        "stored_files",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_foreign_key(
        "fk_stored_files_campus_id",
        "stored_files",
        "campuses",
        ["campus_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_stored_files_archived_by",
        "stored_files",
        "users",
        ["archived_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_stored_files_school_category", "stored_files", ["school_id", "category"])
    op.create_index("ix_stored_files_school_classification", "stored_files", ["school_id", "classification"])
    op.create_index("ix_stored_files_school_source", "stored_files", ["school_id", "source_module"])
    op.create_index("ix_stored_files_school_campus", "stored_files", ["school_id", "campus_id"])
    op.create_index("ix_stored_files_school_created", "stored_files", ["school_id", "created_at"])

    # Backfill display_name from original_filename safely
    op.execute(
        """
        UPDATE stored_files
        SET display_name = original_filename
        WHERE display_name IS NULL
        """
    )

    # Conservative backfill: mark files linked in fee_payment_submissions as financial_evidence
    op.execute(
        """
        UPDATE stored_files sf
        SET category = 'payment_proofs',
            classification = 'financial_evidence',
            source_module = 'finance'
        WHERE EXISTS (
            SELECT 1 FROM fee_payment_submissions fps
            WHERE fps.school_id = sf.school_id AND fps.proof_file_id = sf.id
        )
        """
    )

    # Mark QR images linked in school_payment_accounts
    op.execute(
        """
        UPDATE stored_files sf
        SET category = 'payment_qr',
            classification = 'financial_evidence',
            source_module = 'finance'
        WHERE EXISTS (
            SELECT 1 FROM school_payment_accounts spa
            WHERE spa.school_id = sf.school_id AND spa.qr_file_id = sf.id
        )
        """
    )

    # --- Extend export_jobs ---
    op.add_column("export_jobs", sa.Column("export_name", sa.String(length=160), nullable=True))
    op.add_column(
        "export_jobs",
        sa.Column(
            "selected_datasets",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "export_jobs",
        sa.Column(
            "filters_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "export_jobs",
        sa.Column("export_format", sa.String(length=16), nullable=False, server_default="zip"),
    )
    op.add_column("export_jobs", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("export_jobs", sa.Column("error_message", sa.String(length=500), nullable=True))
    op.add_column(
        "export_jobs",
        sa.Column("cleanup_status", sa.String(length=32), nullable=False, server_default="active"),
    )
    op.add_column(
        "export_jobs",
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("export_jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_export_jobs_school_created", "export_jobs", ["school_id", "created_at"])

    # --- Extend retention_policies (default disabled for safety!) ---
    op.add_column("retention_policies", sa.Column("name", sa.String(length=120), nullable=True))
    op.add_column("retention_policies", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "retention_policies",
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )

    # --- New table: storage_cleanup_jobs ---
    op.create_table(
        "storage_cleanup_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("target_type", sa.String(length=32), nullable=False),  # stored_file | export_job
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("storage_bucket", sa.String(length=32), nullable=False, server_default="approved"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("last_error", sa.String(length=500), nullable=True),
        sa.Column("bytes_expected", sa.BigInteger(), nullable=True),
        sa.Column(
            "requested_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("school_id", "id", name="uq_storage_cleanup_jobs_school_id_id"),
    )
    op.create_index("ix_storage_cleanup_jobs_school_id", "storage_cleanup_jobs", ["school_id"])
    op.create_index("ix_storage_cleanup_jobs_status", "storage_cleanup_jobs", ["status", "next_attempt_at"])
    _enable_school_rls("storage_cleanup_jobs")

    # --- New table: retention_execution_logs ---
    op.create_table(
        "retention_execution_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "policy_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("retention_policies.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("retention_days", sa.Integer(), nullable=False),
        sa.Column("trigger_type", sa.String(length=32), nullable=False, server_default="manual"),
        sa.Column(
            "executed_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("candidates_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cleaned_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("skipped_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("bytes_recovered", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column(
            "summary_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "executed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("school_id", "id", name="uq_retention_execution_logs_school_id_id"),
    )
    op.create_index("ix_retention_execution_logs_school_id", "retention_execution_logs", ["school_id"])
    op.create_index("ix_retention_execution_logs_executed", "retention_execution_logs", ["school_id", "executed_at"])
    _enable_school_rls("retention_execution_logs")


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation_retention_execution_logs ON retention_execution_logs")
    op.drop_table("retention_execution_logs")
    op.execute("DROP POLICY IF EXISTS tenant_isolation_storage_cleanup_jobs ON storage_cleanup_jobs")
    op.drop_table("storage_cleanup_jobs")

    op.drop_column("retention_policies", "is_enabled")
    op.drop_column("retention_policies", "description")
    op.drop_column("retention_policies", "name")

    op.drop_index("ix_export_jobs_school_created", table_name="export_jobs")
    op.drop_column("export_jobs", "next_attempt_at")
    op.drop_column("export_jobs", "attempts")
    op.drop_column("export_jobs", "cleanup_status")
    op.drop_column("export_jobs", "error_message")
    op.drop_column("export_jobs", "completed_at")
    op.drop_column("export_jobs", "export_format")
    op.drop_column("export_jobs", "filters_json")
    op.drop_column("export_jobs", "selected_datasets")
    op.drop_column("export_jobs", "export_name")

    op.drop_index("ix_stored_files_school_created", table_name="stored_files")
    op.drop_index("ix_stored_files_school_campus", table_name="stored_files")
    op.drop_index("ix_stored_files_school_source", table_name="stored_files")
    op.drop_index("ix_stored_files_school_classification", table_name="stored_files")
    op.drop_index("ix_stored_files_school_category", table_name="stored_files")
    op.drop_constraint("fk_stored_files_archived_by", "stored_files", type_="foreignkey")
    op.drop_constraint("fk_stored_files_campus_id", "stored_files", type_="foreignkey")
    op.drop_column("stored_files", "updated_at")
    op.drop_column("stored_files", "edit_version")
    op.drop_column("stored_files", "cleanup_status")
    op.drop_column("stored_files", "malware_scanned_at")
    op.drop_column("stored_files", "malware_scan_engine")
    op.drop_column("stored_files", "malware_scan_status")
    op.drop_column("stored_files", "archive_reason")
    op.drop_column("stored_files", "archived_by_user_id")
    op.drop_column("stored_files", "archived_at")
    op.drop_column("stored_files", "document_date")
    op.drop_column("stored_files", "campus_id")
    op.drop_column("stored_files", "source_module")
    op.drop_column("stored_files", "classification")
    op.drop_column("stored_files", "category")
    op.drop_column("stored_files", "description")
    op.drop_column("stored_files", "display_name")
