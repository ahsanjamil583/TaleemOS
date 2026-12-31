"""Custom Forms & Advanced Report Builder v2 (Phases 1–4).

Revision ID: 20261231_0074
Revises: 20261231_0073
Create Date: 2026-12-31 09:45:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261231_0074"
down_revision = "20261231_0073"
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
    # --- Extend existing custom_form_definitions ---
    op.add_column("custom_form_definitions", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "custom_form_definitions",
        sa.Column("category", sa.String(length=64), nullable=False, server_default="general"),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="published"),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("audience_type", sa.String(length=32), nullable=False, server_default="staff"),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "audience_config",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "response_policy",
            sa.String(length=32),
            nullable=False,
            server_default="multiple",
        ),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "allow_edit_until_close",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("confirmation_message", sa.Text(), nullable=True),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "is_sensitive",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "edit_version",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("change_summary", sa.Text(), nullable=True),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "custom_form_definitions",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    # Backfill existing inactive historical versions to 'archived'
    op.execute(
        "UPDATE custom_form_definitions SET status = 'archived' WHERE is_active = false"
    )
    op.execute(
        "UPDATE custom_form_definitions SET published_at = created_at WHERE status = 'published' AND published_at IS NULL"
    )

    # --- Extend existing custom_form_submissions ---
    op.add_column(
        "custom_form_submissions",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="submitted"),
    )
    op.add_column(
        "custom_form_submissions",
        sa.Column("campus_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "custom_form_submissions",
        sa.Column("respondent_type", sa.String(length=32), nullable=False, server_default="staff"),
    )
    op.add_column(
        "custom_form_submissions",
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "custom_form_submissions",
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
    )
    op.create_index(
        "uq_cfs_school_idempotency_key",
        "custom_form_submissions",
        ["school_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    # --- Submission revision history ---
    op.create_table(
        "custom_form_submission_revisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "submission_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("custom_form_submissions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("answers_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "edited_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("edit_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_cfsr_school_sub",
        "custom_form_submission_revisions",
        ["school_id", "submission_id"],
    )
    _enable_school_rls("custom_form_submission_revisions")

    # --- Saved report definitions ---
    op.create_table(
        "saved_report_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "school_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("schools.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("dataset", sa.String(length=64), nullable=False),
        sa.Column(
            "columns_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "filters_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "sort_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("group_by", sa.String(length=64), nullable=True),
        sa.Column("visibility", sa.String(length=32), nullable=False, server_default="private"),
        sa.Column(
            "shared_user_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "shared_role_codes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "created_by_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_saved_reports_school_id", "saved_report_definitions", ["school_id"])
    _enable_school_rls("saved_report_definitions")


def downgrade() -> None:
    op.drop_table("saved_report_definitions")
    op.drop_table("custom_form_submission_revisions")
    op.drop_index("uq_cfs_school_idempotency_key", table_name="custom_form_submissions")
    for col in ("idempotency_key", "updated_at", "respondent_type", "campus_id", "status"):
        op.drop_column("custom_form_submissions", col)
    for col in (
        "updated_at",
        "published_at",
        "change_summary",
        "edit_version",
        "is_sensitive",
        "confirmation_message",
        "closes_at",
        "opens_at",
        "allow_edit_until_close",
        "response_policy",
        "audience_config",
        "audience_type",
        "status",
        "category",
        "description",
    ):
        op.drop_column("custom_form_definitions", col)
