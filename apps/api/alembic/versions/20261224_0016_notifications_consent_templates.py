"""Add guardian_preferences, consent_history, and message_templates tables with PostgreSQL RLS.

Revision ID: 20261224_0016
Revises: 20261224_0015
Create Date: 2026-12-24 23:59:30
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261224_0016"
down_revision: Union[str, Sequence[str], None] = "20261224_0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCHOOL_OWNED_TABLES = ("guardian_preferences", "consent_history", "message_templates")


def upgrade() -> None:
    op.create_table(
        "guardian_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("preferred_language", sa.String(length=16), nullable=False),
        sa.Column("preferred_channel", sa.String(length=16), nullable=False),
        sa.Column("fallback_channel", sa.String(length=16), nullable=True),
        sa.Column("consent_portal", sa.Boolean(), nullable=False),
        sa.Column("consent_email", sa.Boolean(), nullable=False),
        sa.Column("consent_whatsapp", sa.Boolean(), nullable=False),
        sa.Column("consent_sms", sa.Boolean(), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("preferred_language IN ('en', 'ur')", name="ck_gp_language"),
        sa.CheckConstraint(
            "preferred_channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_gp_pref_channel",
        ),
        sa.CheckConstraint(
            "fallback_channel IS NULL OR fallback_channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_gp_fallback_channel",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_gp_guardian_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "guardian_id", name="uq_guardian_preferences_guardian"),
        sa.UniqueConstraint("school_id", "id", name="uq_guardian_preferences_school_id_id"),
    )
    op.create_index("ix_guardian_preferences_school_id", "guardian_preferences", ["school_id"], unique=False)
    op.create_index("ix_guardian_preferences_guardian_id", "guardian_preferences", ["guardian_id"], unique=False)

    op.create_table(
        "consent_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("guardian_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("consented", sa.Boolean(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_consent_history_channel",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_consent_history_guardian_school",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_consent_history_school_id", "consent_history", ["school_id"], unique=False)
    op.create_index("ix_consent_history_guardian_id", "consent_history", ["guardian_id"], unique=False)

    op.create_table(
        "message_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("template_key", sa.String(length=64), nullable=False),
        sa.Column("locale", sa.String(length=16), nullable=False),
        sa.Column("channel", sa.String(length=16), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("required_placeholders", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("conceal_sensitive", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("updated_by_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("locale IN ('en', 'ur')", name="ck_message_templates_locale"),
        sa.CheckConstraint(
            "channel IN ('portal', 'email', 'whatsapp', 'sms')",
            name="ck_message_templates_channel",
        ),
        sa.CheckConstraint("status IN ('draft', 'published')", name="ck_message_templates_status"),
        sa.ForeignKeyConstraint(["school_id"], ["schools.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["updated_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "id", name="uq_message_templates_school_id_id"),
        sa.UniqueConstraint(
            "school_id",
            "template_key",
            "locale",
            "channel",
            name="uq_message_templates_key_locale_channel",
        ),
    )
    op.create_index("ix_message_templates_school_id", "message_templates", ["school_id"], unique=False)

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

    op.drop_index("ix_message_templates_school_id", table_name="message_templates")
    op.drop_table("message_templates")
    op.drop_index("ix_consent_history_guardian_id", table_name="consent_history")
    op.drop_index("ix_consent_history_school_id", table_name="consent_history")
    op.drop_table("consent_history")
    op.drop_index("ix_guardian_preferences_guardian_id", table_name="guardian_preferences")
    op.drop_index("ix_guardian_preferences_school_id", table_name="guardian_preferences")
    op.drop_table("guardian_preferences")
