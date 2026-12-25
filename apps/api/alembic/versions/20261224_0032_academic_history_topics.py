"""Add topic_tags to exam_assessments for T38 comparable topic-level trends."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0032"
down_revision = "20261224_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exam_assessments",
        sa.Column("topic_tags", postgresql.JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("exam_assessments", "topic_tags")
