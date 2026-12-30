import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SchoolRoom(Base):
    """School room for timetable conflict checking."""

    __tablename__ = "school_rooms"
    __table_args__ = (
        ForeignKeyConstraint(["school_id", "campus_id"], ["campuses.school_id", "campuses.id"],
                             name="fk_school_room_campus", ondelete="RESTRICT"),
        UniqueConstraint("school_id", "id", name="uq_school_rooms_school_id_id"),
        UniqueConstraint("school_id", "name", name="uq_school_rooms_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=40)


class SchoolPeriod(Base):
    """School timetable period definition."""

    __tablename__ = "school_periods"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_school_periods_school_id_id"),
        UniqueConstraint("school_id", "code", name="uq_school_periods_code"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    starts_at: Mapped[time] = mapped_column(Time, nullable=False)
    ends_at: Mapped[time] = mapped_column(Time, nullable=False)


class TimetableSlot(Base):
    """Dated teacher/room/section timetable allocation with clash prevention."""

    __tablename__ = "timetable_slots"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_timetable_slots_school_id_id"),
        CheckConstraint("day_of_week >= 1 AND day_of_week <= 7", name="ck_timetable_day"),
        CheckConstraint("status IN ('published', 'archived')", name="ck_timetable_status"),
        ForeignKeyConstraint(
            ["school_id", "period_id"],
            ["school_periods.school_id", "school_periods.id"],
            name="fk_tt_period_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_tt_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_tt_subject_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_tt_staff_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "room_id"],
            ["school_rooms.school_id", "school_rooms.id"],
            name="fk_tt_room_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="published")


class CoverAssignment(Base):
    """Temporary substitute assignment with automatic access expiry/revocation."""

    __tablename__ = "cover_assignments"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'cancelled', 'expired')", name="ck_cover_status"),
        ForeignKeyConstraint(
            ["school_id", "timetable_slot_id"],
            ["timetable_slots.school_id", "timetable_slots.id"],
            name="fk_cover_slot_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "absent_staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_cover_absent_staff_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "substitute_staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_cover_sub_staff_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    timetable_slot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    cover_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    absent_staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    substitute_staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimetableDraftRun(Base):
    """Generated draft timetable run with infeasible-slot reporting and approval gate."""

    __tablename__ = "timetable_draft_runs"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_tt_draft_runs_school_id_id"),
        CheckConstraint("status IN ('draft', 'approved', 'published')", name="ck_tt_draft_run_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="draft")
    infeasible_slots_json: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TimetableDraftSlot(Base):
    """Individual slot within a draft timetable; manual overrides persist on regeneration."""

    __tablename__ = "timetable_draft_slots"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "draft_run_id"],
            ["timetable_draft_runs.school_id", "timetable_draft_runs.id"],
            name="fk_tds_run_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    draft_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    is_manual_override: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
