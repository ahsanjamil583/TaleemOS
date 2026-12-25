"""Add school_rooms, school_periods, timetable_slots, and cover_assignments with RLS."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261224_0034"
down_revision = "20261224_0033"
branch_labels = None
depends_on = None


def _enable_school_rls(table_name: str) -> None:
    op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"""
        CREATE POLICY {table_name}_school_isolation ON {table_name}
        USING (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        WITH CHECK (school_id = NULLIF(current_setting('app.current_school_id', true), '')::uuid)
        """
    )
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table_name} TO taleemos_runtime")


def upgrade() -> None:
    op.create_table(
        "school_rooms",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="40"),
        sa.UniqueConstraint("school_id", "id", name="uq_school_rooms_school_id_id"),
        sa.UniqueConstraint("school_id", "name", name="uq_school_rooms_name"),
    )
    op.create_index("ix_school_rooms_school_id", "school_rooms", ["school_id"])

    op.create_table(
        "school_periods",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("code", sa.String(24), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.UniqueConstraint("school_id", "id", name="uq_school_periods_school_id_id"),
        sa.UniqueConstraint("school_id", "code", name="uq_school_periods_code"),
    )
    op.create_index("ix_school_periods_school_id", "school_periods", ["school_id"])

    op.create_table(
        "timetable_slots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("period_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("section_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("room_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="published"),
        sa.UniqueConstraint("school_id", "id", name="uq_timetable_slots_school_id_id"),
        sa.CheckConstraint("day_of_week >= 1 AND day_of_week <= 7", name="ck_timetable_day"),
        sa.CheckConstraint("status IN ('published', 'archived')", name="ck_timetable_status"),
        sa.ForeignKeyConstraint(["school_id", "period_id"], ["school_periods.school_id", "school_periods.id"], name="fk_tt_period_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "section_id"], ["sections.school_id", "sections.id"], name="fk_tt_section_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "subject_id"], ["subjects.school_id", "subjects.id"], name="fk_tt_subject_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_tt_staff_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "room_id"], ["school_rooms.school_id", "school_rooms.id"], name="fk_tt_room_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_timetable_slots_school_id", "timetable_slots", ["school_id"])

    op.create_table(
        "cover_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("timetable_slot_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("cover_date", sa.Date(), nullable=False),
        sa.Column("absent_staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("substitute_staff_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="active"),
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("status IN ('active', 'cancelled', 'expired')", name="ck_cover_status"),
        sa.ForeignKeyConstraint(["school_id", "timetable_slot_id"], ["timetable_slots.school_id", "timetable_slots.id"], name="fk_cover_slot_school", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id", "absent_staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_cover_absent_staff_school", ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["school_id", "substitute_staff_id"], ["staff_profiles.school_id", "staff_profiles.id"], name="fk_cover_sub_staff_school", ondelete="RESTRICT"),
    )
    op.create_index("ix_cover_assignments_school_id", "cover_assignments", ["school_id"])

    _enable_school_rls("school_rooms")
    _enable_school_rls("school_periods")
    _enable_school_rls("timetable_slots")
    _enable_school_rls("cover_assignments")


def downgrade() -> None:
    op.drop_table("cover_assignments")
    op.drop_table("timetable_slots")
    op.drop_table("school_periods")
    op.drop_table("school_rooms")
