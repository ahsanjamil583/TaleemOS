import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.entitlements import require_module
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.operations import assets_service as asset_svc
from app.modules.operations import inventory_service as inv_svc
from app.modules.operations import library_service as lib_svc
from app.modules.operations import schemas as s
from app.modules.operations import service
from app.modules.operations import transport_service as transport_svc

router = APIRouter(prefix="/schools/{school_id}/operations", tags=["operations"])
library_router = APIRouter(dependencies=[Depends(require_module("library"))])
transport_router = APIRouter(dependencies=[Depends(require_module("transport"))])
core_router = APIRouter()


def require_any_permission(*permissions: str):
    async def _dep(
        tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
    ) -> tuple[AsyncSession, TenantContext]:
        db, actor = tenant_db
        for perm in permissions:
            if await has_permission(db, actor, perm):
                return db, actor
        raise HTTPException(
            status_code=403,
            detail=f"Permission denied: requires one of {', '.join(permissions)}",
        )

    return Depends(_dep)


# --- Shared Lookups ---


@core_router.get("/lookups/rooms", response_model=list[s.OperationRoomOut])
async def list_operation_rooms(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "setup.manage", "inventory.read", "inventory.manage", "assets.read", "assets.manage", "library.read", "library.manage_catalogue"
    ),
):
    return await service.list_operation_rooms(*tenant_db)


@core_router.get("/lookups/students", response_model=list[s.OperationStudentOptionOut])
async def search_operation_students(
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.read", "students.manage", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await service.search_operation_students(db, actor, q=q, limit=limit, offset=offset)


@core_router.get("/lookups/staff", response_model=list[s.OperationStaffOptionOut])
async def search_operation_staff(
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "staff.read", "library.issue", "assets.assign", "inventory.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await service.search_operation_staff(db, actor, q=q, limit=limit, offset=offset)


@core_router.get("/lookups/financial-accounts", response_model=list[s.OperationFinancialAccountOut])
async def list_operation_financial_accounts(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.receive", "assets.manage", "assets.maintenance", "library.manage_losses",
        "fees.collect", "finance.accounts.manage", "setup.manage",
    ),
):
    return await service.list_operation_financial_accounts(*tenant_db)


@core_router.get("/lookups/cashbook-expenses", response_model=list[s.OperationCashbookExpenseOut])
async def list_operation_cashbook_expenses(
    q: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "fees.collect", "finance.accounts.manage", "setup.manage",
    ),
):
    db, actor = tenant_db
    return await service.list_operation_cashbook_expenses(db, actor, q=q, limit=limit)


# --- Library ---


@library_router.get("/library/dashboard", response_model=s.LibraryDashboardOut)
async def get_library_dashboard(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.manage_catalogue", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.get_library_dashboard(db, actor.school_id)


@library_router.get("/library/settings", response_model=s.LibrarySettingsOut)
async def get_library_settings(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.manage_settings", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.get_library_settings(db, actor.school_id)


@library_router.put("/library/settings", response_model=s.LibrarySettingsOut)
async def update_library_settings(
    body: s.LibrarySettingsUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_settings", "setup.manage"
    ),
):
    db, actor = tenant_db
    out = await lib_svc.update_library_settings(db, actor, body)
    await db.commit()
    return out


@library_router.get("/library/titles", response_model=list[s.LibraryTitleOut])
async def list_library_titles(
    q: str = Query(default=""),
    status: str = Query(default="active"),
    category: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.manage_catalogue", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.list_library_titles(
        db, actor.school_id, q=q, status_filter=status, category=category, limit=limit, offset=offset
    )


@library_router.post("/library/titles", response_model=s.LibraryTitleOut)
async def create_library_title(
    body: s.LibraryTitleCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_catalogue", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.create_library_title(db, actor, body)
    await db.commit()
    return row


@library_router.patch("/library/titles/{title_id}", response_model=s.LibraryTitleOut)
async def update_library_title(
    title_id: uuid.UUID,
    body: s.LibraryTitleUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_catalogue", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.update_library_title(db, actor, title_id, body)
    await db.commit()
    return row


@library_router.post("/library/copies", response_model=s.LibraryCopyOut)
async def create_library_copy(
    body: s.LibraryCopyCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_catalogue", "setup.manage"
    ),
):
    db, actor = tenant_db
    rows = await lib_svc.create_library_copies(db, actor, body)
    await db.commit()
    return rows[0]


@library_router.post("/library/copies/bulk", response_model=list[s.LibraryCopyOut])
async def create_library_copies_bulk(
    body: s.LibraryCopyCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_catalogue", "setup.manage"
    ),
):
    db, actor = tenant_db
    rows = await lib_svc.create_library_copies(db, actor, body)
    await db.commit()
    return rows


@library_router.get("/library/copies", response_model=list[s.LibraryCopyOut])
async def list_library_copies(
    q: str = Query(default=""),
    status: str = Query(default="all"),
    title_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.manage_catalogue", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.list_library_copies(
        db, actor, q=q, status_filter=status, title_id=title_id, limit=limit, offset=offset
    )


@library_router.post("/library/copies/{copy_id}/recover", response_model=s.LibraryCopyOut)
async def recover_library_copy(
    copy_id: uuid.UUID,
    body: s.LibraryCopyRecoverRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_losses", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.recover_library_copy(db, actor, copy_id, body)
    await db.commit()
    return row


@library_router.get("/library/loans", response_model=list[s.LibraryLoanOut])
async def list_library_loans(
    status: str = Query(default="active"),
    borrower_type: str = Query(default=""),
    q: str = Query(default=""),
    overdue_only: bool = Query(default=False),
    due_today_only: bool = Query(default=False),
    title_id: uuid.UUID | None = Query(default=None),
    copy_id: uuid.UUID | None = Query(default=None),
    borrower_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.issue", "library.return", "library.manage_catalogue", "setup.manage", "students.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.list_library_loans(
        db,
        actor,
        status_filter=status,
        borrower_type=borrower_type,
        q=q,
        overdue_only=overdue_only,
        due_today_only=due_today_only,
        title_id=title_id,
        copy_id=copy_id,
        borrower_id=borrower_id,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )


@library_router.post("/library/loans", response_model=s.LibraryLoanOut)
async def issue_library_loan(
    body: s.LibraryLoanIssueRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.issue", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.issue_library_loan(db, actor, body)
    await db.commit()
    return row


@library_router.post("/library/loans/{loan_id}/return", response_model=s.LibraryLoanOut)
async def return_library_loan(
    loan_id: uuid.UUID,
    body: s.LibraryLoanReturnRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.return", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.return_library_loan(db, actor, loan_id, body)
    await db.commit()
    return row


@library_router.post("/library/loans/{loan_id}/lost", response_model=s.LibraryLoanOut)
async def mark_library_loan_lost(
    loan_id: uuid.UUID,
    body: s.LibraryLoanLostRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.manage_losses", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.mark_library_loan_lost(db, actor, loan_id, body)
    await db.commit()
    return row


@library_router.post("/library/loans/{loan_id}/renew", response_model=s.LibraryLoanOut)
async def renew_library_loan(
    loan_id: uuid.UUID,
    body: s.LibraryLoanRenewRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.renew", "library.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.renew_library_loan(db, actor, loan_id, body)
    await db.commit()
    return row


@library_router.post("/library/loans/{loan_id}/remind", response_model=s.LibraryReminderOut)
async def send_library_overdue_reminder(
    loan_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.send_reminders", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await lib_svc.send_overdue_reminder(db, actor, loan_id)
    await db.commit()
    return row


@library_router.get("/library/reminders", response_model=list[s.LibraryReminderOut])
async def list_library_reminders(
    loan_id: uuid.UUID | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "library.send_reminders", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await lib_svc.list_library_reminders(db, actor.school_id, loan_id=loan_id)


@library_router.get("/library/reports/export.csv")
async def export_library_report_csv(
    report_type: str = Query(default="catalogue"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "library.read", "records.export", "setup.manage"
    ),
):
    db, actor = tenant_db
    csv_data = await lib_svc.export_library_csv(db, actor, report_type)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="library_{report_type}.csv"'},
    )


# --- Stock & Inventory ---


@core_router.get("/stock/dashboard", response_model=s.StockDashboardOut)
async def get_stock_dashboard(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.read", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.get_stock_dashboard(db, actor)


@core_router.post("/stock/items", response_model=s.StockItemOut)
async def create_stock_item(
    body: s.StockItemCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.create_stock_item(db, actor, body)
    await db.commit()
    return row


@core_router.patch("/stock/items/{item_id}", response_model=s.StockItemOut)
async def update_stock_item(
    item_id: uuid.UUID,
    body: s.StockItemUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.update_stock_item(db, actor, item_id, body)
    await db.commit()
    return row


@core_router.get("/stock/items", response_model=list[s.StockItemOut])
async def list_stock_items(
    q: str = Query(default=""),
    category: str = Query(default=""),
    stock_status: str = Query(default="all"),
    status: str = Query(default="active"),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.read", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.list_stock_items(
        db, actor, q=q, category=category, stock_status=stock_status, status_filter=status, limit=limit, offset=offset
    )


@core_router.get("/supply-requests/catalogue", response_model=list[s.SupplyCatalogueItemOut])
async def list_supply_catalogue(
    q: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=300),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.request", "inventory.read", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.list_supply_catalogue(db, actor, q=q, limit=limit)


@core_router.get("/payments", response_model=list[s.OperationPayment])
async def outstanding_payments(tenant_db=Depends(require_permission("fees.collect"))):
    return await service.operation_payments(*tenant_db)


@core_router.post("/payments/{kind}/{record_id}", response_model=s.OperationPayment)
async def settle_payment(
    kind: Literal["stock", "asset", "repair"], record_id: uuid.UUID, body: s.FinanceLinkInput,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128),
    tenant_db=Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    req_hash = compute_request_hash({"kind": kind, "id": str(record_id), "finance": body.model_dump(mode="json")}) if idempotency_key else None
    if idempotency_key and req_hash:
        prior = await check_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.settlement",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    row = await service.settle_payment(db, actor, kind, record_id, body)
    if idempotency_key and req_hash:
        await store_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.settlement",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=200,
            response_body=row.model_dump(mode="json"),
        )
    await db.commit()
    return row


@core_router.post("/stock/in", response_model=s.StockMovementOut)
async def receive_stock(
    body: s.StockInRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.receive", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    req_hash = compute_request_hash(body.model_dump(mode="json")) if idempotency_key else None
    if idempotency_key and req_hash:
        prior = await check_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.stock.in",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    row = await inv_svc.receive_stock(db, actor, body)
    if idempotency_key and req_hash:
        await store_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.stock.in",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=200,
            response_body=row.model_dump(mode="json"),
        )
    await db.commit()
    return row


@core_router.post("/stock/out", response_model=s.StockMovementOut | s.PendingWriteOff)
async def issue_stock_out(
    body: s.StockOutRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.issue", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.issue_stock_out(db, actor, body)
    await db.commit()
    return row


@core_router.post("/stock/transfers", response_model=s.StockMovementOut)
async def transfer_stock(
    body: s.StockTransferRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.transfer", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.transfer_stock_between_rooms(db, actor, body)
    await db.commit()
    return row


@core_router.get("/stock/movements", response_model=list[s.StockMovementOut])
async def list_stock_movements(
    item_id: uuid.UUID | None = Query(default=None),
    room_id: uuid.UUID | None = Query(default=None),
    movement_type: str = Query(default=""),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.read", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.list_stock_movements(
        db, actor, item_id=item_id, room_id=room_id, movement_type=movement_type,
        from_date=from_date, to_date=to_date, limit=limit, offset=offset,
    )


@core_router.post("/stock/movements/{movement_id}/reverse", response_model=s.StockMovementOut)
async def reverse_stock_movement(
    movement_id: uuid.UUID,
    reason: str = Query(min_length=3, max_length=300),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.approve", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.reverse_stock_movement(db, actor, movement_id, reason)
    await db.commit()
    return row


@core_router.get("/stock/adjustments", response_model=list[s.StockAdjustmentOut])
async def list_stock_adjustments(
    status: str = Query(default="all"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.read", "inventory.adjust", "inventory.approve", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.list_stock_adjustments(db, actor, status_filter=status)


@core_router.post("/stock/adjustments", response_model=s.StockAdjustmentOut)
async def create_stock_adjustment(
    body: s.StockAdjustmentCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.adjust", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.create_stock_adjustment(db, actor, body)
    await db.commit()
    return row


@core_router.post("/stock/adjustments/{adjustment_id}/decide", response_model=s.StockAdjustmentOut)
async def decide_stock_adjustment(
    adjustment_id: uuid.UUID,
    body: s.StockAdjustmentDecide,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.approve", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.decide_stock_adjustment(db, actor, adjustment_id, body)
    await db.commit()
    return row


@core_router.get("/stock/reports/export.csv")
async def export_inventory_report_csv(
    report_type: str = Query(default="current_stock"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.read", "records.export", "setup.manage"
    ),
):
    db, actor = tenant_db
    csv_data = await inv_svc.export_inventory_csv(db, actor, report_type)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="inventory_{report_type}.csv"'},
    )


# --- Supply Requests ---


@core_router.get("/supply-requests", response_model=list[s.SupplyRequestOut])
async def list_supply_requests(
    status: str = Query(default="all"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.request", "inventory.read", "inventory.approve", "inventory.issue", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await inv_svc.list_supply_requests(db, actor, status_filter=status)


@core_router.post("/supply-requests", response_model=s.SupplyRequestOut)
async def create_supply_request(
    body: s.SupplyRequestCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.request", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.create_supply_request(db, actor, body)
    await db.commit()
    return row


@core_router.post("/supply-requests/{request_id}/review", response_model=s.SupplyRequestOut)
async def review_supply_request(
    request_id: uuid.UUID,
    body: s.SupplyRequestReviewIn,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.approve", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.review_supply_request(db, actor, request_id, body)
    await db.commit()
    return row


@core_router.post("/supply-requests/{request_id}/fulfil", response_model=s.SupplyRequestOut)
async def fulfil_supply_request(
    request_id: uuid.UUID,
    body: s.SupplyRequestFulfilIn,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "inventory.issue", "inventory.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await inv_svc.fulfil_supply_request(db, actor, request_id, body)
    await db.commit()
    return row


# --- Assets ---


@core_router.get("/assets/dashboard", response_model=s.AssetDashboardOut)
async def get_asset_dashboard(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.read", "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await asset_svc.get_asset_dashboard(db, actor)


@core_router.post("/assets", response_model=s.SchoolAssetOut)
async def create_asset(
    body: s.SchoolAssetCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    req_hash = compute_request_hash(body.model_dump(mode="json")) if idempotency_key else None
    if idempotency_key and req_hash:
        prior = await check_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.asset.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    row = await asset_svc.create_asset(db, actor, body)
    if idempotency_key and req_hash:
        await store_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.asset.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=200,
            response_body=row.model_dump(mode="json"),
        )
    await db.commit()
    return row


@core_router.get("/assets", response_model=list[s.SchoolAssetOut])
async def list_assets(
    q: str = Query(default=""),
    category: str = Query(default=""),
    status: str = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.read", "assets.manage", "assets.assign", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await asset_svc.list_assets(
        db, actor, q=q, category=category, status_filter=status, limit=limit, offset=offset
    )


@core_router.patch("/assets/{asset_id}/reassign", response_model=s.SchoolAssetOut)
async def reassign_asset(
    asset_id: uuid.UUID,
    body: s.SchoolAssetReassignRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.assign", "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await asset_svc.reassign_asset(db, actor, asset_id, body)
    await db.commit()
    return row


@core_router.post("/assets/{asset_id}/lifecycle", response_model=s.SchoolAssetOut | s.PendingWriteOff)
async def update_asset_lifecycle(
    asset_id: uuid.UUID,
    body: s.AssetLifecycleRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.retire", "assets.approve", "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await asset_svc.update_asset_lifecycle(db, actor, asset_id, body)
    await db.commit()
    return row


@core_router.post("/assets/{asset_id}/maintenance", response_model=s.AssetMaintenanceOut)
async def add_asset_maintenance(
    asset_id: uuid.UUID,
    body: s.AssetMaintenanceCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.report_issue", "assets.maintenance", "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await asset_svc.add_asset_maintenance(db, actor, asset_id, body)
    await db.commit()
    return row


@core_router.patch("/assets/maintenance/{log_id}", response_model=s.AssetMaintenanceOut)
async def update_asset_maintenance(
    log_id: uuid.UUID,
    body: s.AssetMaintenanceUpdate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.maintenance", "assets.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    req_hash = compute_request_hash({"log_id": str(log_id), **body.model_dump(mode="json")}) if idempotency_key else None
    if idempotency_key and req_hash:
        prior = await check_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.asset.maintenance_update",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    row = await asset_svc.update_asset_maintenance(db, actor, log_id, body)
    if idempotency_key and req_hash:
        await store_idempotency_receipt(
            db,
            school_id=actor.school_id,
            actor_user_id=actor.user_id,
            operation="operations.asset.maintenance_update",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=200,
            response_body=row.model_dump(mode="json"),
        )
    await db.commit()
    return row


@core_router.get("/assets/reports/export.csv")
async def export_assets_report_csv(
    report_type: str = Query(default="register"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "assets.read", "records.export", "setup.manage"
    ),
):
    db, actor = tenant_db
    csv_data = await asset_svc.export_assets_csv(db, actor, report_type)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="assets_{report_type}.csv"'},
    )


# --- Transport ---


@transport_router.get("/transport/fee-rules", response_model=list[s.TransportFeeRuleOptionOut])
async def list_transport_fee_rules(
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "setup.manage", "students.manage", "fees.collect"
    ),
):
    return await transport_svc.list_transport_fee_rules(*tenant_db)


@transport_router.post("/transport/routes", response_model=s.TransportRouteOut)
async def create_transport_route(
    body: s.TransportRouteCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await transport_svc.create_transport_route(db, actor, body)
    await db.commit()
    return row


@transport_router.get("/transport/routes", response_model=list[s.TransportRouteOut])
async def list_transport_routes(
    status: str = Query(default="active"),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.read", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await transport_svc.list_transport_routes(db, actor, status_filter=status)


@transport_router.patch("/transport/routes/{route_id}", response_model=s.TransportRouteOut)
async def update_transport_route(
    route_id: uuid.UUID,
    body: s.TransportRouteUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await transport_svc.update_transport_route(db, actor, route_id, body)
    await db.commit()
    return row


@transport_router.patch("/transport/routes/{route_id}/status", response_model=s.TransportRouteOut)
async def update_transport_route_status(
    route_id: uuid.UUID,
    body: s.TransportRouteStatusUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await transport_svc.update_transport_route_status(db, actor, route_id, body)
    await db.commit()
    return row


@transport_router.get("/transport/routes/{route_id}/riders", response_model=list[s.TransportRiderOut])
async def list_transport_route_riders(
    route_id: uuid.UUID,
    include_history: bool = Query(default=False),
    q: str = Query(default=""),
    stop: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=300),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.read", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await transport_svc.list_route_riders(
        db, actor, route_id, include_history=include_history, q=q, stop=stop, limit=limit, offset=offset
    )


@transport_router.get("/transport/routes/{route_id}/print", response_model=s.TransportRoutePrintOut)
async def get_transport_route_print_data(
    route_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.read", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await transport_svc.get_transport_route_print_data(db, actor, route_id)


@transport_router.post("/transport/riders", response_model=s.TransportRiderOut)
async def assign_transport_rider(
    body: s.TransportRiderCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await transport_svc.assign_transport_rider(db, actor, body)
    await db.commit()
    return row


@transport_router.patch("/transport/riders/{rider_id}/stop", response_model=s.TransportRiderOut)
async def update_transport_rider_stop(
    rider_id: uuid.UUID,
    body: s.TransportRiderStopUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await transport_svc.update_rider_stop(db, actor, rider_id, body)
    await db.commit()
    return row


@transport_router.post("/transport/riders/{rider_id}/transfer", response_model=s.TransportRiderOut)
async def transfer_transport_rider(
    rider_id: uuid.UUID,
    body: s.TransportRiderTransferRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await transport_svc.transfer_transport_rider(db, actor, rider_id, body)
    await db.commit()
    return row


@transport_router.post("/transport/riders/{rider_id}/end", response_model=s.TransportRiderOut)
async def end_transport_rider(
    rider_id: uuid.UUID,
    body: s.TransportRiderEndRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await transport_svc.end_transport_rider(db, actor, rider_id, body)
    await db.commit()
    return row


@transport_router.post("/transport/riders/{rider_id}/cancel", response_model=s.TransportRiderOut)
async def cancel_scheduled_transport_rider(
    rider_id: uuid.UUID,
    body: s.TransportRiderEndRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    row = await transport_svc.cancel_scheduled_rider(db, actor, rider_id, body)
    await db.commit()
    return row


@transport_router.get("/transport/routes/{route_id}/delay-alerts", response_model=list[s.TransportDelayAlertOut])
async def list_transport_delay_alerts(
    route_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.read", "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    return await transport_svc.list_transport_delay_alerts(db, actor, route_id)


@transport_router.post("/transport/routes/{route_id}/delay-alert", response_model=s.TransportDelayAlertOut)
async def send_transport_delay_alert(
    route_id: uuid.UUID,
    body: s.TransportDelayAlertRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = require_any_permission(
        "students.manage", "setup.manage"
    ),
):
    db, actor = tenant_db
    out = await transport_svc.send_transport_delay_alert(db, actor, route_id, body)
    await db.commit()
    return out


@transport_router.get(
    "/transport/family/children/{student_id}",
    response_model=s.FamilyChildTransportOut | None,
)
async def get_family_child_transport(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await transport_svc.get_family_child_transport(db, actor, student_id)


# --- Authorised Pickup & Visitors ---


@core_router.get("/pickup/grants", response_model=list[s.PickupGrantOut])
async def list_pickup_grants(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    return await service.list_pickup_grants(*tenant_db)


@core_router.post("/pickup/grants", response_model=s.PickupGrantOut)
async def create_pickup_grant(
    body: s.PickupGrantCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.create_pickup_grant(db, actor, body)
    await db.commit()
    return row


@core_router.post("/pickup/grants/{grant_id}/handover", response_model=s.PickupHandoverOut)
async def record_pickup_handover(
    grant_id: uuid.UUID,
    body: s.PickupHandoverRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.record_pickup_handover(db, actor, grant_id, body)
    await db.commit()
    return row


@core_router.post("/visitors/check-in", response_model=s.VisitorLogOut)
async def check_in_visitor(
    body: s.VisitorCheckInRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.check_in_visitor(db, actor, body)
    await db.commit()
    return row


@core_router.post("/visitors/{visitor_id}/check-out", response_model=s.VisitorLogOut)
async def check_out_visitor(
    visitor_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.check_out_visitor(db, actor, visitor_id)
    await db.commit()
    return row


@core_router.get("/visitors", response_model=list[s.VisitorLogOut])
async def list_visitors(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_visitors(db, actor.school_id)


router.include_router(library_router)
router.include_router(transport_router)
router.include_router(core_router)
