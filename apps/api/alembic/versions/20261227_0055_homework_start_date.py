"""Let homework have a start date next to its due date.

Adds one empty column; existing homework keeps only its due date.

Revision ID: 20261227_0055
Revises: 20261227_0054
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "20261227_0055"
down_revision = "20261227_0054"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("homework_tasks", sa.Column("starts_on", sa.Date(), nullable=True))
    op.create_check_constraint(
        "ck_homework_dates", "homework_tasks", "starts_on IS NULL OR starts_on <= due_date"
    )


def downgrade() -> None:
    op.drop_constraint("ck_homework_dates", "homework_tasks", type_="check")
    op.drop_column("homework_tasks", "starts_on")
