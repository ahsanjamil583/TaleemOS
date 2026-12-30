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


class FeeRuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: (
        Literal["tuition", "transport", "computer", "laboratory", "examination", "admission", "other"]
        | None
    ) = None
    billing_frequency: Literal["monthly", "quarterly", "annual", "one_off"] | None = None
    class_level_id: uuid.UUID | None = None
    clear_class_level: bool = False
    student_id: uuid.UUID | None = None
    clear_student: bool = False
    amount_paisa: int | None = Field(default=None, gt=0)
    late_fee_paisa: int | None = Field(default=None, ge=0)
    effective_from: date | None = None
    effective_to: date | None = None
    clear_effective_to: bool = False


class FeeRuleStatusUpdate(BaseModel):
    is_active: bool


class FeeRuleOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    name: str
    category: str
    billing_frequency: str
    class_level_id: uuid.UUID | None
    class_level_name: str | None = None
    student_id: uuid.UUID | None
    student_name: str | None = None
    amount_paisa: int
    late_fee_paisa: int
    effective_from: date
    effective_to: date | None
    is_active: bool
    reference_count: int = 0
    can_delete: bool = True
    overlap_warnings: list[str] = Field(default_factory=list)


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
    reminder_days_before: int | None = Field(default=None, ge=0, le=90)
    reminder_days_after: int | None = Field(default=None, ge=1, le=90)
    period_key: str = Field(min_length=4, max_length=32)
    due_date: date
    class_level_id: uuid.UUID | None = None
    enrolment_id: uuid.UUID | None = None
    dry_run: bool = False


class BillingPreviewLineItem(BaseModel):
    fee_rule_id: uuid.UUID
    description: str
    gross_paisa: int
    discount_paisa: int
    net_paisa: int


class BillingPreviewItem(BaseModel):
    student_id: uuid.UUID
    student_name: str
    enrolment_id: uuid.UUID
    class_name: str = ""
    section_name: str = ""
    subtotal_paisa: int
    discount_paisa: int
    net_amount_paisa: int
    prior_arrears_paisa: int
    total_payable_paisa: int
    already_billed: bool
    skip_reason: str | None = None
    lines: list[BillingPreviewLineItem] = Field(default_factory=list)


class BillingRunResponse(BaseModel):
    period_key: str
    dry_run: bool
    invoices_created: int
    invoices_skipped: int
    total_subtotal_paisa: int = 0
    total_discount_paisa: int = 0
    total_net_paisa: int
    total_prior_arrears_paisa: int = 0
    total_payable_paisa: int = 0
    message: str = ""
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
    student_name: str = ""
    admission_no: str = ""
    class_name: str = ""
    section_name: str = ""
    enrolment_id: uuid.UUID
    invoice_number: str
    period_key: str
    due_date: date
    subtotal_paisa: int
    discount_paisa: int
    net_amount_paisa: int
    paid_paisa: int
    prior_arrears_paisa: int
    payment_reference: str | None = None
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
    receipt_number: str | None = Field(default=None, max_length=64)
    payment_method: Literal[
        "cash",
        "bank_transfer",
        "bank_deposit",
        "jazzcash",
        "easypaisa",
        "raast",
        "cheque",
        "online",
    ]
    amount_paisa: int = Field(gt=0)
    payment_date: date
    reference: str | None = Field(default=None, max_length=120)
    campus_id: uuid.UUID | None = None
    receiving_account_id: uuid.UUID | None = None
    cheque_number: str | None = Field(default=None, max_length=64)
    cheque_date: date | None = None
    bank_name: str | None = Field(default=None, max_length=120)
    clearance_status: Literal["confirmed", "pending_clearance"] = "confirmed"
    invoice_ids: list[uuid.UUID] | None = None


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
    receiving_account_id: uuid.UUID | None = None
    cheque_number: str | None = None
    cheque_date: date | None = None
    bank_name: str | None = None
    cleared_at: datetime | None = None
    status: str
    created_at: datetime
    allocations: list[FeeAllocationOut] = []


class FamilyBillingSummaryOut(BaseModel):
    student_id: uuid.UUID
    total_billed_paisa: int
    total_paid_paisa: int
    balance_due_paisa: int
    pending_verification_paisa: int = 0
    invoices: list[FeeInvoiceOut]
    payments: list[FeePaymentOut]


class CashbookEntryCreate(BaseModel):
    campus_id: uuid.UUID | None = None
    financial_account_id: uuid.UUID
    entry_date: date
    entry_type: Literal["other_income", "expense"]
    category: str = Field(min_length=2, max_length=64)
    amount_paisa: int = Field(gt=0)
    description: str = Field(min_length=2, max_length=300)


class CashbookEntryOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    financial_account_id: uuid.UUID | None = None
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
    total_contributions_paisa: int = 0
    total_expenses_paisa: int
    total_salaries_paid_paisa: int = 0
    total_other_expenses_paisa: int = 0
    total_refunds_paisa: int
    pending_expenses_paisa: int = 0
    outstanding_salaries_paisa: int = 0
    projected_balance_after_salaries_paisa: int = 0
    closing_balance_paisa: int
    status: str = "open"
    entries: list[CashbookEntryOut]


class BankSettlementCreate(BaseModel):
    receiving_account_id: uuid.UUID | None = None
    settlement_date: date
    reference: str = Field(min_length=2, max_length=120)
    amount_paisa: int = Field(gt=0)


class BankSettlementOut(BaseModel):
    receipt_numbers: list[str] = Field(default_factory=list)
    receiving_account_id: uuid.UUID | None = None
    id: uuid.UUID
    school_id: uuid.UUID
    settlement_date: date
    reference: str
    amount_paisa: int
    matched_payment_id: uuid.UUID | None
    match_status: str


class RefundRequest(BaseModel):
    financial_account_id: uuid.UUID | None = None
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


class PaymentQRCode(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["image/png", "image/jpeg"]
    content_base64: str = Field(min_length=4, max_length=7_000_000)


class VerificationSection(BaseModel):
    campus_id: uuid.UUID
    campus: str
    class_id: uuid.UUID
    class_name: str
    section_id: uuid.UUID
    section: str


class SchoolPaymentAccountCreate(BaseModel):
    campus_id: uuid.UUID | None = None
    method_type: Literal[
        "bank_transfer", "bank_deposit", "jazzcash", "easypaisa", "raast", "other"
    ]
    label: str = Field(min_length=2, max_length=120)
    account_title: str = Field(min_length=2, max_length=200)
    bank_name: str | None = Field(default=None, max_length=120)
    account_number: str | None = Field(default=None, max_length=64)
    iban: str | None = Field(default=None, max_length=64)
    mobile_number: str | None = Field(default=None, max_length=32)
    instructions_en: str | None = Field(default=None, max_length=1000)
    instructions_ur: str | None = Field(default=None, max_length=1000)
    is_default: bool = False
    is_active: bool = True


class SchoolPaymentAccountUpdate(BaseModel):
    campus_id: uuid.UUID | None = None
    label: str | None = Field(default=None, min_length=2, max_length=120)
    account_title: str | None = Field(default=None, min_length=2, max_length=200)
    bank_name: str | None = Field(default=None, max_length=120)
    account_number: str | None = Field(default=None, max_length=64)
    iban: str | None = Field(default=None, max_length=64)
    mobile_number: str | None = Field(default=None, max_length=32)
    instructions_en: str | None = Field(default=None, max_length=1000)
    instructions_ur: str | None = Field(default=None, max_length=1000)
    is_default: bool | None = None
    is_active: bool | None = None


class SchoolPaymentAccountOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    method_type: str
    label: str
    account_title: str
    bank_name: str | None
    account_number: str | None
    iban: str | None
    mobile_number: str | None
    instructions_en: str | None
    instructions_ur: str | None
    qr_file_id: uuid.UUID | None
    is_default: bool
    is_active: bool
    created_at: datetime


class FinancialSequenceOut(BaseModel):
    seq_type: Literal["receipt", "challan", "payment_ref"]
    period_year: int
    prefix: str
    last_value: int


class FinancialSequenceUpdate(BaseModel):
    seq_type: Literal["receipt", "challan", "payment_ref"]
    period_year: int | None = None
    prefix: str = Field(min_length=1, max_length=24)


class FinanceStudentSearchItem(BaseModel):
    id: uuid.UUID
    admission_no: str
    full_name: str
    section_name: str | None = None
    roll_no: str | None = None


class SubmissionAllocationInput(BaseModel):
    student_id: uuid.UUID
    invoice_id: uuid.UUID
    amount_paisa: int = Field(gt=0)


class PaymentSubmissionCreate(BaseModel):
    payment_method: Literal[
        "bank_transfer", "bank_deposit", "jazzcash", "easypaisa", "raast", "other"
    ]
    receiving_account_id: uuid.UUID | None = None
    amount_paisa: int = Field(gt=0)
    payment_date: date
    transaction_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["application/pdf", "image/png", "image/jpeg"]
    content_base64: str = Field(min_length=4)
    allocations: list[SubmissionAllocationInput] = Field(min_length=1)


class SubmissionAllocationOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    invoice_id: uuid.UUID
    invoice_number: str
    period_key: str
    amount_paisa: int


class SubmissionReviewHistoryOut(BaseModel):
    id: uuid.UUID
    action: str
    reason: str | None
    notes: str | None
    created_at: datetime


class PaymentSubmissionOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    guardian_id: uuid.UUID
    guardian_name: str
    payment_method: str
    receiving_account_id: uuid.UUID | None
    receiving_account_label: str | None = None
    amount_paisa: int
    payment_date: date
    transaction_reference: str | None
    notes: str | None
    proof_file_id: uuid.UUID | None
    proof_filename: str | None = None
    status: str
    rejection_reason: str | None
    review_notes: str | None
    reviewed_at: datetime | None
    approved_payment_id: uuid.UUID | None
    superseded_by_id: uuid.UUID | None
    created_at: datetime
    allocations: list[SubmissionAllocationOut] = []
    history: list[SubmissionReviewHistoryOut] = []
    possible_duplicate: bool = False


class VerificationQueueSummaryOut(BaseModel):
    pending_count: int
    pending_amount_paisa: int
    approved_today_count: int
    rejected_today_count: int
    possible_duplicates_count: int


class PaymentVerificationQueueOut(BaseModel):
    summary: VerificationQueueSummaryOut
    items: list[PaymentSubmissionOut]


class SubmissionApproveRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=500)
    campus_id: uuid.UUID | None = None


class SubmissionRejectRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=300)
    notes: str | None = Field(default=None, max_length=500)


class FinanceAnalyticsSummaryOut(BaseModel):
    period_key: str
    total_billed_paisa: int
    confirmed_collection_paisa: int
    outstanding_fees_paisa: int
    pending_verification_paisa: int
    overdue_fees_paisa: int
    collection_rate_pct: float
    fully_paid_students: int
    partially_paid_students: int
    unpaid_students: int
    today_collections_paisa: int
    pending_cheque_clearance_paisa: int
    unmatched_bank_lines: int


class PaymentMethodBreakdownOut(BaseModel):
    payment_method: str
    count: int
    amount_paisa: int


class MonthlyCollectionPointOut(BaseModel):
    period_key: str
    billed_paisa: int
    collected_paisa: int


class ClassCollectionRowOut(BaseModel):
    class_name: str
    billed_paisa: int
    collected_paisa: int
    outstanding_paisa: int


class FeeAgingBreakdownOut(BaseModel):
    current_paisa: int
    days_1_30_paisa: int
    days_31_60_paisa: int
    days_60_plus_paisa: int


class FinanceAnalyticsOut(BaseModel):
    summary: FinanceAnalyticsSummaryOut
    method_breakdown: list[PaymentMethodBreakdownOut]
    monthly_trend: list[MonthlyCollectionPointOut]
    class_collection: list[ClassCollectionRowOut]
    aging: FeeAgingBreakdownOut


class BankStatementCsvImportRequest(BaseModel):
    receiving_account_id: uuid.UUID | None = None
    csv_text: str = Field(min_length=5)
    date_col: str = Field(default="date", min_length=1, max_length=64)
    ref_col: str = Field(default="reference", min_length=1, max_length=64)
    amount_col: str = Field(default="amount", min_length=1, max_length=64)
    amount_in_rupees: bool = True
    dry_run: bool = False


class BankStatementRowPreviewOut(BaseModel):
    row_number: int
    settlement_date: date
    reference: str
    amount_paisa: int
    status: Literal["matched", "unmatched", "ambiguous", "duplicate"]
    matched_payment_id: uuid.UUID | None = None
    matched_receipt_number: str | None = None


class BankStatementImportResultOut(BaseModel):
    dry_run: bool
    total_rows: int
    imported_count: int
    matched_count: int
    unmatched_count: int
    duplicate_count: int
    rows: list[BankStatementRowPreviewOut]


class BankSettlementManualMatchRequest(BaseModel):
    payment_id: uuid.UUID
    exception_reason: str | None = Field(default=None, min_length=5, max_length=300)


class FinancialAccountCreate(BaseModel):
    account_type: Literal["cash", "bank", "easypaisa", "jazzcash", "other"]
    name: str = Field(min_length=2, max_length=120)
    campus_id: uuid.UUID | None = None
    receiving_account_id: uuid.UUID | None = None
    account_number: str | None = Field(default=None, max_length=64)
    bank_name: str | None = Field(default=None, max_length=120)
    is_default: bool = False
    is_active: bool = True


class FinancialAccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    campus_id: uuid.UUID | None = None
    receiving_account_id: uuid.UUID | None = None
    account_number: str | None = Field(default=None, max_length=64)
    bank_name: str | None = Field(default=None, max_length=120)
    is_default: bool | None = None
    is_active: bool | None = None


class FinancialAccountOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    account_type: str
    name: str
    receiving_account_id: uuid.UUID | None
    account_number: str | None
    bank_name: str | None
    is_default: bool
    is_active: bool
    available_balance_paisa: int
    created_at: datetime
    updated_at: datetime


class FinancialAccountsSummaryOut(BaseModel):
    total_available_paisa: int
    unassigned_cashbook_balance_paisa: int = 0
    accounts: list[FinancialAccountOut]


class FinancialContributionCreate(BaseModel):
    entry_type: Literal["opening_balance", "owner_contribution", "owner_loan", "other_income"]
    financial_account_id: uuid.UUID
    amount_paisa: int = Field(gt=0)
    entry_date: date
    reference: str | None = Field(default=None, max_length=64)
    description: str = Field(min_length=2, max_length=300)
    campus_id: uuid.UUID | None = None


class FinancialContributionOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    campus_id: uuid.UUID | None
    financial_account_id: uuid.UUID
    account_name: str
    entry_type: str
    amount_paisa: int
    entry_date: date
    reference: str
    description: str
    cashbook_entry_id: uuid.UUID | None
    created_at: datetime


class FinancialAccountTransferCreate(BaseModel):
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    amount_paisa: int = Field(gt=0)
    transfer_date: date
    reference: str | None = Field(default=None, max_length=64)
    description: str = Field(min_length=2, max_length=300)


class FinancialAccountTransferOut(BaseModel):
    id: uuid.UUID
    school_id: uuid.UUID
    from_account_id: uuid.UUID
    from_account_name: str
    to_account_id: uuid.UUID
    to_account_name: str
    amount_paisa: int
    transfer_date: date
    reference: str
    description: str
    created_at: datetime
