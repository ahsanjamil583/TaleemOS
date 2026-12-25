"""Phase 1 security hardening: webhook_secret, 5-table RLS, append-only audit_events, throttle table, runtime login role.

Revision ID: 20261225_0049
Revises: 20261224_0048
Create Date: 2026-12-25
"""

import sqlalchemy as sa
from alembic import op

revision = "20261225_0049"
down_revision = "20261224_0048"
branch_labels = None
depends_on = None

MISSING_RLS_TABLES = (
    "subscriptions",
    "usage_metrics",
    "platform_invoices",
    "feature_requests",
    "feature_request_votes",
)


def _enable_school_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;")
    op.execute(
        f"""
        CREATE POLICY school_isolation ON {table_name}
        FOR ALL
        USING (school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid)
        WITH CHECK (school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid);
        """
    )


def upgrade() -> None:
    # CRIT-01: per-binding webhook secret
    op.add_column(
        "payment_provider_bindings",
        sa.Column("webhook_secret", sa.String(length=128), nullable=True),
    )
    op.execute(
        "UPDATE payment_provider_bindings SET webhook_secret = md5(random()::text || clock_timestamp()::text || id::text) WHERE webhook_secret IS NULL;"
    )
    op.alter_column("payment_provider_bindings", "webhook_secret", nullable=False)

    # MED-01: enable & force RLS on the 5 missing school-scoped tables
    for tbl in MISSING_RLS_TABLES:
        _enable_school_rls(tbl)

    # MED-04: make audit_events append-only for runtime role
    op.execute("REVOKE UPDATE, DELETE ON audit_events FROM taleemos_runtime;")

    # MED-03: persistent auth/webhook throttle table
    op.create_table(
        "auth_throttle_attempts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("bucket_key", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_auth_throttle_attempts_bucket_created",
        "auth_throttle_attempts",
        ["bucket_key", "created_at"],
    )
    op.execute(
        "GRANT SELECT, INSERT, DELETE ON auth_throttle_attempts TO taleemos_runtime;"
    )
    op.execute(
        "GRANT USAGE, SELECT ON SEQUENCE auth_throttle_attempts_id_seq TO taleemos_runtime;"
    )

    # MED-05: loginable unprivileged runtime role inheriting taleemos_runtime
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'taleemos_app') THEN
                CREATE ROLE taleemos_app
                    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS INHERIT
                    PASSWORD 'taleemos_runtime_local_pw';
            END IF;
            GRANT taleemos_runtime TO taleemos_app;
        END $$;
        """
    )


def downgrade() -> None:
    op.drop_index("ix_auth_throttle_attempts_bucket_created", table_name="auth_throttle_attempts")
    op.drop_table("auth_throttle_attempts")
    op.execute("GRANT UPDATE, DELETE ON audit_events TO taleemos_runtime;")
    for tbl in reversed(MISSING_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS school_isolation ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")
    op.drop_column("payment_provider_bindings", "webhook_secret")
