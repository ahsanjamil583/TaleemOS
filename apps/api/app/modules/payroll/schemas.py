import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


class SalaryStructureCreate(BaseModel):
    staff_id: uuid.UUID
    base_salary_paisa: int = Field(ge=0)
    allowances_paisa: int = Field(default=0, ge=0)
    deductions_paisa: int = Field(default=0, ge=0)
    effective_from: date


class SalaryStructureOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    staff_id: uuid.UUID
    base_salary_paisa: int
    allowances_paisa: int
    deductions_paisa: int
    effective_from: date
    is_active: bool


class PayrollPrepareRequest(BaseModel):
    period_key: str = Field(min_length=4, max_length=32)


class PayslipOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    payroll_run_id: uuid.UUID
    staff_id: uuid.UUID
    base_salary_paisa: int
    allowances_paisa: int
    deductions_paisa: int
    unpaid_leave_days: int
    leave_deduction_paisa: int
    net_pay_paisa: int


class MyPayslipOut(PayslipOut):
    """One posted payslip, as its owner sees it."""

    period_key: str
    posted_at: datetime | None


class SalariesPaidRequest(BaseModel):
    paid_on: date | None = None


class PayrollRunOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    period_key: str
    status: str
    total_net_paisa: int
    # How much of this month is already in the cashbook as an expense.
    cashbook_paisa: int = 0
    posted_at: datetime | None
    created_at: datetime
    payslips: list[PayslipOut] = []
