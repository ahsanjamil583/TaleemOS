"""Add device_enrollments table with PostgreSQL RLS.

Revision ID: 20261224_0015
Revises: 20261224_0014
Create Date: 2026-12-24 23:59:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0015"
down_revision: Union[str, Sequence[str], None] = "20261224_0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("device_enrollments",)


def upgrade() -> None:
    op.create_table(
        "device_enrollments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("device_key", sa.String(length=128), nullable=False),
        sa.Column("device_label", sa.String(length=120), nullable=False),
        sa.Column("is_shared_device", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('approved', 'revoked')", name="ck_device_enrollments_status"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "user_id", "device_key", name="uq_device_enrollments_user_key"),
    )
    op.create_index("ix_device_enrollments_school_id", "device_enrollments", ["school_id"], unique=False)
    op.create_index("ix_device_enrollments_user_id", "device_enrollments", ["user_id"], unique=False)

    for table in SCHOOL_OWNED_TABLES:
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO taleemos_runtime")
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
                current_setting('app.current_school_id', true) IS NOT NULL
                AND current_setting('app.current_school_id', true) <> ''
                AND school_id = current_setting('app.current_school_id', true)::uuid
            )
            WITH CHECK (
                current_setting('app.current_school_id', true) IS NOT NULL
                AND current_setting('app.current_school_id', true) <> ''
                AND school_id = current_setting('app.current_school_id', true)::uuid
            )
            """
        )


def downgrade() -> None:
    for table in reversed(SCHOOL_OWNED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        op.execute(f"REVOKE ALL ON {table} FROM taleemos_runtime")

    op.drop_index("ix_device_enrollments_user_id", table_name="device_enrollments")
    op.drop_index("ix_device_enrollments_school_id", table_name="device_enrollments")
    op.drop_table("device_enrollments")
