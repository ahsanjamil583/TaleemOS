"""Enable PostgreSQL row-level security and restricted runtime role.

Revision ID: 20261224_0002
Revises: 20261224_0001
Create Date: 2026-12-24 20:25:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = "20261224_0002"
down_revision: Union[str, Sequence[str], None] = "20261224_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = (
    "campuses",
    "roles",
    "memberships",
    "role_grants",
    "school_years",
)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'taleemos_runtime') THEN
                CREATE ROLE taleemos_runtime NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS NOINHERIT;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO taleemos_runtime;")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO taleemos_runtime;")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO taleemos_runtime;"
    )

    for table in SCHOOL_OWNED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
            WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid);
            """
        )


def downgrade() -> None:
    for table in reversed(SCHOOL_OWNED_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM taleemos_runtime;"
    )
    op.execute("REVOKE SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public FROM taleemos_runtime;")
    op.execute("REVOKE USAGE ON SCHEMA public FROM taleemos_runtime;")
