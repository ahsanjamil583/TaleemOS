import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.operations import schemas as s
from app.modules.operations.models import (
    AssetMaintenanceLog,
    LibraryCopy,
    LibraryLoan,
    LibraryTitle,
    PickupGrant,
    PickupHandover,
    SchoolAsset,
    StockItem,
    StockMovement,
    StockRoomAllocation,
    TransportRider,
    TransportRoute,
    VisitorLog,
)


async def create_library_title(
    db: AsyncSession, actor: TenantContext, body: s.LibraryTitleCreate
) -> LibraryTitle:
    row = LibraryTitle(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def create_library_copy(
    db: AsyncSession, actor: TenantContext, body: s.LibraryCopyCreate
) -> LibraryCopy:
    row = LibraryCopy(school_id=actor.school_id, status="available", **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def issue_library_loan(
    db: AsyncSession, actor: TenantContext, body: s.LibraryLoanIssueRequest
) -> LibraryLoan:
    sid = actor.school_id
    copy = await db.scalar(
        select(LibraryCopy)
        .where(LibraryCopy.school_id == sid, LibraryCopy.id == body.copy_id)
        .with_for_update()
    )
    if copy is None:
        raise HTTPException(status_code=404, detail="Library copy not found")
    if copy.status != "available":
        raise HTTPException(status_code=409, detail="Library copy is already on loan or unavailable")

    copy.status = "on_loan"
    loan = LibraryLoan(
        school_id=sid,
        copy_id=copy.id,
        borrower_type=body.borrower_type,
        borrower_id=body.borrower_id,
        issued_on=date.today(),
        due_on=body.due_on,
    )
    db.add(loan)
    await db.flush()
    return loan


async def return_library_loan(
    db: AsyncSession, actor: TenantContext, loan_id: uuid.UUID
) -> LibraryLoan:
    sid = actor.school_id
    loan = await db.scalar(
        select(LibraryLoan)
        .where(LibraryLoan.school_id == sid, LibraryLoan.id == loan_id)
        .with_for_update()
    )
    if loan is None:
        raise HTTPException(status_code=404, detail="Library loan not found")
    if loan.returned_at is not None:
        raise HTTPException(status_code=409, detail="Loan already returned")

    copy = await db.scalar(
        select(LibraryCopy).where(LibraryCopy.school_id == sid, LibraryCopy.id == loan.copy_id).with_for_update()
    )
    if copy:
        copy.status = "available"
    loan.returned_at = datetime.now(UTC)
    await db.flush()
    return loan


async def list_library_copies(db: AsyncSession, school_id: uuid.UUID) -> list[LibraryCopy]:
    return list(await db.scalars(select(LibraryCopy).where(LibraryCopy.school_id == school_id)))


async def create_stock_item(
    db: AsyncSession, actor: TenantContext, body: s.StockItemCreate
) -> StockItem:
    sid = actor.school_id
    item = StockItem(
        school_id=sid,
        category=body.category,
        name=body.name,
        total_quantity=body.initial_quantity,
    )
    db.add(item)
    await db.flush()
    db.add(
        StockRoomAllocation(
            school_id=sid,
            item_id=item.id,
            room_id=body.room_id,
            quantity=body.initial_quantity,
        )
    )
    await db.flush()
    return item


async def transfer_stock_between_rooms(
    db: AsyncSession, actor: TenantContext, body: s.StockTransferRequest
) -> StockMovement:
    sid = actor.school_id
    if body.from_room_id == body.to_room_id:
        raise HTTPException(status_code=422, detail="Source and destination rooms must differ")

    from_alloc = await db.scalar(
        select(StockRoomAllocation)
        .where(
            StockRoomAllocation.school_id == sid,
            StockRoomAllocation.item_id == body.item_id,
            StockRoomAllocation.room_id == body.from_room_id,
        )
        .with_for_update()
    )
    if from_alloc is None or from_alloc.quantity < body.quantity:
        raise HTTPException(status_code=409, detail="Insufficient stock in source room")

    to_alloc = await db.scalar(
        select(StockRoomAllocation)
        .where(
            StockRoomAllocation.school_id == sid,
            StockRoomAllocation.item_id == body.item_id,
            StockRoomAllocation.room_id == body.to_room_id,
        )
        .with_for_update()
    )
    if to_alloc is None:
        to_alloc = StockRoomAllocation(
            school_id=sid, item_id=body.item_id, room_id=body.to_room_id, quantity=0
        )
        db.add(to_alloc)

    from_alloc.quantity -= body.quantity
    to_alloc.quantity += body.quantity
    mov = StockMovement(
        school_id=sid,
        item_id=body.item_id,
        movement_type="transfer",
        from_room_id=body.from_room_id,
        to_room_id=body.to_room_id,
        quantity=body.quantity,
        reason=body.reason,
    )
    db.add(mov)
    await db.flush()
    return mov


async def list_stock_items(db: AsyncSession, school_id: uuid.UUID) -> list[StockItem]:
    return list(await db.scalars(select(StockItem).where(StockItem.school_id == school_id)))


async def create_asset(
    db: AsyncSession, actor: TenantContext, body: s.SchoolAssetCreate
) -> SchoolAsset:
    row = SchoolAsset(school_id=actor.school_id, status="active", **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def reassign_asset(
    db: AsyncSession, actor: TenantContext, asset_id: uuid.UUID, body: s.SchoolAssetReassignRequest
) -> SchoolAsset:
    asset = await db.scalar(
        select(SchoolAsset).where(SchoolAsset.school_id == actor.school_id, SchoolAsset.id == asset_id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    asset.room_id = body.room_id
    asset.assigned_staff_id = body.assigned_staff_id
    asset.status = body.status
    await db.flush()
    return asset


async def add_asset_maintenance(
    db: AsyncSession, actor: TenantContext, asset_id: uuid.UUID, body: s.AssetMaintenanceCreate
) -> AssetMaintenanceLog:
    asset = await db.scalar(
        select(SchoolAsset).where(SchoolAsset.school_id == actor.school_id, SchoolAsset.id == asset_id)
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    log = AssetMaintenanceLog(
        school_id=actor.school_id,
        asset_id=asset_id,
        issue=body.issue,
        resolution=body.resolution,
        cost_paisa=body.cost_paisa,
        repaired_at=datetime.now(UTC) if body.resolution else None,
    )
    db.add(log)
    await db.flush()
    return log


async def list_assets(db: AsyncSession, school_id: uuid.UUID) -> list[s.SchoolAssetOut]:
    assets = list(await db.scalars(select(SchoolAsset).where(SchoolAsset.school_id == school_id)))
    logs = list(
        await db.scalars(
            select(AssetMaintenanceLog)
            .where(AssetMaintenanceLog.school_id == school_id)
            .order_by(AssetMaintenanceLog.reported_at.desc())
        )
    )
    by_aid: dict[uuid.UUID, list[s.AssetMaintenanceOut]] = {}
    for lg in logs:
        by_aid.setdefault(lg.asset_id, []).append(
            s.AssetMaintenanceOut(
                id=lg.id,
                asset_id=lg.asset_id,
                issue=lg.issue,
                resolution=lg.resolution,
                cost_paisa=lg.cost_paisa,
                reported_at=lg.reported_at,
            )
        )
    return [
        s.SchoolAssetOut(
            id=a.id,
            asset_tag=a.asset_tag,
            name=a.name,
            room_id=a.room_id,
            assigned_staff_id=a.assigned_staff_id,
            status=a.status,
            maintenance_logs=by_aid.get(a.id, []),
        )
        for a in assets
    ]


async def create_transport_route(
    db: AsyncSession, actor: TenantContext, body: s.TransportRouteCreate
) -> TransportRoute:
    row = TransportRoute(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def list_transport_routes(db: AsyncSession, school_id: uuid.UUID) -> list[TransportRoute]:
    return list(await db.scalars(select(TransportRoute).where(TransportRoute.school_id == school_id)))


async def assign_transport_rider(
    db: AsyncSession, actor: TenantContext, body: s.TransportRiderCreate
) -> TransportRider:
    row = TransportRider(school_id=actor.school_id, status="active", **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def end_transport_rider(
    db: AsyncSession, actor: TenantContext, rider_id: uuid.UUID
) -> TransportRider:
    row = await db.scalar(
        select(TransportRider).where(
            TransportRider.school_id == actor.school_id, TransportRider.id == rider_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport rider not found")
    row.status = "ended"
    row.ends_on = date.today()
    await db.flush()
    return row


async def send_transport_delay_alert(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID, body: s.TransportDelayAlertRequest
) -> s.TransportDelayAlertOut:
    today = date.today()
    active_riders = list(
        await db.scalars(
            select(TransportRider).where(
                TransportRider.school_id == actor.school_id,
                TransportRider.route_id == route_id,
                TransportRider.status == "active",
            )
        )
    )
    student_ids = [
        r.student_id for r in active_riders if r.ends_on is None or r.ends_on >= today
    ]
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.delay_alert",
        target_type="transport_route",
        target_id=str(route_id),
        metadata={"notified_count": len(student_ids), "message": body.message},
    )
    return s.TransportDelayAlertOut(route_id=route_id, notified_student_ids=student_ids)


async def create_pickup_grant(
    db: AsyncSession, actor: TenantContext, body: s.PickupGrantCreate
) -> PickupGrant:
    row = PickupGrant(school_id=actor.school_id, status="active", **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def record_pickup_handover(
    db: AsyncSession, actor: TenantContext, grant_id: uuid.UUID, body: s.PickupHandoverRequest
) -> PickupHandover:
    if not body.physical_id_checked:
        raise HTTPException(
            status_code=422,
            detail="Physical identity check is required before student handover",
        )
    grant = await db.scalar(
        select(PickupGrant).where(PickupGrant.school_id == actor.school_id, PickupGrant.id == grant_id)
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Pickup grant not found")
    now = datetime.now(UTC)
    if grant.status != "active" or grant.revoked_at is not None or grant.expires_at < now:
        raise HTTPException(
            status_code=403,
            detail="Pickup authority has expired or been revoked",
        )
    handover = PickupHandover(
        school_id=actor.school_id,
        grant_id=grant.id,
        physical_id_checked=True,
        handed_over_by_user_id=actor.user_id,
    )
    db.add(handover)
    await db.flush()
    return handover


async def check_in_visitor(
    db: AsyncSession, actor: TenantContext, body: s.VisitorCheckInRequest
) -> VisitorLog:
    row = VisitorLog(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def check_out_visitor(
    db: AsyncSession, actor: TenantContext, visitor_id: uuid.UUID
) -> VisitorLog:
    row = await db.scalar(
        select(VisitorLog)
        .where(VisitorLog.school_id == actor.school_id, VisitorLog.id == visitor_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Visitor record not found")
    if row.checked_out_at is not None:
        raise HTTPException(status_code=409, detail="Visitor has already been checked out")
    row.checked_out_at = datetime.now(UTC)
    await db.flush()
    return row


async def list_visitors(db: AsyncSession, school_id: uuid.UUID) -> list[VisitorLog]:
    return list(
        await db.scalars(
            select(VisitorLog)
            .where(VisitorLog.school_id == school_id)
            .order_by(VisitorLog.checked_in_at.desc())
        )
    )
