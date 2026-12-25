import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
from app.modules.operations import schemas as s
from app.modules.operations import service

router = APIRouter(prefix="/schools/{school_id}/operations", tags=["operations"])


@router.post("/library/titles", response_model=s.LibraryTitleOut)
async def create_library_title(
    body: s.LibraryTitleCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_library_title(db, actor, body)
    await db.commit()
    return row


@router.post("/library/copies", response_model=s.LibraryCopyOut)
async def create_library_copy(
    body: s.LibraryCopyCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_library_copy(db, actor, body)
    await db.commit()
    return row


@router.get("/library/copies", response_model=list[s.LibraryCopyOut])
async def list_library_copies(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_library_copies(db, actor.school_id)


@router.post("/library/loans", response_model=s.LibraryLoanOut)
async def issue_library_loan(
    body: s.LibraryLoanIssueRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.issue_library_loan(db, actor, body)
    await db.commit()
    return row


@router.post("/library/loans/{loan_id}/return", response_model=s.LibraryLoanOut)
async def return_library_loan(
    loan_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.return_library_loan(db, actor, loan_id)
    await db.commit()
    return row


@router.post("/stock/items", response_model=s.StockItemOut)
async def create_stock_item(
    body: s.StockItemCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_stock_item(db, actor, body)
    await db.commit()
    return row


@router.get("/stock/items", response_model=list[s.StockItemOut])
async def list_stock_items(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_stock_items(db, actor.school_id)


@router.post("/stock/transfers", response_model=s.StockMovementOut)
async def transfer_stock(
    body: s.StockTransferRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.transfer_stock_between_rooms(db, actor, body)
    await db.commit()
    return row


@router.post("/assets", response_model=s.SchoolAssetOut)
async def create_asset(
    body: s.SchoolAssetCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_asset(db, actor, body)
    await db.commit()
    return s.SchoolAssetOut(
        id=row.id,
        asset_tag=row.asset_tag,
        name=row.name,
        room_id=row.room_id,
        assigned_staff_id=row.assigned_staff_id,
        status=row.status,
        maintenance_logs=[],
    )


@router.get("/assets", response_model=list[s.SchoolAssetOut])
async def list_assets(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_assets(db, actor.school_id)


@router.patch("/assets/{asset_id}/reassign", response_model=s.SchoolAssetOut)
async def reassign_asset(
    asset_id: uuid.UUID,
    body: s.SchoolAssetReassignRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.reassign_asset(db, actor, asset_id, body)
    await db.commit()
    assets = await service.list_assets(db, actor.school_id)
    return next(a for a in assets if a.id == asset_id)


@router.post("/assets/{asset_id}/maintenance", response_model=s.AssetMaintenanceOut)
async def add_asset_maintenance(
    asset_id: uuid.UUID,
    body: s.AssetMaintenanceCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.add_asset_maintenance(db, actor, asset_id, body)
    await db.commit()
    return row


@router.post("/transport/routes", response_model=s.TransportRouteOut)
async def create_transport_route(
    body: s.TransportRouteCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_transport_route(db, actor, body)
    await db.commit()
    return row


@router.get("/transport/routes", response_model=list[s.TransportRouteOut])
async def list_transport_routes(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_transport_routes(db, actor.school_id)


@router.post("/transport/riders")
async def assign_transport_rider(
    body: s.TransportRiderCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.assign_transport_rider(db, actor, body)
    await db.commit()
    return {"id": str(row.id), "status": row.status}


@router.post("/transport/riders/{rider_id}/end")
async def end_transport_rider(
    rider_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.end_transport_rider(db, actor, rider_id)
    await db.commit()
    return {"id": str(row.id), "status": row.status}


@router.post("/transport/routes/{route_id}/delay-alert", response_model=s.TransportDelayAlertOut)
async def send_transport_delay_alert(
    route_id: uuid.UUID,
    body: s.TransportDelayAlertRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    out = await service.send_transport_delay_alert(db, actor, route_id, body)
    await db.commit()
    return out


@router.post("/pickup/grants", response_model=s.PickupGrantOut)
async def create_pickup_grant(
    body: s.PickupGrantCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.create_pickup_grant(db, actor, body)
    await db.commit()
    return row


@router.post("/pickup/grants/{grant_id}/handover", response_model=s.PickupHandoverOut)
async def record_pickup_handover(
    grant_id: uuid.UUID,
    body: s.PickupHandoverRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.record_pickup_handover(db, actor, grant_id, body)
    await db.commit()
    return row


@router.post("/visitors/check-in", response_model=s.VisitorLogOut)
async def check_in_visitor(
    body: s.VisitorCheckInRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.check_in_visitor(db, actor, body)
    await db.commit()
    return row


@router.post("/visitors/{visitor_id}/check-out", response_model=s.VisitorLogOut)
async def check_out_visitor(
    visitor_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.check_out_visitor(db, actor, visitor_id)
    await db.commit()
    return row


@router.get("/visitors", response_model=list[s.VisitorLogOut])
async def list_visitors(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_visitors(db, actor.school_id)
