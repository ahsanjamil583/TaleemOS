import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class StaffAttendanceRecord(Base):
    """Daily staff check-in/register record separate from student attendance."""

    __tablename__ = "staff_attendance_records"
    __table_args__ = (
        UniqueConstraint("school_id", "staff_id", "attendance_date", name="uq_staff_att_day"),
        CheckConstraint(
            "status IN ('present', 'late', 'absent', 'on_leave')",
            name="ck_staff_att_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_staff_att_staff_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    attendance_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    check_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    correction_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    corrected_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class StaffLeaveBalance(Base):
    """Annual staff leave balance by leave_type."""

    __tablename__ = "staff_leave_balances"
    __table_args__ = (
        UniqueConstraint("school_id", "staff_id", "leave_type", "year", name="uq_staff_leave_bal"),
        CheckConstraint("allocated_days >= 0 AND used_days >= 0", name="ck_staff_leave_bal_nonneg"),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_staff_bal_staff_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(32), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    allocated_days: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    used_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class StaffLeaveRequest(Base):
    """Staff leave request routed to principal/owner."""

    __tablename__ = "staff_leave_requests"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_staff_leave_req_school_id_id"),
        CheckConstraint("end_date >= start_date", name="ck_staff_leave_req_dates"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_staff_leave_req_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_staff_req_staff_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(32), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    days_count: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StaffLeaveDay(Base):
    """Per-day reservation ensuring overlapping approved leave cannot consume the same day twice."""

    __tablename__ = "staff_leave_days"
    __table_args__ = (
        UniqueConstraint("school_id", "staff_id", "leave_date", name="uq_staff_leave_days_unique"),
        ForeignKeyConstraint(
            ["school_id", "leave_request_id"],
            ["staff_leave_requests.school_id", "staff_leave_requests.id"],
            name="fk_staff_leave_days_req_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    leave_request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    leave_date: Mapped[date] = mapped_column(Date, nullable=False)
