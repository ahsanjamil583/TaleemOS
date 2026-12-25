"""Add feature_requests and feature_request_votes tables for T51."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0043"
down_revision = "20261224_0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feature_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="CASCADE"), nullable=False),
        sa.Column("submitted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(24), nullable=False, server_default="shared"),
        sa.Column("is_bespoke_estimate", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("status", sa.String(24), nullable=False, server_default="submitted"),
        sa.Column("internal_notes", sa.Text(), nullable=True),
        sa.Column("vote_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("visibility IN ('private', 'shared')", name="ck_fr_visibility"),
        sa.CheckConstraint("status IN ('submitted', 'under_review', 'planned', 'released', 'declined')", name="ck_fr_status"),
    )
    op.create_index("ix_feature_requests_school_id", "feature_requests", ["school_id"])

    op.create_table(
        "feature_request_votes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("feature_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("feature_requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("feature_request_id", "school_id", name="uq_fr_vote_one_per_school"),
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON feature_requests TO taleemos_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON feature_request_votes TO taleemos_runtime")


def downgrade() -> None:
    op.drop_table("feature_request_votes")
    op.drop_table("feature_requests")
