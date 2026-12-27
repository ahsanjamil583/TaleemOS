"""Hybrid auth (sessions.audience) and hybrid school registration requests.

Revision ID: 20261226_0052
Revises: 20261225_0051
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261226_0052"
down_revision = "20261225_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- Hybrid authentication -------------------------------------------
    # Existing sessions become 'school'; an operator must re-authenticate on
    # the admin surface to regain platform access. That is the intended
    # security outcome of splitting the login surfaces.
    op.add_column(
        "sessions",
        sa.Column(
            "audience",
            sa.String(length=16),
            nullable=False,
            server_default="school",
        ),
    )
    op.create_check_constraint(
        "ck_sessions_audience",
        "sessions",
        "audience IN ('school','platform')",
    )

    # --- Hybrid school registration --------------------------------------
    # Platform-level table: a registration request exists before its school
    # does, so there is no school_id to isolate on and no RLS policy applies.
    # It joins schools/users/plans in the platform-level set, and access is
    # restricted at the API layer instead.
    op.create_table(
        "school_registration_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_name", sa.String(length=200), nullable=False),
        sa.Column("requested_slug", sa.String(length=100), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column("locale", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("estimated_students", sa.Integer(), nullable=True),
        sa.Column("owner_full_name", sa.String(length=200), nullable=False),
        sa.Column("owner_email", sa.String(length=255), nullable=False),
        sa.Column("owner_phone", sa.String(length=32), nullable=True),
        sa.Column("plan_code", sa.String(length=50), nullable=False),
        sa.Column(
            "status", sa.String(length=32), nullable=False, server_default="pending_verification"
        ),
        sa.Column("contact_channel", sa.String(length=16), nullable=False, server_default="email"),
        sa.Column("verification_code_hash", sa.String(length=64), nullable=True),
        sa.Column("verification_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("contact_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tracking_ref", sa.String(length=32), nullable=False),
        sa.Column("tracking_token_hash", sa.String(length=64), nullable=False),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("applicant_response", sa.Text(), nullable=True),
        sa.Column("applicant_responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("provisioned_school_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["owner_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["provisioned_school_id"], ["schools.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tracking_ref", name="uq_school_registration_requests_tracking_ref"),
        # One request can provision at most one school: the duplicate-
        # provisioning guard is a database constraint, not just app logic.
        sa.UniqueConstraint(
            "provisioned_school_id", name="uq_school_registration_requests_school"
        ),
        sa.CheckConstraint(
            "status IN ('pending_verification','pending_review','info_requested','approved','rejected')",
            name="ck_school_registration_requests_status",
        ),
        sa.CheckConstraint(
            "contact_channel IN ('email','phone')",
            name="ck_school_registration_requests_channel",
        ),
    )
    op.create_index(
        "ix_school_registration_requests_status", "school_registration_requests", ["status"]
    )
    op.create_index(
        "ix_school_registration_requests_owner_email",
        "school_registration_requests",
        ["owner_email"],
    )
    # Index the FK leading columns, matching the convention used elsewhere.
    op.create_index(
        "ix_school_registration_requests_reviewed_by_user_id",
        "school_registration_requests",
        ["reviewed_by_user_id"],
    )
    op.create_index(
        "ix_school_registration_requests_owner_user_id",
        "school_registration_requests",
        ["owner_user_id"],
    )

    # --- Owner activation (shared by both registration methods) -----------
    op.create_table(
        "owner_activations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("destination", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("issued_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["issued_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_owner_activations_token_hash"),
        sa.CheckConstraint("channel IN ('email','phone')", name="ck_owner_activations_channel"),
    )
    op.create_index("ix_owner_activations_user_id", "owner_activations", ["user_id"])
    op.create_index(
        "ix_owner_activations_issued_by_user_id", "owner_activations", ["issued_by_user_id"]
    )
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE "
        "ON school_registration_requests, owner_activations TO taleemos_runtime;"
    )


def downgrade() -> None:
    op.drop_table("owner_activations")
    op.drop_index(
        "ix_school_registration_requests_owner_user_id",
        table_name="school_registration_requests",
    )
    op.drop_index(
        "ix_school_registration_requests_reviewed_by_user_id",
        table_name="school_registration_requests",
    )
    op.drop_index(
        "ix_school_registration_requests_owner_email",
        table_name="school_registration_requests",
    )
    op.drop_index(
        "ix_school_registration_requests_status", table_name="school_registration_requests"
    )
    op.drop_table("school_registration_requests")
    op.drop_constraint("ck_sessions_audience", "sessions", type_="check")
    op.drop_column("sessions", "audience")
