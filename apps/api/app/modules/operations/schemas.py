import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class LibraryTitleCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    author: str = Field(min_length=2, max_length=160)
    isbn: str | None = Field(default=None, max_length=32)


class LibraryTitleOut(BaseModel):
    id: uuid.UUID
    title: str
    author: str
    isbn: str | None


class LibraryCopyCreate(BaseModel):
    title_id: uuid.UUID
    barcode: str = Field(min_length=2, max_length=64)


class LibraryCopyOut(BaseModel):
    id: uuid.UUID
    title_id: uuid.UUID
    barcode: str
    status: str


class LibraryLoanIssueRequest(BaseModel):
    copy_id: uuid.UUID
    borrower_type: Literal["student", "staff"]
    borrower_id: uuid.UUID
    due_on: date


class LibraryLoanOut(BaseModel):
    id: uuid.UUID
    copy_id: uuid.UUID
    borrower_type: str
    borrower_id: uuid.UUID
    issued_on: date
    due_on: date
    returned_at: datetime | None


class StockItemCreate(BaseModel):
    category: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=160)
    room_id: uuid.UUID
    initial_quantity: int = Field(ge=0)


class StockItemOut(BaseModel):
    id: uuid.UUID
    category: str
    name: str
    total_quantity: int


class StockTransferRequest(BaseModel):
    item_id: uuid.UUID
    from_room_id: uuid.UUID
    to_room_id: uuid.UUID
    quantity: int = Field(gt=0)
    reason: str = Field(min_length=2, max_length=300)


class StockMovementOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    movement_type: str
    from_room_id: uuid.UUID | None
    to_room_id: uuid.UUID | None
    quantity: int
    reason: str
    created_at: datetime


class SchoolAssetCreate(BaseModel):
    asset_tag: str = Field(min_length=2, max_length=64)
    name: str = Field(min_length=2, max_length=160)
    room_id: uuid.UUID | None = None
    assigned_staff_id: uuid.UUID | None = None


class SchoolAssetReassignRequest(BaseModel):
    room_id: uuid.UUID | None = None
    assigned_staff_id: uuid.UUID | None = None
    status: Literal["active", "in_repair", "retired"] = "active"


class AssetMaintenanceCreate(BaseModel):
    issue: str = Field(min_length=3, max_length=300)
    resolution: str | None = Field(default=None, max_length=300)
    cost_paisa: int = Field(default=0, ge=0)


class AssetMaintenanceOut(BaseModel):
    id: uuid.UUID
    asset_id: uuid.UUID
    issue: str
    resolution: str | None
    cost_paisa: int
    reported_at: datetime


class SchoolAssetOut(BaseModel):
    id: uuid.UUID
    asset_tag: str
    name: str
    room_id: uuid.UUID | None
    assigned_staff_id: uuid.UUID | None
    status: str
    maintenance_logs: list[AssetMaintenanceOut] = []


class TransportRouteCreate(BaseModel):
    route_name: str = Field(min_length=2, max_length=120)
    vehicle_no: str = Field(min_length=2, max_length=48)
    driver_name: str = Field(min_length=2, max_length=120)
    fee_rule_id: uuid.UUID | None = None


class TransportRouteOut(BaseModel):
    id: uuid.UUID
    route_name: str
    vehicle_no: str
    driver_name: str
    fee_rule_id: uuid.UUID | None


class TransportRiderCreate(BaseModel):
    route_id: uuid.UUID
    student_id: uuid.UUID
    stop_name: str = Field(min_length=2, max_length=120)
    starts_on: date


class TransportDelayAlertRequest(BaseModel):
    message: str = Field(min_length=3, max_length=300)


class TransportDelayAlertOut(BaseModel):
    route_id: uuid.UUID
    notified_student_ids: list[uuid.UUID]


class PickupGrantCreate(BaseModel):
    student_id: uuid.UUID
    authorized_person_name: str = Field(min_length=2, max_length=160)
    relationship: str = Field(min_length=2, max_length=64)
    expires_at: datetime


class PickupGrantOut(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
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
