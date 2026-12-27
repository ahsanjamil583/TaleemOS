"""Give lesson plans terms, week numbers, end dates, topics and detailed content.

Existing plans keep their text and versions; each week's versions get one shared week_key.

Revision ID: 20261227_0056
Revises: 20261227_0055
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "20261227_0056"
down_revision = "20261227_0055"
branch_labels = None
depends_on = None

PLANS, TOPICS = "lesson_plan_versions", "syllabus_topic_plans"
TEXTS = ("objectives", "resources", "homework", "assessment")


def upgrade() -> None:
    op.add_column(PLANS, sa.Column("week_key", UUID(as_uuid=True), nullable=True))
    op.add_column(PLANS, sa.Column("term_id", UUID(as_uuid=True), nullable=True))
    op.add_column(PLANS, sa.Column("week_number", sa.Integer(), nullable=True))
    op.add_column(PLANS, sa.Column("week_end", sa.Date(), nullable=True))
    for name in TEXTS:
        op.add_column(PLANS, sa.Column(name, sa.Text(), nullable=False, server_default=""))
    op.add_column(PLANS, sa.Column("topics_json", JSONB(), nullable=False, server_default="[]"))
    # The table owner must see every school's rows to give old plans their key.
    op.execute(f"ALTER TABLE {PLANS} NO FORCE ROW LEVEL SECURITY")
    op.execute(
        f"UPDATE {PLANS} SET week_key = md5(concat_ws('|', school_id, section_id, subject_id, week_start))::uuid"
    )
    op.execute(f"ALTER TABLE {PLANS} FORCE ROW LEVEL SECURITY")
    op.alter_column(PLANS, "week_key", nullable=False)
    op.create_index("ix_lesson_plan_week", PLANS, ["school_id", "week_key", "version"])
    op.drop_constraint("ck_lesson_plan_status", PLANS, type_="check")
    op.create_check_constraint(
        "ck_lesson_plan_status", PLANS, "status IN ('draft', 'submitted', 'returned', 'reviewed', 'removed')"
    )
    op.create_check_constraint("ck_lesson_plan_dates", PLANS, "week_end IS NULL OR week_end >= week_start")
    op.add_column(TOPICS, sa.Column("term_id", UUID(as_uuid=True), nullable=True))
    for table, name in ((PLANS, "fk_lp_term_school"), (TOPICS, "fk_syl_term_school")):
        op.create_foreign_key(
            name, table, "terms", ["school_id", "term_id"], ["school_id", "id"], ondelete="RESTRICT"
        )


def downgrade() -> None:
    op.drop_constraint("fk_syl_term_school", TOPICS, type_="foreignkey")
    op.drop_column(TOPICS, "term_id")
    op.drop_constraint("fk_lp_term_school", PLANS, type_="foreignkey")
    op.drop_constraint("ck_lesson_plan_dates", PLANS, type_="check")
    op.drop_constraint("ck_lesson_plan_status", PLANS, type_="check")
    op.execute(f"ALTER TABLE {PLANS} NO FORCE ROW LEVEL SECURITY")
    op.execute(f"UPDATE {PLANS} SET status = 'draft' WHERE status IN ('returned', 'removed')")
    op.execute(f"ALTER TABLE {PLANS} FORCE ROW LEVEL SECURITY")
    op.create_check_constraint("ck_lesson_plan_status", PLANS, "status IN ('draft', 'submitted', 'reviewed')")
    op.drop_index("ix_lesson_plan_week", table_name=PLANS)
    for name in ("topics_json", *TEXTS, "week_end", "week_number", "term_id", "week_key"):
        op.drop_column(PLANS, name)
