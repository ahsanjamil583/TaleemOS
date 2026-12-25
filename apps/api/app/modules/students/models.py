import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint, Index, select, case,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, column_property
from app.modules.tenancy.models import School

from app.core.db import Base


class Student(Base):
    """School-owned student record with restricted emergency/medical fields."""

    __tablename__ = "students"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_students_school_id_id"),
        UniqueConstraint("school_id", "admission_no", name="uq_students_school_admission_no"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    admission_no: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")

    # Restricted profile fields: visible only with students.read_sensitive
    emergency_contact_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    emergency_contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    medical_notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Enrolment(Base):
    """Dated student placement into a section with unique roll number."""

    __tablename__ = "enrolments"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_enrolments_school_id_id"),
        UniqueConstraint("school_id", "section_id", "roll_no", name="uq_enrolments_section_roll"),
        CheckConstraint("ends_on IS NULL OR ends_on >= starts_on", name="ck_enrolments_dates"),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_enrolments_student_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "section_id"],
            ["sections.school_id", "sections.id"],
            name="fk_enrolments_section_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "school_year_id"],
            ["school_years.school_id", "school_years.id"],
            name="fk_enrolments_year_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_year_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    roll_no: Mapped[str] = mapped_column(String(32), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class Movement(Base):
    __tablename__ = "student_movements"
    __table_args__ = (
        UniqueConstraint("school_id","student_id","effective_on"),
        UniqueConstraint("school_id","from_id","kind"),
        UniqueConstraint("school_id","to_id"),
        CheckConstraint("kind IN ('transfer','withdrawal','graduation','readmission')"),
        ForeignKeyConstraint(["school_id","student_id"],["students.school_id","students.id"]),
        ForeignKeyConstraint(["school_id","from_id"],["enrolments.school_id","enrolments.id"]),
        ForeignKeyConstraint(["school_id","to_id"],["enrolments.school_id","enrolments.id"]),
        Index("ix_movement_register","school_id","kind","effective_on"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True,default=uuid.uuid4)
    school_id: Mapped[uuid.UUID]
    student_id: Mapped[uuid.UUID]
    from_id: Mapped[uuid.UUID]
    to_id: Mapped[uuid.UUID | None]
    effective_on: Mapped[date]
    kind: Mapped[str]
    reason: Mapped[str]
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True),server_default=func.now())


def school_day(school_id):
    return select(func.timezone(School.timezone,func.now()).cast(Date)).where(
        School.id==school_id).correlate_except(School).scalar_subquery()


def status_at(day):
    latest = select(Movement.kind).where(Movement.school_id==Student.school_id,
        Movement.student_id==Student.id,Movement.effective_on<=day).order_by(
        Movement.effective_on.desc()).limit(1).correlate_except(Movement).scalar_subquery()
    return case({"withdrawal":"withdrawn","graduation":"graduated","readmission":"active",
                 "transfer":"active"},value=latest,else_=Student.status)


Student.current_status = column_property(status_at(school_day(Student.school_id)))
