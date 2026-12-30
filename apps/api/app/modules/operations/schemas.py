import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


# --- Shared Lookups & Finance Linking ---


class OperationRoomOut(BaseModel):
    id: uuid.UUID
    name: str
    campus_id: uuid.UUID | None = None
    campus_name: str = ""


class OperationStudentOptionOut(BaseModel):
    id: uuid.UUID
    full_name: str
    admission_no: str
    class_name: str = ""
    section_id: uuid.UUID | None = None
    section_name: str = ""
    campus_id: uuid.UUID | None = None


class OperationStaffOptionOut(BaseModel):
    id: uuid.UUID
    full_name: str
    employee_code: str | None = None
    designation: str = ""
    campus_id: uuid.UUID | None = None


class OperationFinancialAccountOut(BaseModel):
    id: uuid.UUID
    name: str
    account_type: str
    available_balance_paisa: int = 0


class OperationCashbookExpenseOut(BaseModel):
    id: uuid.UUID
    entry_date: date
    category: str
    amount_paisa: int
    description: str
    financial_account_id: uuid.UUID | None = None
    financial_account_name: str = ""


class FinanceLinkInput(BaseModel):
    mode: Literal["none", "pending", "new_payment", "existing_entry"] = "none"
    financial_account_id: uuid.UUID | None = None
    amount_paisa: int | None = Field(default=None, gt=0)
    payment_date: date | None = None
    description: str | None = Field(default=None, max_length=300)
    reference: str | None = Field(default=None, max_length=64)
    existing_cashbook_entry_id: uuid.UUID | None = None


# --- Library ---


class LibraryDashboardOut(BaseModel):
    total_titles: int
    total_copies: int
    available_copies: int
    issued_copies: int
    overdue_loans: int
    lost_copies: int
    damaged_copies: int


class LibraryTitleCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    author: str = Field(min_length=2, max_length=160)
    isbn: str | None = Field(default=None, max_length=32)
    category: str = Field(default="general", min_length=2, max_length=64)
    publisher: str | None = Field(default=None, max_length=160)
    edition: str | None = Field(default=None, max_length=64)
    publication_year: int | None = Field(default=None, ge=1400, le=2100)
    shelf_location: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    confirm_duplicate: bool = False


class LibraryTitleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    author: str | None = Field(default=None, min_length=2, max_length=160)
    isbn: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, min_length=2, max_length=64)
    publisher: str | None = Field(default=None, max_length=160)
    edition: str | None = Field(default=None, max_length=64)
    publication_year: int | None = Field(default=None, ge=1400, le=2100)
    shelf_location: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "archived"] | None = None


class LibraryTitleOut(BaseModel):
    id: uuid.UUID
    title: str
    author: str
    isbn: str | None
    category: str = "general"
    publisher: str | None = None
    edition: str | None = None
    publication_year: int | None = None
    shelf_location: str | None = None
    description: str | None = None
    status: str = "active"
    total_copies: int = 0
    available_copies: int = 0
    issued_copies: int = 0


class LibraryCopyCreate(BaseModel):
    title_id: uuid.UUID
    barcode: str | None = Field(default=None, max_length=64)
    quantity: int = Field(default=1, ge=1, le=50)
    purchase_date: date | None = None
    purchase_cost_paisa: int | None = Field(default=None, ge=0)
    room_id: uuid.UUID | None = None
    shelf_location: str | None = Field(default=None, max_length=80)
    condition: Literal["good", "fair", "damaged"] = "good"
    condition_notes: str | None = Field(default=None, max_length=300)


class LibraryCopyRecoverRequest(BaseModel):
    action: Literal["restore_available", "retire"]
    condition: Literal["good", "fair", "damaged"] = "good"
    notes: str = Field(min_length=3, max_length=300)


class LibraryCopyOut(BaseModel):
    id: uuid.UUID
    title_id: uuid.UUID
    title: str = ""
    author: str = ""
    isbn: str | None = None
    barcode: str
    status: str
    purchase_date: date | None = None
    purchase_cost_paisa: int | None = None
    room_id: uuid.UUID | None = None
    room_name: str = ""
    shelf_location: str | None = None
    condition: str = "good"
    condition_notes: str | None = None


class LibraryLoanIssueRequest(BaseModel):
    copy_id: uuid.UUID
    borrower_type: Literal["student", "staff"]
    borrower_id: uuid.UUID
    issued_on: date | None = None
    due_on: date | None = None

    @model_validator(mode="after")
    def _validate_dates(self) -> "LibraryLoanIssueRequest":
        if self.issued_on and self.due_on and self.due_on < self.issued_on:
            raise ValueError("Due date cannot precede issue date")
        return self


class LibraryLoanReturnRequest(BaseModel):
    return_condition: Literal["good", "damaged"] = "good"
    remarks: str | None = Field(default=None, max_length=300)


class LibraryLoanLostRequest(BaseModel):
    remarks: str = Field(min_length=3, max_length=300)
    fine_amount_paisa: int | None = Field(default=None, gt=0)
    financial_account_id: uuid.UUID | None = None


class LibraryLoanRenewRequest(BaseModel):
    new_due_on: date | None = None
    reason: str = Field(min_length=3, max_length=300)


class LibraryRenewalHistoryOut(BaseModel):
    id: uuid.UUID
    previous_due_on: date
    new_due_on: date
    renewed_by_name: str = "Staff"
    reason: str
    renewed_at: datetime


class LibraryReminderOut(BaseModel):
    id: uuid.UUID
    loan_id: uuid.UUID
    recipient_type: str
    recipient_label: str
    channel: str
    sent_by_name: str = "Staff"
    sent_at: datetime
    message_preview: str


class LibraryLoanOut(BaseModel):
    id: uuid.UUID
    copy_id: uuid.UUID
    title_id: uuid.UUID | None = None
    book_title: str = ""
    barcode: str = ""
    borrower_type: str
    borrower_id: uuid.UUID
    borrower_name: str = ""
    borrower_identifier: str = ""
    class_name: str = ""
    section_name: str = ""
    issued_on: date
    due_on: date
    returned_at: datetime | None = None
    status: str = "active"
    days_overdue: int = 0
    issued_by_name: str = ""
    returned_by_name: str | None = None
    return_condition: str | None = None
    return_remarks: str | None = None
    renewal_count: int = 0
    last_reminder_sent_at: datetime | None = None
    renewals: list[LibraryRenewalHistoryOut] = Field(default_factory=list)


class LibrarySettingsOut(BaseModel):
    default_loan_days: int = 7
    max_active_student_loans: int = 3
    max_active_staff_loans: int = 5
    max_renewals: int = 2
    overdue_reminders_enabled: bool = True
    overdue_fines_enabled: bool = False
    version: int = 0


class LibrarySettingsUpdate(BaseModel):
    default_loan_days: int = Field(ge=1, le=90)
    max_active_student_loans: int = Field(ge=1, le=20)
    max_active_staff_loans: int = Field(ge=1, le=30)
    max_renewals: int = Field(ge=0, le=10)
    overdue_reminders_enabled: bool = True
    overdue_fines_enabled: bool = False


# --- Stock & Inventory ---


class StockDashboardOut(BaseModel):
    total_items: int
    low_stock_items: int
    out_of_stock_items: int
    recent_receipts_count: int
    recent_consumption_count: int
    recent_transfers_count: int
    pending_adjustments_count: int
    pending_supply_requests_count: int


class StockRoomBalanceOut(BaseModel):
    room_id: uuid.UUID
    room_name: str
    campus_id: uuid.UUID | None = None
    campus_name: str = ""
    quantity: Decimal
    min_stock_level: Decimal | None = None
    is_low_stock: bool = False


class StockItemCreate(BaseModel):
    item_code: str | None = Field(default=None, max_length=64)
    category: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=160)
    unit: Literal["pieces", "boxes", "packets", "reams", "kilograms", "litres"] = "pieces"
    description: str | None = Field(default=None, max_length=1000)
    min_stock_level: Decimal = Field(default=Decimal("0"), ge=0)
    room_id: uuid.UUID
    initial_quantity: Decimal = Field(ge=0)
    unit_cost_paisa: int | None = Field(default=None, ge=0)
    campus_id: uuid.UUID | None = None


class StockItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=48)
    unit: Literal["pieces", "boxes", "packets", "reams", "kilograms", "litres"] | None = None
    description: str | None = Field(default=None, max_length=1000)
    min_stock_level: Decimal | None = Field(default=None, ge=0)
    unit_cost_paisa: int | None = Field(default=None, ge=0)
    status: Literal["active", "archived"] | None = None


class StockItemOut(BaseModel):
    id: uuid.UUID
    item_code: str | None = None
    category: str
    name: str
    unit: str = "pieces"
    description: str | None = None
    total_quantity: Decimal
    min_stock_level: Decimal = Decimal("0")
    unit_cost_paisa: int | None = None
    campus_id: uuid.UUID | None = None
    status: str = "active"
    stock_status: str = "normal"
    room_balances: list[StockRoomBalanceOut] = Field(default_factory=list)


class StockInRequest(BaseModel):
    item_id: uuid.UUID
    room_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    transaction_date: date | None = None
    source_type: Literal["purchase", "donation", "opening_balance", "returned_unused", "approved_correction"]
    supplier: str | None = Field(default=None, max_length=160)
    unit_cost_paisa: int | None = Field(default=None, ge=0)
    reference_no: str | None = Field(default=None, max_length=64)
    notes: str = Field(default="Stock received", min_length=2, max_length=300)
    finance: FinanceLinkInput = Field(default_factory=FinanceLinkInput)


class StockOutRequest(BaseModel):
    item_id: uuid.UUID
    room_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    transaction_date: date | None = None
    reason_type: Literal["consumption", "issued_classroom", "issued_staff", "damage", "loss", "disposal"]
    recipient_staff_id: uuid.UUID | None = None
    department_or_class: str | None = Field(default=None, max_length=120)
    notes: str = Field(min_length=2, max_length=300)


class StockTransferRequest(BaseModel):
    item_id: uuid.UUID
    from_room_id: uuid.UUID
    to_room_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    transaction_date: date | None = None
    reason: str = Field(min_length=2, max_length=300)


class SupplyCatalogueItemOut(BaseModel):
    id: uuid.UUID
    item_code: str | None = None
    name: str
    category: str = "consumable"
    unit: str = "pieces"


class StockMovementOut(BaseModel):
    id: uuid.UUID
    reference_no: str | None = None
    item_id: uuid.UUID
    item_name: str = ""
    unit: str = "pieces"
    movement_type: str
    from_room_id: uuid.UUID | None = None
    from_room_name: str = ""
    to_room_id: uuid.UUID | None = None
    to_room_name: str = ""
    quantity: Decimal
    previous_balance: Decimal | None = None
    new_balance: Decimal | None = None
    transaction_date: date | None = None
    source_type: str | None = None
    supplier: str | None = None
    unit_cost_paisa: int | None = None
    performed_by_name: str = ""
    approved_by_name: str | None = None
    cashbook_entry_id: uuid.UUID | None = None
    payment_status: str = "not_required"
    reversed_movement_id: uuid.UUID | None = None
    reason: str
    created_at: datetime


class StockAdjustmentCreate(BaseModel):
    item_id: uuid.UUID
    room_id: uuid.UUID
    counted_qty: Decimal = Field(ge=0)
    reason: str = Field(min_length=3, max_length=300)
    remarks: str | None = Field(default=None, max_length=300)


class StockAdjustmentDecide(BaseModel):
    decision: Literal["approved", "rejected"]
    decision_note: str = Field(min_length=3, max_length=300)


class StockAdjustmentOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_name: str = ""
    unit: str = "pieces"
    room_id: uuid.UUID
    room_name: str = ""
    recorded_qty: Decimal
    counted_qty: Decimal
    difference_qty: Decimal
    reason: str
    remarks: str | None = None
    status: str
    requested_by_name: str = ""
    decided_by_name: str | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None
    created_at: datetime


# --- Supply Requests ---


class SupplyRequestItemIn(BaseModel):
    item_id: uuid.UUID
    requested_qty: Decimal = Field(gt=0)


class SupplyRequestCreate(BaseModel):
    department_or_class: str = Field(min_length=2, max_length=120)
    required_date: date
    purpose: str = Field(min_length=3, max_length=300)
    remarks: str | None = Field(default=None, max_length=300)
    campus_id: uuid.UUID | None = None
    submit: bool = True
    items: list[SupplyRequestItemIn] = Field(min_length=1, max_length=30)


class SupplyRequestReviewIn(BaseModel):
    decision: Literal["approved", "rejected"]
    review_note: str = Field(min_length=3, max_length=300)


class SupplyFulfilItemIn(BaseModel):
    request_item_id: uuid.UUID
    room_id: uuid.UUID
    quantity: Decimal = Field(gt=0)


class SupplyRequestFulfilIn(BaseModel):
    items: list[SupplyFulfilItemIn] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=300)


class SupplyRequestItemOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_name: str = ""
    unit: str = "pieces"
    requested_qty: Decimal
    issued_qty: Decimal
    remaining_qty: Decimal


class SupplyFulfilmentOut(BaseModel):
    id: uuid.UUID
    request_item_id: uuid.UUID
    item_name: str = ""
    room_id: uuid.UUID
    room_name: str = ""
    quantity: Decimal
    issued_by_name: str = ""
    notes: str | None = None
    issued_at: datetime


class SupplyRequestOut(BaseModel):
    id: uuid.UUID
    requester_user_id: uuid.UUID
    requester_name: str = ""
    department_or_class: str
    required_date: date
    purpose: str
    remarks: str | None = None
    status: str
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    created_at: datetime
    items: list[SupplyRequestItemOut] = Field(default_factory=list)
    fulfilments: list[SupplyFulfilmentOut] = Field(default_factory=list)


# --- Assets ---


class AssetDashboardOut(BaseModel):
    total_assets: int
    active_assets: int
    assigned_assets: int
    unassigned_assets: int
    in_repair_assets: int
    retired_assets: int
    lost_assets: int
    upcoming_warranty_expiries: int


class SchoolAssetCreate(BaseModel):
    asset_tag: str | None = Field(default=None, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(default="equipment", min_length=2, max_length=64)
    serial_number: str | None = Field(default=None, max_length=120)
    brand: str | None = Field(default=None, max_length=80)
    model: str | None = Field(default=None, max_length=80)
    purchase_date: date | None = None
    purchase_cost_paisa: int | None = Field(default=None, ge=0)
    supplier: str | None = Field(default=None, max_length=160)
    warranty_expiry: date | None = None
    campus_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    assigned_staff_id: uuid.UUID | None = None
    department: str | None = Field(default=None, max_length=120)
    condition: Literal["good", "fair", "damaged"] = "good"
    notes: str | None = Field(default=None, max_length=1000)
    finance: FinanceLinkInput = Field(default_factory=FinanceLinkInput)


class SchoolAssetReassignRequest(BaseModel):
    room_id: uuid.UUID | None = None
    assigned_staff_id: uuid.UUID | None = None
    department: str | None = Field(default=None, max_length=120)
    reason: str = Field(default="Assigned", min_length=2, max_length=300)
    return_to_store: bool = False
    status: Literal["active", "in_repair", "damaged", "lost", "retired", "disposed"] | None = None


class AssetLifecycleRequest(BaseModel):
    action: Literal["mark_damaged", "mark_lost", "retire", "dispose", "recover"]
    reason: str = Field(min_length=3, max_length=300)
    room_id: uuid.UUID | None = None


class AssetMaintenanceCreate(BaseModel):
    issue: str = Field(min_length=3, max_length=300)
    report_date: date | None = None
    estimated_cost_paisa: int | None = Field(default=None, ge=0)
    repair_provider: str | None = Field(default=None, max_length=160)
    expected_completion_date: date | None = None
    start_repair_now: bool = False
    resolution: str | None = Field(default=None, max_length=300)
    cost_paisa: int | None = Field(default=None, ge=0)


class AssetMaintenanceUpdate(BaseModel):
    status: Literal["under_repair", "completed", "cancelled"]
    resolution: str | None = Field(default=None, max_length=300)
    actual_cost_paisa: int | None = Field(default=None, ge=0)
    repair_provider: str | None = Field(default=None, max_length=160)
    finance: FinanceLinkInput = Field(default_factory=FinanceLinkInput)


class AssetMaintenanceOut(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    issue: str
    resolution: str | None = None
    cost_paisa: int = 0
    actual_cost_paisa: int | None = None
    estimated_cost_paisa: int | None = None
    repair_provider: str | None = None
    expected_completion_date: date | None = None
    report_date: date | None = None
    reported_by_name: str | None = None
    status: str = "reported"
    cashbook_entry_id: uuid.UUID | None = None
    payment_status: str = "not_required"
    reported_at: datetime
    repaired_at: datetime | None = None


class AssetHistoryOut(BaseModel):
    id: uuid.UUID
    event_type: str
    from_room_name: str | None = None
    to_room_name: str | None = None
    from_staff_name: str | None = None
    to_staff_name: str | None = None
    department: str | None = None
    reason: str | None = None
    actor_name: str = "Staff"
    occurred_at: datetime


class SchoolAssetOut(BaseModel):
    id: uuid.UUID
    asset_tag: str
    name: str
    category: str = "equipment"
    serial_number: str | None = None
    brand: str | None = None
    model: str | None = None
    purchase_date: date | None = None
    purchase_cost_paisa: int | None = None
    supplier: str | None = None
    warranty_expiry: date | None = None
    campus_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    room_name: str = ""
    assigned_staff_id: uuid.UUID | None = None
    assigned_staff_name: str = ""
    department: str | None = None
    condition: str = "good"
    status: str
    notes: str | None = None
    cashbook_entry_id: uuid.UUID | None = None
    payment_status: str = "not_required"
    maintenance_logs: list[AssetMaintenanceOut] = Field(default_factory=list)
    history: list[AssetHistoryOut] = Field(default_factory=list)


# --- Transport, Pickup, Visitors (preserved) ---


class TransportRouteCreate(BaseModel):
    route_name: str = Field(min_length=2, max_length=120)
    vehicle_no: str = Field(min_length=2, max_length=48)
    driver_name: str = Field(min_length=2, max_length=120)
    campus_id: uuid.UUID | None = None
    seating_capacity: int | None = Field(default=None, gt=0, le=200)
    fee_rule_id: uuid.UUID | None = None


class TransportRouteUpdate(BaseModel):
    route_name: str | None = Field(default=None, min_length=2, max_length=120)
    vehicle_no: str | None = Field(default=None, min_length=2, max_length=48)
    driver_name: str | None = Field(default=None, min_length=2, max_length=120)
    campus_id: uuid.UUID | None = None
    seating_capacity: int | None = Field(default=None, gt=0, le=200)
    clear_capacity: bool = False
    fee_rule_id: uuid.UUID | None = None
    clear_fee_rule: bool = False


class TransportRouteStatusUpdate(BaseModel):
    status: Literal["active", "inactive"]
    reason: str | None = Field(default=None, max_length=300)


class TransportRouteOut(BaseModel):
    id: uuid.UUID
    campus_id: uuid.UUID | None = None
    campus_name: str = ""
    route_name: str
    vehicle_no: str
    driver_name: str
    seating_capacity: int | None = None
    status: str = "active"
    fee_rule_id: uuid.UUID | None = None
    fee_rule_name: str | None = None
    fee_amount_paisa: int | None = None
    active_riders_count: int = 0
    scheduled_riders_count: int = 0
    distinct_stops_count: int = 0
    distinct_stops: list[str] = Field(default_factory=list)
    available_seats: int | None = None
    occupancy_percent: int | None = None
    school_today: date | None = None


class TransportRiderCreate(BaseModel):
    route_id: uuid.UUID
    student_id: uuid.UUID
    stop_name: str = Field(min_length=2, max_length=120)
    starts_on: date


class TransportRiderStopUpdate(BaseModel):
    stop_name: str = Field(min_length=2, max_length=120)


class TransportRiderTransferRequest(BaseModel):
    destination_route_id: uuid.UUID
    new_stop_name: str = Field(min_length=2, max_length=120)
    effective_date: date | None = None
    reason: str | None = Field(default=None, max_length=300)


class TransportRiderEndRequest(BaseModel):
    ends_on: date | None = None
    reason: str | None = Field(default=None, max_length=300)


class TransportRiderOut(BaseModel):
    id: uuid.UUID
    route_id: uuid.UUID
    route_name: str = ""
    student_id: uuid.UUID
    student_name: str = ""
    admission_no: str = ""
    class_name: str = ""
    section_name: str = ""
    stop_name: str
    starts_on: date
    ends_on: date | None = None
    status: str
    is_scheduled: bool = False
    end_reason: str | None = None
    transferred_to_route_id: uuid.UUID | None = None
    transferred_to_route_name: str | None = None


class TransportDelayAlertRequest(BaseModel):
    delay_minutes: int | None = Field(default=None, gt=0, le=360)
    message: str = Field(min_length=3, max_length=450)
    idempotency_key: str | None = Field(default=None, max_length=128)


class TransportDelayAlertOut(BaseModel):
    id: uuid.UUID | None = None
    route_id: uuid.UUID
    delay_minutes: int | None = None
    message: str = ""
    notified_student_ids: list[uuid.UUID] = Field(default_factory=list)
    recipient_student_count: int = 0
    recipient_guardian_count: int = 0
    skipped_count: int = 0
    delivery_status: str = "queued"
    sent_at: datetime | None = None


class TransportPrintRiderOut(BaseModel):
    serial_no: int
    student_name: str
    admission_no: str
    class_name: str
    section_name: str
    stop_name: str


class TransportRoutePrintOut(BaseModel):
    school_name: str
    route_name: str
    vehicle_no: str
    driver_name: str
    print_date: date
    total_students: int
    seating_capacity: int | None = None
    riders: list[TransportPrintRiderOut] = Field(default_factory=list)


class TransportFeeRuleOptionOut(BaseModel):
    id: uuid.UUID
    name: str
    amount_paisa: int
    frequency: str


class FamilyTransportAlertOut(BaseModel):
    id: uuid.UUID
    delay_minutes: int | None = None
    message: str
    sent_at: datetime


class FamilyChildTransportOut(BaseModel):
    student_id: uuid.UUID
    student_name: str
    route_id: uuid.UUID
    route_name: str
    vehicle_no: str
    driver_name: str
    stop_name: str
    starts_on: date
    recent_delay_alerts: list[FamilyTransportAlertOut] = Field(default_factory=list)


class PickupGrantCreate(BaseModel):
    student_id: uuid.UUID
    authorized_person_name: str = Field(min_length=2, max_length=160)
    relationship: str = Field(min_length=2, max_length=64)
    expires_at: datetime


class PickupGrantOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    student_name: str = ""
    admission_no: str = ""
    class_name: str = ""
    section_name: str = ""
    authorized_person_name: str
    relationship: str
    expires_at: datetime
    status: str


class PickupHandoverRequest(BaseModel):
    physical_id_checked: bool


class PickupHandoverOut(BaseModel):
    id: uuid.UUID
    grant_id: uuid.UUID
    physical_id_checked: bool
    handed_over_at: datetime


class VisitorCheckInRequest(BaseModel):
    visitor_name: str = Field(min_length=2, max_length=160)
    purpose: str = Field(min_length=2, max_length=200)
    host_staff_id: uuid.UUID | None = None


class VisitorLogOut(BaseModel):
    id: uuid.UUID
    visitor_name: str
    purpose: str
    host_staff_id: uuid.UUID | None
    checked_in_at: datetime
    checked_out_at: datetime | None


class OperationPayment(BaseModel):
    kind: Literal["stock", "asset", "repair"]
    id: uuid.UUID
    label: str
    amount_paisa: int | None
    status: str


class PendingWriteOff(BaseModel):
    approval_pending: Literal[True] = True
