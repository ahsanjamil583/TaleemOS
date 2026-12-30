import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class LibraryTitle(Base):
    """Library book title."""

    __tablename__ = "library_titles"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_library_titles_school_id_id"),
        CheckConstraint("status IN ('active', 'archived')", name="ck_lib_title_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    author: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    publisher: Mapped[str | None] = mapped_column(String(160), nullable=True)
    edition: Mapped[str | None] = mapped_column(String(64), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    shelf_location: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class LibraryCopy(Base):
    """Physical copy of a library title with availability status."""

    __tablename__ = "library_copies"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_library_copies_school_id_id"),
        UniqueConstraint("school_id", "barcode", name="uq_library_copies_barcode"),
        CheckConstraint(
            "status IN ('available', 'on_loan', 'damaged', 'lost', 'retired')",
            name="ck_lib_copy_status",
        ),
        CheckConstraint(
            "condition IN ('good', 'fair', 'damaged')",
            name="ck_lib_copy_condition",
        ),
        ForeignKeyConstraint(
            ["school_id", "title_id"],
            ["library_titles.school_id", "library_titles.id"],
            name="fk_lc_title_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    barcode: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="available")
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    shelf_location: Mapped[str | None] = mapped_column(String(80), nullable=True)
    condition: Mapped[str] = mapped_column(String(24), nullable=False, default="good")
    condition_notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LibraryLoan(Base):
    """Loan/return record for a single physical library copy."""

    __tablename__ = "library_loans"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_library_loans_school_id_id"),
        CheckConstraint("borrower_type IN ('student', 'staff')", name="ck_lib_loan_borrower"),
        CheckConstraint("status IN ('active', 'returned', 'lost')", name="ck_lib_loan_status"),
        Index(
            "uq_lib_loan_active_copy",
            "school_id",
            "copy_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        ForeignKeyConstraint(
            ["school_id", "copy_id"],
            ["library_copies.school_id", "library_copies.id"],
            name="fk_ll_copy_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    copy_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    borrower_type: Mapped[str] = mapped_column(String(16), nullable=False)
    borrower_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    issued_on: Mapped[date] = mapped_column(Date, nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    returned_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    return_condition: Mapped[str | None] = mapped_column(String(24), nullable=True)
    return_remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    renewal_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    last_reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LibraryLoanRenewal(Base):
    """Audit trail of library loan due-date renewals."""

    __tablename__ = "library_loan_renewals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "loan_id"],
            ["library_loans.school_id", "library_loans.id"],
            name="fk_llr_loan_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    loan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    previous_due_on: Mapped[date] = mapped_column(Date, nullable=False)
    new_due_on: Mapped[date] = mapped_column(Date, nullable=False)
    renewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    renewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class LibraryReminder(Base):
    """Overdue library reminder dispatch log."""

    __tablename__ = "library_reminders"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "loan_id"],
            ["library_loans.school_id", "library_loans.id"],
            name="fk_lrem_loan_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    loan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    recipient_type: Mapped[str] = mapped_column(String(32), nullable=False)
    recipient_label: Mapped[str] = mapped_column(String(160), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), nullable=False, default="in_app")
    sent_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    message_preview: Mapped[str] = mapped_column(String(300), nullable=False)


class StockItem(Base):
    """School inventory item with exact decimal total quantity."""

    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_stock_items_school_id_id"),
        CheckConstraint("total_quantity >= 0", name="ck_stock_total_nonneg"),
        CheckConstraint("min_stock_level >= 0", name="ck_stock_min_nonneg"),
        CheckConstraint("status IN ('active', 'archived')", name="ck_stock_item_status"),
        Index(
            "uq_stock_items_code",
            "school_id",
            "item_code",
            unique=True,
            postgresql_where=text("item_code IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False, default="pieces")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    total_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))
    min_stock_level: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))
    unit_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class StockRoomAllocation(Base):
    """Per-room stock quantity; movements between rooms preserve school-wide total."""

    __tablename__ = "stock_room_allocations"
    __table_args__ = (
        UniqueConstraint("school_id", "item_id", "room_id", name="uq_stock_item_room"),
        CheckConstraint("quantity >= 0", name="ck_stock_room_nonneg"),
        ForeignKeyConstraint(
            ["school_id", "item_id"],
            ["stock_items.school_id", "stock_items.id"],
            name="fk_sra_item_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "room_id"],
            ["school_rooms.school_id", "school_rooms.id"],
            name="fk_sra_room_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))
    min_stock_level: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)


class StockMovement(Base):
    """Immutable audit trail for all inventory-changing transactions."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_stock_movements_school_id_id"),
        CheckConstraint(
            "movement_type IN ('opening_balance', 'stock_in', 'stock_out', 'transfer', "
            "'consumption', 'damage', 'loss', 'adjustment', 'reversal')",
            name="ck_stock_mov_type",
        ),
        CheckConstraint(
            "payment_status IN ('not_required', 'pending', 'paid', 'linked', 'pending_approval', 'rejected', 'reversed')",
            name="ck_stock_mov_payment_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "item_id"],
            ["stock_items.school_id", "stock_items.id"],
            name="fk_sm_item_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reference_no: Mapped[str | None] = mapped_column(String(64), nullable=True)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    from_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    to_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    previous_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    new_balance: Mapped[Decimal | None] = mapped_column(Numeric(12, 3), nullable=True)
    transaction_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    supplier: Mapped[str | None] = mapped_column(String(160), nullable=True)
    unit_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    recipient_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    department_or_class: Mapped[str | None] = mapped_column(String(120), nullable=True)
    performed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cashbook_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    payment_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required", server_default="not_required"
    )
    reversed_movement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class StockAdjustment(Base):
    """Physical inventory reconciliation request and decision."""

    __tablename__ = "stock_adjustments"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_stock_adj_status"),
        ForeignKeyConstraint(
            ["school_id", "item_id"],
            ["stock_items.school_id", "stock_items.id"],
            name="fk_sa_item_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "room_id"],
            ["school_rooms.school_id", "school_rooms.id"],
            name="fk_sa_room_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    recorded_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    counted_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    difference_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    applied_movement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SupplyRequest(Base):
    """Classroom or department supply request from staff."""

    __tablename__ = "supply_requests"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_supply_requests_school_id_id"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'approved', 'partially_issued', 'issued', 'rejected', 'cancelled')",
            name="ck_supply_req_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    requester_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    requester_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    department_or_class: Mapped[str] = mapped_column(String(120), nullable=False)
    required_date: Mapped[date] = mapped_column(Date, nullable=False)
    purpose: Mapped[str] = mapped_column(String(300), nullable=False)
    remarks: Mapped[str | None] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="submitted")
    reviewed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SupplyRequestItem(Base):
    """Line item inside a supply request."""

    __tablename__ = "supply_request_items"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_supply_req_items_school_id_id"),
        CheckConstraint("requested_qty > 0", name="ck_sri_req_pos"),
        CheckConstraint("issued_qty >= 0 AND issued_qty <= requested_qty", name="ck_sri_issued_bounds"),
        ForeignKeyConstraint(
            ["school_id", "request_id"],
            ["supply_requests.school_id", "supply_requests.id"],
            name="fk_sri_req_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "item_id"],
            ["stock_items.school_id", "stock_items.id"],
            name="fk_sri_item_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    requested_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    issued_qty: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False, default=Decimal("0"))


class SupplyFulfilment(Base):
    """Physical stock issuance against an approved supply request item."""

    __tablename__ = "supply_fulfilments"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_sf_qty_pos"),
        ForeignKeyConstraint(
            ["school_id", "request_id"],
            ["supply_requests.school_id", "supply_requests.id"],
            name="fk_sf_req_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "request_item_id"],
            ["supply_request_items.school_id", "supply_request_items.id"],
            name="fk_sf_item_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    request_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    request_item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    room_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    issued_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    movement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SchoolAsset(Base):
    """Tracked school asset with room location and responsible staff member."""

    __tablename__ = "school_assets"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_school_assets_school_id_id"),
        UniqueConstraint("school_id", "asset_tag", name="uq_school_assets_tag"),
        CheckConstraint(
            "status IN ('active', 'in_repair', 'damaged', 'lost', 'retired', 'disposed')",
            name="ck_asset_status",
        ),
        CheckConstraint("condition IN ('good', 'fair', 'damaged')", name="ck_asset_condition"),
        CheckConstraint(
            "payment_status IN ('not_required', 'pending', 'paid', 'linked', 'pending_approval', 'rejected', 'reversed')",
            name="ck_asset_payment_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    asset_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="equipment")
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    brand: Mapped[str | None] = mapped_column(String(80), nullable=True)
    model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    purchase_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    purchase_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    supplier: Mapped[str | None] = mapped_column(String(160), nullable=True)
    warranty_expiry: Mapped[date | None] = mapped_column(Date, nullable=True)
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    assigned_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    condition: Mapped[str] = mapped_column(String(24), nullable=False, default="good")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cashbook_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    payment_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required", server_default="not_required"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AssetMaintenanceLog(Base):
    """Immutable repair/maintenance history preserved across asset reassignments."""

    __tablename__ = "asset_maintenance_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('reported', 'under_repair', 'completed', 'cancelled')",
            name="ck_aml_status",
        ),
        CheckConstraint(
            "payment_status IN ('not_required', 'pending', 'paid', 'linked', 'pending_approval', 'rejected', 'reversed')",
            name="ck_aml_payment_status",
        ),
        ForeignKeyConstraint(
            ["school_id", "asset_id"],
            ["school_assets.school_id", "school_assets.id"],
            name="fk_aml_asset_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    issue: Mapped[str] = mapped_column(String(300), nullable=False)
    resolution: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cost_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    actual_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    estimated_cost_paisa: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    repair_provider: Mapped[str | None] = mapped_column(String(160), nullable=True)
    expected_completion_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reported_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="reported")
    cashbook_entry_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    payment_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="not_required", server_default="not_required"
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    repaired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AssetHistoryLog(Base):
    """Complete timeline of asset registration, assignment, maintenance, loss, and retirement."""

    __tablename__ = "asset_history_logs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "asset_id"],
            ["school_assets.school_id", "school_assets.id"],
            name="fk_ahl_asset_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    from_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    to_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    from_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    to_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    department: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TransportRoute(Base):
    """School transport route with vehicle, driver, optional capacity, campus, and linked fee rule."""

    __tablename__ = "transport_routes"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_transport_routes_school_id_id"),
        CheckConstraint("status IN ('active', 'inactive')", name="ck_transport_route_status"),
        CheckConstraint(
            "seating_capacity IS NULL OR seating_capacity > 0",
            name="ck_transport_route_capacity_pos",
        ),
        ForeignKeyConstraint(
            ["school_id", "campus_id"],
            ["campuses.school_id", "campuses.id"],
            name="fk_transport_route_campus",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    campus_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    route_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_no: Mapped[str] = mapped_column(String(48), nullable=False)
    driver_name: Mapped[str] = mapped_column(String(120), nullable=False)
    seating_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="active", server_default="active"
    )
    fee_rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class TransportRider(Base):
    """Dated student assignment to a transport route and stop."""

    __tablename__ = "transport_riders"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'ended')", name="ck_transport_rider_status"),
        ForeignKeyConstraint(
            ["school_id", "route_id"],
            ["transport_routes.school_id", "transport_routes.id"],
            name="fk_tr_route_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_tr_student_school",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["school_id", "transferred_to_route_id"],
            ["transport_routes.school_id", "transport_routes.id"],
            name="fk_tr_transfer_route_school",
            ondelete="SET NULL",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    route_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    stop_name: Mapped[str] = mapped_column(String(120), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    end_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    transferred_to_route_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TransportDelayAlert(Base):
    """Persisted transport delay notification history with idempotency protection."""

    __tablename__ = "transport_delay_alerts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "route_id"],
            ["transport_routes.school_id", "transport_routes.id"],
            name="fk_tda_route_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    route_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    delay_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    recipient_student_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recipient_guardian_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="queued")
    sent_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class PickupGrant(Base):
    """Authorised or temporary adult pickup permission with expiry and revocation."""

    __tablename__ = "pickup_grants"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_pickup_grants_school_id_id"),
        CheckConstraint("status IN ('active', 'revoked', 'expired')", name="ck_pickup_grant_status"),
        ForeignKeyConstraint(
            ["school_id", "student_id"],
            ["students.school_id", "students.id"],
            name="fk_pg_student_school",
            ondelete="CASCADE",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    authorized_person_name: Mapped[str] = mapped_column(String(160), nullable=False)
    relationship: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class PickupHandover(Base):
    """Physical handover verification log requiring active grant and ID check."""

    __tablename__ = "pickup_handovers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "grant_id"],
            ["pickup_grants.school_id", "pickup_grants.id"],
            name="fk_ph_grant_school",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    grant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    physical_id_checked: Mapped[bool] = mapped_column(Boolean, nullable=False)
    handed_over_by_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    handed_over_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class VisitorLog(Base):
    """Daily school visitor arrival and single-departure register."""

    __tablename__ = "visitor_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    visitor_name: Mapped[str] = mapped_column(String(160), nullable=False)
    purpose: Mapped[str] = mapped_column(String(200), nullable=False)
    host_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    checked_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    checked_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
