import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StaffProfile(Base):
    """School-owned employee directory profile (excludes payroll/salary fields)."""

    __tablename__ = "staff_profiles"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_staff_profiles_school_id_id"),
        UniqueConstraint("school_id", "membership_id", name="uq_staff_profiles_school_membership"),
        UniqueConstraint("school_id", "employee_code", name="uq_staff_profiles_school_code"),
        ForeignKeyConstraint(
            ["school_id", "membership_id"],
            ["memberships.school_id", "memberships.id"],
            name="fk_staff_profiles_membership_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_staff_profiles_campus_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    membership_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    employee_code: Mapped[str] = mapped_column(String(50), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    designation: Mapped[str] = mapped_column(String(120), nullable=False, default="Teacher")
    qualification: Mapped[str | None] = mapped_column(String(200), nullable=True)
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TeachingAssignment(Base):
    """Dated class/section and optional subject assignment for a staff member."""

    __tablename__ = "teaching_assignments"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_teaching_assignments_school_id_id"),
        CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="ck_teaching_dates"),
        ForeignKeyConstraint(
            ["school_id", "staff_profile_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_teaching_assignments_staff_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_teaching_assignments_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "subject_id"],
            ["subjects.school_id", "subjects.id"],
            name="fk_teaching_assignments_subject_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_profile_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
