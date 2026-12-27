"""One-time code challenges, replacing the code columns on registration requests.

Revision ID: 20261226_0053
Revises: 20261226_0052
Create Date: 2026-12-26
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261226_0053"
down_revision = "20261226_0052"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Platform-level: codes are requested before any school or user exists.
    op.create_table(
        "otp_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("destination", sa.String(length=255), nullable=False),
        sa.Column("code_mac", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("channel IN ('email','phone')", name="ck_otp_challenges_channel"),
        sa.CheckConstraint(
            "status IN ('pending','consumed','superseded','expired','locked','delivery_failed')",
            name="ck_otp_challenges_status",
        ),
    )
    op.create_index(
        "ix_otp_challenges_lookup",
        "otp_challenges",
        ["purpose", "channel", "destination", "created_at"],
    )
    # The database itself allows only one live code per destination and purpose.
    op.create_index(
        "uq_otp_challenges_pending",
        "otp_challenges",
        ["purpose", "channel", "destination"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON otp_challenges TO taleemos_runtime;")

    # Held only short-lived code hashes; the applications themselves are untouched.
    op.drop_column("school_registration_requests", "verification_code_hash")
    op.drop_column("school_registration_requests", "verification_expires_at")


def downgrade() -> None:
    op.add_column(
        "school_registration_requests",
        sa.Column("verification_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "school_registration_requests",
        sa.Column("verification_code_hash", sa.String(length=64), nullable=True),
    )
    op.drop_table("otp_challenges")
