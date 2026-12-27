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
    String,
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
        UniqueConstraint("school_id", "id", name="uq_fee_payments_school_id_id"),
        UniqueConstraint("school_id", "receipt_number", name="uq_fee_payments_receipt"),
        CheckConstraint("amount_paisa > 0", name="ck_fee_payments_amount_pos"),
        CheckConstraint(
            "payment_method IN ('cash', 'bank_transfer', 'cheque', 'online')",
            name="ck_fee_payments_method",
        ),
        CheckConstraint("status IN ('confirmed', 'reversed')", name="ck_fee_payments_status"),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_fee_payments_student_school",
            ondelete="RESTRICT",
        ),
    )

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
        CheckConstraint("amount_paisa > 0", name="ck_cashbook_amount_pos"),
        CheckConstraint(
            "entry_type IN ('receipt', 'other_income', 'expense', 'refund')",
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
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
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
        CheckConstraint(
            "match_status IN ('matched', 'unmatched')",
            name="ck_bank_settlement_match_status",
        ),
    )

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
