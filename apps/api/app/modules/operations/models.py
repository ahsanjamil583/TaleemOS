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


class LibraryTitle(Base):
    """Library book title."""

    __tablename__ = "library_titles"
    __table_args__ = (UniqueConstraint("school_id", "id", name="uq_library_titles_school_id_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    author: Mapped[str] = mapped_column(String(160), nullable=False)


class LibraryCopy(Base):
    """Physical copy of a library title with availability status."""

    __tablename__ = "library_copies"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_library_copies_school_id_id"),
        UniqueConstraint("school_id", "barcode", name="uq_library_copies_barcode"),
        CheckConstraint("status IN ('available', 'on_loan', 'lost', 'retired')", name="ck_lib_copy_status"),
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


class LibraryLoan(Base):
    """Loan/return record for a single physical library copy."""

    __tablename__ = "library_loans"
    __table_args__ = (
        CheckConstraint("borrower_type IN ('student', 'staff')", name="ck_lib_loan_borrower"),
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


class StockItem(Base):
    """School inventory item with school-wide total quantity."""

    __tablename__ = "stock_items"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_stock_items_school_id_id"),
        CheckConstraint("total_quantity >= 0", name="ck_stock_total_nonneg"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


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
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class StockMovement(Base):
    """Audit trail for room-to-room stock transfers and explicit adjustments."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        CheckConstraint("movement_type IN ('transfer', 'adjustment')", name="ck_stock_mov_type"),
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
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    movement_type: Mapped[str] = mapped_column(String(24), nullable=False)
    from_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    to_room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(String(300), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class SchoolAsset(Base):
    """Tracked school asset with room location and responsible staff member."""

    __tablename__ = "school_assets"
    __table_args__ = (
        UniqueConstraint("school_id", "id", name="uq_school_assets_school_id_id"),
        UniqueConstraint("school_id", "asset_tag", name="uq_school_assets_tag"),
        CheckConstraint("status IN ('active', 'in_repair', 'retired')", name="ck_asset_status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    asset_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    room_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    assigned_staff_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class AssetMaintenanceLog(Base):
    """Immutable repair/maintenance history preserved across asset reassignments."""

    __tablename__ = "asset_maintenance_logs"
    __table_args__ = (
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
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    repaired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TransportRoute(Base):
    """School transport route with vehicle, driver, and optional linked fee rule."""

    __tablename__ = "transport_routes"
    __table_args__ = (UniqueConstraint("school_id", "id", name="uq_transport_routes_school_id_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    route_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_no: Mapped[str] = mapped_column(String(48), nullable=False)
    driver_name: Mapped[str] = mapped_column(String(120), nullable=False)
    fee_rule_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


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
