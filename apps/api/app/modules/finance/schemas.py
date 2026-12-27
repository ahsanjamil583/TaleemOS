import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class FeeRuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: Literal[
        "tuition", "transport", "computer", "laboratory", "examination", "admission", "other"
    ]
    billing_frequency: Literal["monthly", "quarterly", "annual", "one_off"] = "monthly"
    class_level_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    amount_paisa: int = Field(gt=0)
    late_fee_paisa: int = Field(default=0, ge=0)
    effective_from: date
    effective_to: date | None = None
    is_active: bool = True


class FeeRuleOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    name: str
    category: str
    billing_frequency: str
    class_level_id: uuid.UUID | None
    student_id: uuid.UUID | None
    amount_paisa: int
    late_fee_paisa: int
    effective_from: date
    effective_to: date | None
    is_active: bool


class FeeConcessionCreate(BaseModel):
    student_id: uuid.UUID
    fee_rule_id: uuid.UUID | None = None
    concession_type: Literal["sibling", "scholarship", "concession"]
    amount_paisa: int = Field(gt=0)
    reason: str = Field(min_length=2, max_length=300)
    status: Literal["pending", "approved", "rejected"] = "approved"


class FeeConcessionOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    fee_rule_id: uuid.UUID | None
    concession_type: str
    amount_paisa: int
    reason: str
    status: str
    created_at: datetime


class BillingRunRequest(BaseModel):
    period_key: str = Field(min_length=4, max_length=32)
    due_date: date
    class_level_id: uuid.UUID | None = None
    enrolment_id: uuid.UUID | None = None
    dry_run: bool = False


class BillingPreviewItem(BaseModel):
    student_id: uuid.UUID
    student_name: str
    enrolment_id: uuid.UUID
    subtotal_paisa: int
    discount_paisa: int
    net_amount_paisa: int
    prior_arrears_paisa: int
    total_payable_paisa: int
    already_billed: bool


class BillingRunResponse(BaseModel):
    period_key: str
    dry_run: bool
    invoices_created: int
    invoices_skipped: int
    total_net_paisa: int
    items: list[BillingPreviewItem]


class FeeInvoiceLineOut(BaseModel):
    id: uuid.UUID
    fee_rule_id: uuid.UUID
    description: str
    gross_paisa: int
    discount_paisa: int
    net_paisa: int
    paid_paisa: int


class FeeInvoiceOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    enrolment_id: uuid.UUID
    invoice_number: str
    period_key: str
    due_date: date
    subtotal_paisa: int
    discount_paisa: int
    net_amount_paisa: int
    paid_paisa: int
    prior_arrears_paisa: int
    status: str
    lines: list[FeeInvoiceLineOut] = []


class FeeReminderOut(BaseModel):
    invoice_id: uuid.UUID
    invoice_number: str
    student_id: uuid.UUID
    student_name: str
    period_key: str
    due_date: date
    balance_due_paisa: int
    days_overdue: int


class PaymentCreateRequest(BaseModel):
    student_id: uuid.UUID
    receipt_number: str = Field(min_length=2, max_length=64)
    payment_method: Literal["cash", "bank_transfer", "cheque", "online"]
    amount_paisa: int = Field(gt=0)
    payment_date: date
    reference: str | None = Field(default=None, max_length=120)
    campus_id: uuid.UUID | None = None


class FeeAllocationOut(BaseModel):
    id: uuid.UUID
    invoice_line_id: uuid.UUID
    amount_paisa: int
    reversed_at: datetime | None


class FeePaymentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    receipt_number: str
    payment_method: str
    amount_paisa: int
    payment_date: date
    reference: str | None
    status: str
    created_at: datetime
    allocations: list[FeeAllocationOut] = []


class FamilyBillingSummaryOut(BaseModel):
    student_id: uuid.UUID
    total_billed_paisa: int
    total_paid_paisa: int
    balance_due_paisa: int
    invoices: list[FeeInvoiceOut]
    payments: list[FeePaymentOut]


class CashbookEntryCreate(BaseModel):
    campus_id: uuid.UUID | None = None
    entry_date: date
    entry_type: Literal["receipt", "other_income", "expense", "refund"]
    category: str = Field(min_length=2, max_length=64)
    amount_paisa: int = Field(gt=0)
    description: str = Field(min_length=2, max_length=300)


class CashbookEntryOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    entry_date: date
    entry_type: str
    category: str
    amount_paisa: int
    description: str
    source_payment_id: uuid.UUID | None
    status: str
    created_at: datetime


class DailyCashbookSummaryOut(BaseModel):
    period_key: str
    opening_balance_paisa: int
    total_receipts_paisa: int
    total_other_income_paisa: int
    total_expenses_paisa: int
    total_refunds_paisa: int
    pending_expenses_paisa: int = 0
    closing_balance_paisa: int
    status: str = "open"
    entries: list[CashbookEntryOut]


class BankSettlementCreate(BaseModel):
    settlement_date: date
    reference: str = Field(min_length=2, max_length=120)
    amount_paisa: int = Field(gt=0)


class BankSettlementOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    settlement_date: date
    reference: str
    amount_paisa: int
    matched_payment_id: uuid.UUID | None
    match_status: str


class RefundRequest(BaseModel):
    refund_date: date
    reason: str = Field(min_length=3, max_length=300)
    campus_id: uuid.UUID | None = None


class FinancePeriodOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    period_key: str
    opening_balance_paisa: int
    closing_balance_paisa: int | None
    status: str
    closed_at: datetime | None
    reopened_at: datetime | None
    reopen_reason: str | None


class PeriodCloseRequest(BaseModel):
    period_key: str = Field(min_length=4, max_length=32)


class PeriodReopenRequest(BaseModel):
    period_key: str = Field(min_length=4, max_length=32)
    reason: str = Field(min_length=5, max_length=300)


class CampusFinancialRow(BaseModel):
    campus_id: uuid.UUID | None
    campus_name: str
    receipts_paisa: int
    other_income_paisa: int
    expenses_paisa: int
    refunds_paisa: int
    net_paisa: int


class CampusFinancialReportOut(BaseModel):
    period_key: str
    rows: list[CampusFinancialRow]


class ProviderBindingCreate(BaseModel):
    provider_code: Literal["jazzcash", "easypaisa", "bank_sandbox"]
    account_ref: str = Field(min_length=3, max_length=120)
    is_enabled: bool = True


class ProviderBindingOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    provider_code: str
    account_ref: str
    sandbox_mode: bool
    is_enabled: bool

    @classmethod
    def mask_ref(cls, value: str) -> str:
        if len(value) <= 4:
            return "*" * len(value)
        return ("*" * max(4, len(value) - 4)) + value[-4:]


class OnlineIntentCreate(BaseModel):
    student_id: uuid.UUID
    invoice_id: uuid.UUID | None = None
    provider_code: Literal["jazzcash", "easypaisa", "bank_sandbox"]
    amount_paisa: int = Field(gt=0)


class OnlineIntentOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    student_id: uuid.UUID
    provider_code: str
    intent_ref: str
    amount_paisa: int
    status: str
    payment_id: uuid.UUID | None
    created_at: datetime


class ProviderWebhookPayload(BaseModel):
    account_ref: str
    provider_event_id: str
    intent_ref: str
    event_type: Literal["payment.succeeded", "payment.pending", "payment.failed", "payment.reversed"]
    amount_paisa: int = Field(gt=0)
    signature_hex: str
