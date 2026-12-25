"""Add role_permissions table with RLS and optional section/subject scope columns on role_grants.

Revision ID: 20261224_0004
Revises: 20261224_0003
Create Date: 2026-12-24 20:38:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0004"
down_revision: Union[str, Sequence[str], None] = "20261224_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("role_grants", sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.add_column("role_grants", sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=True))

    op.create_table(
        "role_permissions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("permission_key", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "role_id"],
            ["roles.school_id", "roles.id"],
            name="fk_role_permissions_role_school",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_role_permissions_school_id_id"),
        sa.UniqueConstraint(
            "school_id", "role_id", "permission_key", name="uq_role_permissions_role_key"
        ),
    )
    op.create_index("ix_role_permissions_school_id", "role_permissions", ["school_id"], unique=False)

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON role_permissions TO taleemos_runtime;")
    op.execute("ALTER TABLE role_permissions ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY role_permissions_tenant_isolation ON role_permissions
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS role_permissions_tenant_isolation ON role_permissions;")
    op.execute("ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE role_permissions DISABLE ROW LEVEL SECURITY;")
    op.execute("REVOKE SELECT, INSERT, UPDATE, DELETE ON role_permissions FROM taleemos_runtime;")
    op.drop_index("ix_role_permissions_school_id", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_column("role_grants", "subject_id")
    op.drop_column("role_grants", "section_id")
