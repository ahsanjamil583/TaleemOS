"""Let the school's messages also go to staff: one row per person for the app, and one per email.

Revision ID: 20261227_0057
Revises: 20261227_0056
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "20261227_0057"
down_revision = "20261227_0056"
branch_labels = None
depends_on = None

TABLE = "staff_message_deliveries"
SAME_SCHOOL = "school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("outbox_event_id", UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", UUID(as_uuid=True), nullable=False),
        sa.Column("purpose", sa.String(64), nullable=False),
        sa.Column("recipient_ref", sa.String(255), nullable=False),
        sa.Column("rendered_body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(500), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("school_id", "outbox_event_id", "membership_id", "purpose", name="uq_staff_msg_logical"),
        sa.CheckConstraint("status IN ('pending', 'delivered', 'failed')", name="ck_staff_msg_status"),
        sa.ForeignKeyConstraint(
            ["school_id", "membership_id"],
            ["memberships.school_id", "memberships.id"],
            name="fk_staff_msg_membership_school",
            ondelete="CASCADE",
        ),
    )
    op.create_index("ix_staff_msg_membership", TABLE, ["school_id", "membership_id", "created_at"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {TABLE} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {TABLE} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {TABLE} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {TABLE}_tenant_isolation ON {TABLE} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )


def downgrade() -> None:
    op.drop_table(TABLE)
