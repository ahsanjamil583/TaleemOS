import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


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
    period_key: str = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")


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
    paid_paisa: int = 0
    outstanding_paisa: int = 0
    payment_status: str = "unpaid"


class MyPayslipOut(PayslipOut):
    """One approved or posted payslip, as its owner sees it."""

    period_key: str
    run_status: str = "approved"
    posted_at: datetime | None
    approved_at: datetime | None = None
    payments: list["SalaryPaymentOut"] = Field(default_factory=list)


class SalariesPaidRequest(BaseModel):
    financial_account_id: uuid.UUID | None = None
    paid_on: date | None = None


class PayrollPostRequest(SalariesPaidRequest):
    reviewed_revision: str | None = Field(default=None, max_length=64)


class PayrollApproveRequest(BaseModel):
    reviewed_revision: str | None = Field(default=None, max_length=64)


class SalaryPaymentCreateRequest(BaseModel):
    financial_account_id: uuid.UUID
    payment_method: Literal["cash", "bank_transfer", "easypaisa", "jazzcash", "other"]
    amount_paisa: int = Field(gt=0)
    payment_date: date
    transaction_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=300)


class BulkSalaryPayRequest(BaseModel):
    financial_account_id: uuid.UUID
    payment_method: Literal["cash", "bank_transfer", "easypaisa", "jazzcash", "other"]
    payment_date: date
    transaction_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=300)
    payslip_ids: list[uuid.UUID] | None = None


class SalaryPaymentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    payroll_run_id: uuid.UUID
    payslip_id: uuid.UUID
    staff_id: uuid.UUID
    financial_account_id: uuid.UUID
    account_name: str
    payment_method: str
    amount_paisa: int
    payment_date: date
    reference: str
    transaction_reference: str | None
    notes: str | None
    status: str
    created_at: datetime


class SalaryPaymentReverseRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=300)
    reversal_date: date | None = None

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 5:
            raise ValueError("Reason must be at least 5 non-whitespace characters")
        return s


class PayrollReopenRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=300)

    @field_validator("reason")
    @classmethod
    def _clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 5:
            raise ValueError("Reason must be at least 5 non-whitespace characters")
        return s


class FinancialReversalOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    salary_payment_id: uuid.UUID
    financial_account_id: uuid.UUID
    amount_paisa: int
    reversal_date: date
    reason: str
    created_at: datetime


class LegacySalaryEntry(BaseModel):
    id: uuid.UUID
    entry_date: date
    amount_paisa: int
    reversed: bool


class LegacyCorrection(SalaryPaymentReverseRequest):
    confirmed_error_or_recovery: Literal[True]


class PayrollRunOut(BaseModel):
    missing_staff_ids: list[uuid.UUID] = Field(default_factory=list)
    needs_recalculation: bool = False
    revision: str | None = None
    id: uuid.UUID
    school_id: uuid.UUID
    period_key: str
    status: str
    total_net_paisa: int
    paid_paisa: int = 0
    outstanding_paisa: int = 0
    payment_status: str = "unpaid"
    legacy_review_required: bool = False
    legacy_entries: list[LegacySalaryEntry] = Field(default_factory=list)
    # How much of this month is already in the cashbook as an expense.
    cashbook_paisa: int = 0
    approved_at: datetime | None = None
    posted_at: datetime | None
    created_at: datetime
    payslips: list[PayslipOut] = []
