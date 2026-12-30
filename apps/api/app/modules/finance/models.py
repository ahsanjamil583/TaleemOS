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
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class FeeRule(Base):
    """Effective-dated school fee schedule rule using integer paisa."""

    __tablename__ = "fee_rules"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fee_rules_school_id_id"),
        CheckConstraint("amount_paisa > 0", name="ck_fee_rules_amount_pos"),
        CheckConstraint("late_fee_paisa >= 0", name="ck_fee_rules_late_nonneg"),
        CheckConstraint(
            "billing_frequency IN ('monthly', 'quarterly', 'annual', 'one_off')",
            name="ck_fee_rules_freq",
        ),
        CheckConstraint(
            "category IN ('tuition', 'transport', 'computer', 'laboratory', 'examination', 'admission', 'other')",
            name="ck_fee_rules_category",
        ),
        ForeignKeyConstraint(
            ["school_id", "class_level_id"],
            ["class_levels.school_id", "class_levels.id"],
            name="fk_fee_rules_class_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_rules_student_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    billing_frequency: Mapped[str] = mapped_column(String(32), nullable=False, default="monthly")
    class_level_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    student_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    late_fee_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeeConcession(Base):
    """Approved or pending sibling discount, scholarship, or concession in integer paisa."""

    __tablename__ = "fee_concessions"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fee_concessions_school_id_id"),
        CheckConstraint("amount_paisa > 0", name="ck_fee_concessions_amount_pos"),
        CheckConstraint(
            "concession_type IN ('sibling', 'scholarship', 'concession')",
            name="ck_fee_concessions_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_fee_concessions_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_concessions_student_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    fee_rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    concession_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="approved")
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeeInvoice(Base):
    """Issued fee challan per enrolment and billing period (integer paisa)."""

    __tablename__ = "fee_invoices"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fee_invoices_school_id_id"),
        UniqueConstraint("school_id", "invoice_number", name="uq_fee_invoices_number"),
        UniqueConstraint(
            "school_id", "enrolment_id", "period_key", name="uq_fee_invoices_enr_period"
        ),
        CheckConstraint(
            "status IN ('issued', 'partial', 'paid', 'void')",
            name="ck_fee_invoices_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_invoices_student_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "enrolment_id"],
            ["enrolments.school_id", "enrolments.id"],
            name="fk_fee_invoices_enr_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    enrolment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    subtotal_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    prior_arrears_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    payment_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="issued")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeeInvoiceLine(Base):
    """Individual charge line; unique per (school_id, enrolment_id, fee_rule_id, period_key)."""

    __tablename__ = "fee_invoice_lines"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fee_invoice_lines_school_id_id"),
        UniqueConstraint(
            "school_id",
            "enrolment_id",
            "fee_rule_id",
            "period_key",
            name="uq_fee_invoice_lines_unique_charge",
        ),
        ForeignKeyConstraint(
            ["school_id", "invoice_id"],
            ["fee_invoices.school_id", "fee_invoices.id"],
            name="fk_fil_invoice_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "fee_rule_id"],
            ["fee_rules.school_id", "fee_rules.id"],
            name="fk_fil_rule_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    enrolment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    fee_rule_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(String(200), nullable=False)
    concession_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    gross_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    discount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    net_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)


class FeePayment(Base):
    """Verified manual payment with immutable receipt number (integer paisa)."""

    __tablename__ = "fee_payments"
    __table_args__ = (
        ForeignKeyConstraint(["school_id", "settlement_id"], ["bank_settlement_lines.school_id", "bank_settlement_lines.id"],
                             name="fk_fee_payments_settlement_id", ondelete="RESTRICT", use_alter=True),
        ForeignKeyConstraint(["school_id", "submission_id"], ["fee_payment_submissions.school_id", "fee_payment_submissions.id"],
                             name="fk_fee_payments_submission_id", ondelete="RESTRICT", use_alter=True),
        UniqueConstraint("school_id", "id", name="uq_fee_payments_school_id_id"),
        UniqueConstraint("school_id", "receipt_number", name="uq_fee_payments_receipt"),
        CheckConstraint("amount_paisa > 0", name="ck_fee_payments_amount_pos"),
        CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'cheque', 'online')",
            name="ck_fee_payments_method",
        ),
        CheckConstraint(
            "status IN ('pending_clearance', 'confirmed', 'reversed')",
            name="ck_fee_payments_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_payments_student_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "receiving_account_id"],
            ["school_payment_accounts.school_id", "school_payment_accounts.id"],
            name="fk_fp_receiving_account_school",
            ondelete="RESTRICT",
        ),
    )

    submission_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    settlement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    receipt_number: Mapped[str] = mapped_column(String(64), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    receiving_account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    cheque_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cheque_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="confirmed")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FeeAllocation(Base):
    """Deterministic allocation of a payment to an invoice line (integer paisa)."""

    __tablename__ = "fee_allocations"
    __table_args__ = (
        CheckConstraint("amount_paisa > 0", name="ck_fee_allocations_amount_pos"),
        ForeignKeyConstraint(
            ["school_id", "payment_id"],
            ["fee_payments.school_id", "fee_payments.id"],
            name="fk_fa_payment_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "invoice_line_id"],
            ["fee_invoice_lines.school_id", "fee_invoice_lines.id"],
            name="fk_fa_line_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    invoice_line_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reversed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CashbookEntry(Base):
    """Daily cashbook ledger for receipts, other income, expenses, and refunds."""

    __tablename__ = "cashbook_entries"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_cashbook_entries_school_id_id"),
        CheckConstraint("amount_paisa > 0", name="ck_cashbook_amount_pos"),
        CheckConstraint(
            "entry_type IN ('receipt', 'other_income', 'expense', 'refund', "
            "'opening_balance', 'owner_contribution', 'owner_loan', 'transfer_in', 'transfer_out', 'salary_reversal')",
            name="ck_cashbook_type",
        ),
        CheckConstraint(
            "status IN ('posted', 'pending_approval', 'rejected', 'reversed')",
            name="ck_cashbook_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_cashbook_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "financial_account_id"],
            ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_cashbook_financial_account_school",
            ondelete="RESTRICT",
            use_alter=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    financial_account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    # The fee payment this came from or, for a salaries expense, the payroll run.
    source_payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="posted")
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class BankSettlementLine(Base):
    """Bank or provider settlement line for matching against receipts."""

    __tablename__ = "bank_settlement_lines"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_settlement_school_id"),
        ForeignKeyConstraint(["school_id", "receiving_account_id"], ["school_payment_accounts.school_id", "school_payment_accounts.id"],
                             name="fk_bank_settlement_lines_receiving_account_id", ondelete="RESTRICT", use_alter=True),
        CheckConstraint(
            "match_status IN ('matched', 'unmatched')",
            name="ck_bank_settlement_match_status",
        ),
    )

    receiving_account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    settlement_date: Mapped[date] = mapped_column(Date, nullable=False)
    reference: Mapped[str] = mapped_column(String(120), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    matched_payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    match_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unmatched")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FinancePeriod(Base):
    """Monthly finance period with opening/closing balances and reopen governance."""

    __tablename__ = "finance_periods"
    __table_args__ = (
        UniqueConstraint("school_id", "period_key", name="uq_finance_periods_key"),
        CheckConstraint("status IN ('open', 'closed')", name="ck_finance_periods_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    opening_balance_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    closing_balance_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open")
    closed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopen_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class PaymentProviderBinding(Base):
    """School-approved sandbox/online payment provider binding (never stores prod secrets)."""

    __tablename__ = "payment_provider_bindings"
    __table_args__ = (
        UniqueConstraint("school_id", "provider_code", name="uq_ppb_school_provider"),
        UniqueConstraint("provider_code", "account_ref", name="uq_ppb_provider_account"),
        CheckConstraint(
            "provider_code IN ('jazzcash', 'easypaisa', 'bank_sandbox')",
            name="ck_ppb_provider",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    provider_code: Mapped[str] = mapped_column(String(32), nullable=False)
    account_ref: Mapped[str] = mapped_column(String(120), nullable=False)
    webhook_secret: Mapped[str] = mapped_column(String(128), nullable=False)
    sandbox_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PaymentIntent(Base):
    """Pending online payment intent; browser redirects never mark it succeeded."""

    __tablename__ = "payment_intents"
    __table_args__ = (
        UniqueConstraint("school_id", "intent_ref", name="uq_pi_intent_ref"),
        CheckConstraint("amount_paisa > 0", name="ck_pi_amount_pos"),
        CheckConstraint(
            "status IN ('pending', 'succeeded', 'failed', 'reversed', 'expired')",
            name="ck_pi_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    invoice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    provider_code: Mapped[str] = mapped_column(String(32), nullable=False)
    intent_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PaymentProviderEvent(Base):
    """Verified provider callback log with unique event idempotency."""

    __tablename__ = "payment_provider_events"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "provider_code", "provider_event_id", name="uq_ppe_unique_event"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    provider_code: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    intent_ref: Mapped[str] = mapped_column(String(80), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SchoolPaymentAccount(Base):
    """School-configured receiving account (Bank, JazzCash, Easypaisa, Raast)."""

    __tablename__ = "school_payment_accounts"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_school_payment_accounts_school_id_id"),
        CheckConstraint(
            "method_type IN ('bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'other')",
            name="ck_spa_method_type",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_spa_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "qr_file_id"],
            ["stored_files.school_id", "stored_files.id"],
            name="fk_spa_qr_file_school",
            ondelete="SET NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    method_type: Mapped[str] = mapped_column(String(32), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    account_title: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    account_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    iban: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mobile_number: Mapped[str | None] = mapped_column(String(32), nullable=True)
    instructions_en: Mapped[str | None] = mapped_column(Text, nullable=True)
    instructions_ur: Mapped[str | None] = mapped_column(Text, nullable=True)
    qr_file_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FinancialNumberSequence(Base):
    """Row-locked per-school sequence for automatic receipt, challan, and payment references."""

    __tablename__ = "financial_number_sequences"
    __table_args__ = (
        UniqueConstraint(
            "school_id", "seq_type", "period_year", name="uq_fin_seq_school_type_year"
        ),
        CheckConstraint(
            "seq_type IN ('receipt', 'challan', 'payment_ref', 'funding_ref', 'transfer_ref', 'salary_ref')",
            name="ck_fin_seq_type",
        ),
        CheckConstraint("last_value >= 0", name="ck_fin_seq_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    seq_type: Mapped[str] = mapped_column(String(32), nullable=False)
    period_year: Mapped[int] = mapped_column(Integer, nullable=False)
    prefix: Mapped[str] = mapped_column(String(24), nullable=False)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class FeePaymentSubmission(Base):
    """Guardian-submitted payment proof awaiting accountant verification."""

    __tablename__ = "fee_payment_submissions"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fps_school_id_id"),
        CheckConstraint("amount_paisa > 0", name="ck_fps_amount_pos"),
        CheckConstraint(
            "payment_method IN ('bank_transfer', 'bank_deposit', 'jazzcash', 'easypaisa', 'raast', 'other')",
            name="ck_fps_method",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'withdrawn', 'superseded')",
            name="ck_fps_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "guardian_id"],
            ["guardians.school_id", "guardians.id"],
            name="fk_fps_guardian_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "receiving_account_id"],
            ["school_payment_accounts.school_id", "school_payment_accounts.id"],
            name="fk_fps_account_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "proof_file_id"],
            ["stored_files.school_id", "stored_files.id"],
            name="fk_fps_proof_file_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "approved_payment_id"],
            ["fee_payments.school_id", "fee_payments.id"],
            name="fk_fps_payment_school",
            ondelete="SET NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    guardian_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    submitted_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False)
    receiving_account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    payment_date: Mapped[date] = mapped_column(Date, nullable=False)
    transaction_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    proof_file_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    rejection_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_payment_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FeePaymentSubmissionAllocation(Base):
    """Proposed invoice allocation for a guardian payment submission."""

    __tablename__ = "fee_payment_submission_allocations"
    __table_args__ = (
        CheckConstraint("amount_paisa > 0", name="ck_fpsa_amount_pos"),
        ForeignKeyConstraint(
            ["school_id", "submission_id"],
            ["fee_payment_submissions.school_id", "fee_payment_submissions.id"],
            name="fk_fpsa_submission_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fpsa_student_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "invoice_id"],
            ["fee_invoices.school_id", "fee_invoices.id"],
            name="fk_fpsa_invoice_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    invoice_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)


class FeePaymentReviewHistory(Base):
    """Append-only lifecycle history for a guardian payment submission."""

    __tablename__ = "fee_payment_review_history"
    __table_args__ = (
        CheckConstraint(
            "action IN ('submitted', 'resubmitted', 'withdrawn', 'approved', 'rejected')",
            name="ck_fprh_action",
        ),
        ForeignKeyConstraint(
            ["school_id", "submission_id"],
            ["fee_payment_submissions.school_id", "fee_payment_submissions.id"],
            name="fk_fprh_submission_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    submission_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FinancialAccount(Base):
    """School funding account (Cash in Hand, Bank, Easypaisa, JazzCash, Other) for balance tracking."""

    __tablename__ = "financial_accounts"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_financial_accounts_school_id_id"),
        UniqueConstraint("school_id", "name", name="uq_financial_accounts_school_name"),
        CheckConstraint(
            "account_type IN ('cash', 'bank', 'easypaisa', 'jazzcash', 'other')",
            name="ck_fa_account_type",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_fa_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "receiving_account_id"],
            ["school_payment_accounts.school_id", "school_payment_accounts.id"],
            name="fk_fa_receiving_account_school",
            ondelete="SET NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    account_type: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    receiving_account_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    account_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class FinancialContribution(Base):
    """Opening balance, owner contribution, owner loan, or other income recorded into a funding account."""

    __tablename__ = "financial_contributions"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_financial_contributions_school_id_id"),
        UniqueConstraint("school_id", "reference", name="uq_financial_contributions_school_ref"),
        CheckConstraint("amount_paisa > 0", name="ck_fc_amount_pos"),
        CheckConstraint(
            "entry_type IN ('opening_balance', 'owner_contribution', 'owner_loan', 'other_income')",
            name="ck_fc_entry_type",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_fc_campus_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "financial_account_id"],
            ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fc_account_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "cashbook_entry_id"],
            ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fc_cashbook_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    financial_account_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, index=True
    )
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    entry_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    cashbook_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class FinancialAccountTransfer(Base):
    """Transfer between two school funding accounts preserving total school balance."""

    __tablename__ = "financial_account_transfers"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_fat_school_id_id"),
        UniqueConstraint("school_id", "reference", name="uq_fat_school_ref"),
        CheckConstraint("amount_paisa > 0", name="ck_fat_amount_pos"),
        CheckConstraint("from_account_id <> to_account_id", name="ck_fat_distinct_accounts"),
        ForeignKeyConstraint(
            ["school_id", "from_account_id"],
            ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fat_from_account_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "to_account_id"],
            ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fat_to_account_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    from_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    to_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    transfer_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reference: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )



class FinancialReversal(Base):
    """Authorized compensating reversal linked to an immutable original salary payment."""

    __tablename__ = "financial_reversals"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_financial_reversals_school_id_id"),
        UniqueConstraint("school_id", "salary_payment_id", name="uq_fin_rev_school_sp"),
        CheckConstraint("amount_paisa > 0", name="ck_fr_amount_pos"),
        ForeignKeyConstraint(
            ["school_id", "salary_payment_id"],
            ["salary_payments.school_id", "salary_payments.id"],
            name="fk_fr_sp_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "original_cashbook_entry_id"],
            ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fr_orig_cb_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "compensating_cashbook_entry_id"],
            ["cashbook_entries.school_id", "cashbook_entries.id"],
            name="fk_fr_comp_cb_school",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["school_id", "financial_account_id"],
            ["financial_accounts.school_id", "financial_accounts.id"],
            name="fk_fr_account_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    salary_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    original_cashbook_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    compensating_cashbook_entry_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    financial_account_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reversal_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
