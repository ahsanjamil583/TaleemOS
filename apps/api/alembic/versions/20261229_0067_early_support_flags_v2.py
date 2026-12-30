"""Early Support Flags v2: origin, creator, decided_at, evidence_signature, history_json, open dedupe.

Revision ID: 20261229_0067
Revises: 20261229_0066
Create Date: 2026-12-29 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "20261229_0067"
down_revision: str | None = "20261229_0066"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FLAGS = "early_support_flags"


def upgrade() -> None:
    op.add_column(FLAGS, sa.Column("origin", sa.String(16), nullable=False, server_default="manual"))
    op.add_column(FLAGS, sa.Column("evidence_signature", sa.String(64), nullable=True))
    op.add_column(FLAGS, sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        FLAGS,
        sa.Column(
            "created_by_user_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        FLAGS,
        sa.Column("history_json", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
    )
    op.create_check_constraint("ck_support_flag_origin", FLAGS, "origin IN ('system', 'manual')")
    # Preserve historical records while safely closing older duplicate open flags before adding the unique index.
    op.execute(
        f"""
        WITH ranked AS (
            SELECT id,
                   ROW_NUMBER() OVER (
                       PARTITION BY school_id, student_id, source_type
                       ORDER BY created_at DESC, id DESC
                   ) AS rn
            FROM {FLAGS}
            WHERE status = 'open'
        )
        UPDATE {FLAGS} AS f
        SET status = 'dismissed',
            decided_at = COALESCE(f.decided_at, NOW()),
            decision_note = COALESCE(
                f.decision_note,
                'Auto-closed duplicate open flag during migration 0067'
            ),
            history_json = COALESCE(f.history_json, '[]'::jsonb) || jsonb_build_array(
                jsonb_build_object(
                    'status', 'dismissed',
                    'decision_note', 'Auto-closed duplicate open flag during migration 0067',
                    'actor_name', 'System Migration',
                    'decided_at', to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                )
            )
        FROM ranked r
        WHERE f.id = r.id AND r.rn > 1
        """
    )
    op.execute(
        f"CREATE UNIQUE INDEX uq_esf_open_student_source ON {FLAGS} "
        "(school_id, student_id, source_type) WHERE status = 'open'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS uq_esf_open_student_source")
    op.drop_constraint("ck_support_flag_origin", FLAGS, type_="check")
    op.drop_column(FLAGS, "history_json")
    op.drop_column(FLAGS, "created_by_user_id")
    op.drop_column(FLAGS, "decided_at")
    op.drop_column(FLAGS, "evidence_signature")
    op.drop_column(FLAGS, "origin")
