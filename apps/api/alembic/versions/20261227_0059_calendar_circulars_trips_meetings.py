"""Calendar times and audiences, circular publishing, trip details, and parent meeting days.

Every existing row stays as it is: events are all-day, circulars go to everyone, forms cost nothing.

Revision ID: 20261227_0059
Revises: 20261227_0058
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "20261227_0059"
down_revision = "20261227_0058"
branch_labels = None
depends_on = None

EVENTS, CIRCULARS, ACKS = "calendar_events", "circulars", "circular_acknowledgements"
FORMS, SLOTS, MEETINGS = "trip_consent_forms", "meeting_slots", "parent_meetings"
SAME_SCHOOL = "school_id = (NULLIF(current_setting('app.current_school_id', true), ''))::uuid"
AUDIENCES = "audience IN ('everyone', 'parents', 'staff', 'teachers')"


def _ids(name: str) -> sa.Column:
    return sa.Column(name, ARRAY(UUID(as_uuid=True)), nullable=False, server_default="{}")


def _update(table: str, sql: str) -> None:
    # The table owner must see every school's rows.
    op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
    op.execute(sql)
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")


def _check(name: str, table: str, condition: str) -> None:
    op.drop_constraint(name, table, type_="check")
    op.create_check_constraint(name, table, condition)


def upgrade() -> None:
    for table in (EVENTS, CIRCULARS, FORMS):
        op.add_column(table, _ids("section_ids"))
        _update(table, f"UPDATE {table} SET section_ids = ARRAY[section_id] WHERE section_id IS NOT NULL")
    for table in (EVENTS, CIRCULARS):
        op.add_column(table, sa.Column("audience", sa.String(16), nullable=False, server_default="everyone"))
        op.create_check_constraint(f"ck_{table}_audience", table, AUDIENCES)

    op.add_column(EVENTS, sa.Column("starts_at", sa.Time(), nullable=True))
    op.add_column(EVENTS, sa.Column("ends_at", sa.Time(), nullable=True))

    op.add_column(CIRCULARS, sa.Column("priority", sa.String(16), nullable=False, server_default="normal"))
    op.add_column(CIRCULARS, _ids("attachment_ids"))
    op.add_column(CIRCULARS, sa.Column("publish_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_circulars_priority", CIRCULARS, "priority IN ('normal', 'important', 'urgent')"
    )
    _check(
        "ck_circulars_status",
        CIRCULARS,
        "status IN ('draft', 'published', 'pending_approval', 'rejected', 'cancelled')",
    )

    # Staff confirm a circular under their own login, parents under their guardian record.
    op.alter_column(ACKS, "guardian_id", nullable=True)
    op.add_column(ACKS, sa.Column("membership_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_circ_ack_membership_school",
        ACKS,
        "memberships",
        ["school_id", "membership_id"],
        ["school_id", "id"],
        ondelete="CASCADE",
    )
    op.create_check_constraint("ck_circ_ack_one_person", ACKS, "num_nonnulls(guardian_id, membership_id) = 1")
    op.create_unique_constraint(
        "uq_circular_ack_version_member", ACKS, ["school_id", "circular_id", "circular_version", "membership_id"]
    )

    for column in (
        sa.Column("destination", sa.String(200), nullable=True),
        sa.Column("starts_at", sa.Time(), nullable=True),
        sa.Column("ends_at", sa.Time(), nullable=True),
        sa.Column("meeting_point", sa.String(200), nullable=True),
        sa.Column("transport", sa.String(200), nullable=True),
        sa.Column("in_charge", sa.String(200), nullable=True),
        sa.Column("bring", sa.String(500), nullable=True),
        sa.Column("fee_paisa", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("respond_by", sa.Date(), nullable=True),
    ):
        op.add_column(FORMS, column)
    op.create_check_constraint("ck_trip_consent_fee", FORMS, "fee_paisa >= 0")
    _check("ck_trip_consent_status", FORMS, "status IN ('active', 'closed', 'cancelled')")

    op.create_table(
        MEETINGS,
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("meeting_date", sa.Date(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column("slot_minutes", sa.Integer(), nullable=False),
        sa.Column("gap_minutes", sa.Integer(), nullable=False),
        sa.Column("break_starts_at", sa.Time(), nullable=True),
        sa.Column("break_ends_at", sa.Time(), nullable=True),
        sa.Column("location", sa.String(200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("book_by", sa.Date(), nullable=True),
        _ids("section_ids"),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column(
            "created_by_user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("school_id", "id", name="uq_parent_meetings_school_id_id"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_parent_meetings_times"),
        sa.CheckConstraint("status IN ('scheduled', 'cancelled')", name="ck_parent_meetings_status"),
    )
    op.create_index("ix_parent_meetings_date", MEETINGS, ["school_id", "meeting_date"])
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {MEETINGS} TO taleemos_runtime")
    op.execute(f"ALTER TABLE {MEETINGS} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {MEETINGS} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {MEETINGS}_tenant_isolation ON {MEETINGS} USING ({SAME_SCHOOL}) WITH CHECK ({SAME_SCHOOL})"
    )

    op.add_column(SLOTS, sa.Column("meeting_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_ms_meeting_school", SLOTS, MEETINGS, ["school_id", "meeting_id"], ["school_id", "id"], ondelete="CASCADE"
    )
    # The database itself refuses a second booking of a teacher by the same child on one meeting day.
    op.execute(
        f"CREATE UNIQUE INDEX uq_meeting_slots_one_per_child ON {SLOTS} (school_id, meeting_id, staff_id, student_id) "
        "WHERE meeting_id IS NOT NULL AND status = 'booked'"
    )
    op.execute(
        f"CREATE UNIQUE INDEX uq_meeting_slots_teacher_time ON {SLOTS} (school_id, staff_id, slot_date, starts_at) "
        "WHERE meeting_id IS NOT NULL AND status <> 'cancelled'"
    )


def downgrade() -> None:
    op.execute("DROP INDEX uq_meeting_slots_teacher_time")
    op.execute("DROP INDEX uq_meeting_slots_one_per_child")
    op.drop_constraint("fk_ms_meeting_school", SLOTS, type_="foreignkey")
    op.drop_column(SLOTS, "meeting_id")
    op.drop_table(MEETINGS)

    _update(FORMS, f"UPDATE {FORMS} SET status = 'closed' WHERE status = 'cancelled'")
    _check("ck_trip_consent_status", FORMS, "status IN ('active', 'closed')")
    op.drop_constraint("ck_trip_consent_fee", FORMS, type_="check")
    for name in (
        "destination", "starts_at", "ends_at", "meeting_point", "transport", "in_charge", "bring", "fee_paisa",
        "respond_by",
    ):  # fmt: skip
        op.drop_column(FORMS, name)

    _update(ACKS, f"DELETE FROM {ACKS} WHERE guardian_id IS NULL")
    op.drop_constraint("uq_circular_ack_version_member", ACKS, type_="unique")
    op.drop_constraint("ck_circ_ack_one_person", ACKS, type_="check")
    op.drop_constraint("fk_circ_ack_membership_school", ACKS, type_="foreignkey")
    op.drop_column(ACKS, "membership_id")
    op.alter_column(ACKS, "guardian_id", nullable=False)

    _update(CIRCULARS, f"UPDATE {CIRCULARS} SET status = 'cancelled' WHERE status = 'draft'")
    _check(
        "ck_circulars_status", CIRCULARS, "status IN ('published', 'pending_approval', 'rejected', 'cancelled')"
    )
    op.drop_constraint("ck_circulars_priority", CIRCULARS, type_="check")
    for name in ("priority", "attachment_ids", "publish_at"):
        op.drop_column(CIRCULARS, name)
    op.drop_column(EVENTS, "starts_at")
    op.drop_column(EVENTS, "ends_at")
    for table in (EVENTS, CIRCULARS):
        op.drop_constraint(f"ck_{table}_audience", table, type_="check")
        op.drop_column(table, "audience")
    for table in (EVENTS, CIRCULARS, FORMS):
        op.drop_column(table, "section_ids")
