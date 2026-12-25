import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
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


class SalaryStructure(Base):
    """Effective-dated employee salary rule in integer paisa."""

    __tablename__ = "salary_structures"
    __table_args__ = (
        CheckConstraint(
            "base_salary_paisa >= 0 AND allowances_paisa >= 0 AND deductions_paisa >= 0",
            name="ck_salary_nonneg",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_sal_staff_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    base_salary_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    allowances_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    deductions_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PayrollRun(Base):
    """Monthly payroll run; unique per (school_id, period_key) preventing duplicate postings."""

    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_payroll_runs_school_id_id"),
        UniqueConstraint("school_id", "period_key", name="uq_payroll_runs_period"),
        CheckConstraint("status IN ('prepared', 'approved', 'posted')", name="ck_payroll_run_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="prepared")
    total_net_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    prepared_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    posted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Payslip(Base):
    """Individual employee payslip in integer paisa."""

    __tablename__ = "payslips"
    __table_args__ = (
        UniqueConstraint("school_id", "payroll_run_id", "staff_id", name="uq_payslips_run_staff"),
        ForeignKeyConstraint(
            ["school_id", "payroll_run_id"],
            ["payroll_runs.school_id", "payroll_runs.id"],
            name="fk_ps_run_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "staff_id"],
            ["staff_profiles.school_id", "staff_profiles.id"],
            name="fk_ps_staff_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payroll_run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    staff_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    base_salary_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    allowances_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    deductions_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    unpaid_leave_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    leave_deduction_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_pay_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
