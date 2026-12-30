from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.approvals.decisions import decide_record
from app.modules.approvals.service import ask_approval
from app.modules.notifications.messages import send_notice
from app.modules.operations import schemas as s
from app.modules.operations.models import (
    StockAdjustment,
    StockItem,
    StockMovement,
    StockRoomAllocation,
    SupplyFulfilment,
    SupplyRequest,
    SupplyRequestItem,
)
from app.modules.operations.service import (
    allowed_campuses_for_ops,
    apply_finance_link,
    is_school_owner,
    next_ops_code,
    require_ops_campus,
    school_local_today,
    user_holds_system_role,
    user_names_map,
)
from app.modules.staff.models import StaffProfile
from app.modules.tenancy.models import Campus, Membership
from app.modules.timetable.models import SchoolRoom


async def _validate_room_in_scope(
    db: AsyncSession, actor: TenantContext, room_id: uuid.UUID, *perms: str
) -> SchoolRoom:
    room = await db.scalar(
        select(SchoolRoom).where(SchoolRoom.school_id == actor.school_id, SchoolRoom.id == room_id)
    )
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found in this school")
    campuses = await allowed_campuses_for_ops(db, actor, *perms)
    if campuses is not None and not campuses:
        raise HTTPException(status_code=403, detail="You do not have access to any campus")
    if campuses is not None and room.campus_id and room.campus_id not in campuses:
        raise HTTPException(403, "Room belongs to another campus")
    return room


async def _check_item(db, actor, item, *permissions, room=None):
    if item is None:
        raise HTTPException(404, "Stock item not found")
    await require_ops_campus(db, actor, item.campus_id, *permissions, "setup.manage")
    if room and item.campus_id and room.campus_id and item.campus_id != room.campus_id:
        raise HTTPException(422, "Room and stock item must belong to the same campus")


def _stock_status(total_qty: Decimal, min_level: Decimal) -> str:
    if total_qty <= Decimal("0"):
        return "out_of_stock"
    if min_level > Decimal("0") and total_qty <= min_level:
        return "low_stock"
    return "normal"


async def _maybe_notify_low_stock(
    db: AsyncSession, actor: TenantContext, item: StockItem, prev_qty: Decimal
) -> None:
    prev_st = _stock_status(prev_qty, item.min_stock_level)
    new_st = _stock_status(item.total_quantity, item.min_stock_level)
    if new_st in ("low_stock", "out_of_stock") and prev_st == "normal":
        await send_notice(
            db,
            actor.school_id,
            ("stock_item", item.id),
            f"Low Stock Alert: {item.name}",
            staff=[actor.membership_id],
            staff_body=(
                f"{item.name} ({item.item_code or 'No code'}) is now {new_st.replace('_', ' ')} "
                f"with {item.total_quantity} {item.unit} remaining (minimum: {item.min_stock_level})."
            ),
        )


def _visible_rooms(sid, campuses, *columns):
    if campuses is None:
        return True
    forbidden = select(SchoolRoom.id).where(
        SchoolRoom.school_id == sid, SchoolRoom.campus_id.is_not(None),
        SchoolRoom.campus_id.not_in(campuses))
    return and_(*(or_(col.is_(None), col.not_in(forbidden)) for col in columns))


async def get_stock_dashboard(db: AsyncSession, actor: TenantContext) -> s.StockDashboardOut:
    school_id = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.read", "inventory.manage", "setup.manage")
    item_stmt = select(StockItem).where(StockItem.school_id == school_id, StockItem.status == "active")
    if campuses is not None:
        if campuses:
            item_stmt = item_stmt.where(or_(StockItem.campus_id.is_(None), StockItem.campus_id.in_(campuses)))
        else:
            item_stmt = item_stmt.where(StockItem.campus_id.is_(None))
    visible_ids = item_stmt.with_only_columns(StockItem.id)
    items = await _hydrate_stock_items(db, actor, list(await db.scalars(item_stmt)))
    low_cnt = sum(1 for it in items if _stock_status(it.total_quantity, it.min_stock_level) == "low_stock")
    out_cnt = sum(1 for it in items if _stock_status(it.total_quantity, it.min_stock_level) == "out_of_stock")

    cutoff = datetime.now(UTC) - timedelta(days=30)
    mov_counts = (
        await db.execute(
            select(StockMovement.movement_type, func.count(StockMovement.id))
            .where(StockMovement.school_id == school_id, StockMovement.created_at >= cutoff,
                   StockMovement.item_id.in_(visible_ids),
                   _visible_rooms(school_id, campuses, StockMovement.from_room_id, StockMovement.to_room_id))
            .group_by(StockMovement.movement_type)
        )
    ).all()
    by_mov = {m: int(c) for m, c in mov_counts}

    pending_adj = int(
        await db.scalar(
            select(func.count(StockAdjustment.id)).where(
                StockAdjustment.school_id == school_id, StockAdjustment.status == "pending",
                StockAdjustment.item_id.in_(visible_ids), _visible_rooms(school_id, campuses, StockAdjustment.room_id)
            )
        )
        or 0
    )
    pending_req = int(
        await db.scalar(
            select(func.count(SupplyRequest.id)).where(
                SupplyRequest.school_id == school_id,
                True if campuses is None else or_(SupplyRequest.campus_id.is_(None), SupplyRequest.campus_id.in_(campuses)),
                SupplyRequest.status.in_(["submitted", "approved", "partially_issued"]),
            )
        )
        or 0
    )
    return s.StockDashboardOut(
        total_items=len(items),
        low_stock_items=low_cnt,
        out_of_stock_items=out_cnt,
        recent_receipts_count=by_mov.get("stock_in", 0) + by_mov.get("opening_balance", 0),
        recent_consumption_count=by_mov.get("consumption", 0) + by_mov.get("stock_out", 0),
        recent_transfers_count=by_mov.get("transfer", 0),
        pending_adjustments_count=pending_adj,
        pending_supply_requests_count=pending_req,
    )


async def _hydrate_stock_items(
    db: AsyncSession, actor: TenantContext, items: list[StockItem]
) -> list[s.StockItemOut]:
    school_id = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.read", "inventory.manage", "setup.manage")
    if not items:
        return []
    item_ids = {it.id for it in items}
    alloc_rows = (
        await db.execute(
            select(
                StockRoomAllocation,
                SchoolRoom.name, SchoolRoom.campus_id, Campus.name,
            )
            .join(
                SchoolRoom,
                and_(SchoolRoom.school_id == StockRoomAllocation.school_id, SchoolRoom.id == StockRoomAllocation.room_id),
            )
            .outerjoin(Campus, and_(Campus.id == SchoolRoom.campus_id, Campus.school_id == school_id))
            .where(StockRoomAllocation.school_id == school_id, StockRoomAllocation.item_id.in_(item_ids))
            .order_by(SchoolRoom.name.asc())
        )
    ).all()
    by_item: dict[uuid.UUID, list[s.StockRoomBalanceOut]] = {}
    totals = {it.id: it.total_quantity for it in items}
    for alloc, rname, cid, campus_name in alloc_rows:
        if campuses is not None and cid is not None and cid not in campuses:
            totals[alloc.item_id] -= alloc.quantity
            continue
        room_min = alloc.min_stock_level
        is_low = room_min is not None and alloc.quantity <= room_min
        by_item.setdefault(alloc.item_id, []).append(
            s.StockRoomBalanceOut(
                room_id=alloc.room_id,
                room_name=rname,
                campus_id=cid,
                campus_name=campus_name or "",
                quantity=alloc.quantity,
                min_stock_level=room_min,
                is_low_stock=is_low,
            )
        )

    return [
        s.StockItemOut(
            id=it.id,
            item_code=it.item_code,
            category=it.category,
            name=it.name,
            unit=it.unit,
            description=it.description,
            total_quantity=totals[it.id],
            min_stock_level=it.min_stock_level,
            unit_cost_paisa=it.unit_cost_paisa,
            campus_id=it.campus_id,
            status=it.status,
            stock_status=_stock_status(totals[it.id], it.min_stock_level),
            room_balances=by_item.get(it.id, []),
        )
        for it in items
    ]


async def create_stock_item(
    db: AsyncSession, actor: TenantContext, body: s.StockItemCreate
) -> s.StockItemOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    room = await _validate_room_in_scope(db, actor, body.room_id, "inventory.manage", "setup.manage")
    code = body.item_code.strip() if body.item_code and body.item_code.strip() else await next_ops_code(db, sid, "STK")

    if room.campus_id and body.campus_id and room.campus_id != body.campus_id:
        raise HTTPException(422, "Room and stock item must belong to the same campus")
    campus = await require_ops_campus(db, actor, body.campus_id or room.campus_id,
                                      "inventory.manage", "setup.manage", creating=True)
    item = StockItem(
        school_id=sid,
        item_code=code,
        category=body.category.strip(),
        name=body.name.strip(),
        unit=body.unit,
        description=body.description.strip() if body.description else None,
        total_quantity=body.initial_quantity,
        min_stock_level=body.min_stock_level,
        unit_cost_paisa=body.unit_cost_paisa,
        campus_id=campus,
        status="active",
    )
    try:
        async with db.begin_nested():
            db.add(item)
            await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail=f"Item code '{code}' already exists in this school") from exc

    db.add(
        StockRoomAllocation(
            school_id=sid,
            item_id=item.id,
            room_id=room.id,
            quantity=body.initial_quantity,
        )
    )
    if body.initial_quantity > Decimal("0"):
        ref = await next_ops_code(db, sid, f"MOV-{date.today().year}", pad=6)
        db.add(
            StockMovement(
                school_id=sid,
                reference_no=ref,
                item_id=item.id,
                movement_type="opening_balance",
                to_room_id=room.id,
                quantity=body.initial_quantity,
                previous_balance=Decimal("0"),
                new_balance=body.initial_quantity,
                transaction_date=await school_local_today(db, sid),
                source_type="opening_balance",
                unit_cost_paisa=body.unit_cost_paisa,
                performed_by_user_id=actor.user_id,
                reason="Initial opening stock balance",
            )
        )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.item_created",
        target_type="stock_item",
        target_id=str(item.id),
        metadata={"item_code": code, "name": item.name, "initial_quantity": str(body.initial_quantity)},
    )
    return (await _hydrate_stock_items(db, actor, [item]))[0]


async def update_stock_item(
    db: AsyncSession, actor: TenantContext, item_id: uuid.UUID, body: s.StockItemUpdate
) -> s.StockItemOut:
    await writable(db, actor.school_id)
    item = await db.scalar(
        select(StockItem).where(StockItem.school_id == actor.school_id, StockItem.id == item_id)
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Stock item not found")
    await _check_item(db, actor, item, "inventory.manage")
    for field, val in body.model_dump(exclude_unset=True).items():
        setattr(item, field, val.strip() if isinstance(val, str) else val)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.item_updated",
        target_type="stock_item",
        target_id=str(item.id),
        metadata={"status": item.status},
    )
    return (await _hydrate_stock_items(db, actor, [item]))[0]


async def list_stock_items(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    category: str = "",
    stock_status: str = "all",
    status_filter: str = "active",
    limit: int = 100,
    offset: int = 0,
) -> list[s.StockItemOut]:
    school_id = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.read", "inventory.manage", "setup.manage")
    stmt = select(StockItem).where(StockItem.school_id == school_id)
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(StockItem.campus_id.is_(None), StockItem.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(StockItem.campus_id.is_(None))
    if status_filter and status_filter != "all":
        stmt = stmt.where(StockItem.status == status_filter)
    if category.strip():
        stmt = stmt.where(StockItem.category == category.strip())
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(StockItem.name.ilike(pat), StockItem.item_code.ilike(pat)))
    stmt = stmt.order_by(StockItem.name.asc()).limit(min(limit, 300)).offset(max(offset, 0))
    items = list(await db.scalars(stmt))
    hydrated = await _hydrate_stock_items(db, actor, items)
    if stock_status and stock_status != "all":
        hydrated = [h for h in hydrated if h.stock_status == stock_status]
    return hydrated


async def list_supply_catalogue(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    limit: int = 100,
) -> list[s.SupplyCatalogueItemOut]:
    """Minimal item catalogue for supply requesters without exposing balances, rooms, or costs."""
    stmt = select(StockItem).where(StockItem.school_id == actor.school_id, StockItem.status == "active")
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.request", "inventory.read", "setup.manage")
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(StockItem.campus_id.is_(None), StockItem.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(StockItem.campus_id.is_(None))
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(StockItem.name.ilike(pat), StockItem.item_code.ilike(pat)))
    rows = list(await db.scalars(stmt.order_by(StockItem.name.asc()).limit(min(limit, 300))))
    return [
        s.SupplyCatalogueItemOut(
            id=it.id,
            item_code=it.item_code,
            name=it.name,
            category=it.category,
            unit=it.unit,
        )
        for it in rows
    ]


async def receive_stock(
    db: AsyncSession, actor: TenantContext, body: s.StockInRequest
) -> s.StockMovementOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    room = await _validate_room_in_scope(
        db, actor, body.room_id, "inventory.receive", "inventory.manage", "setup.manage"
    )
    item = await db.scalar(
        select(StockItem).where(StockItem.school_id == sid, StockItem.id == body.item_id).with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Stock item not found")
    await _check_item(db, actor, item, "inventory.receive", "inventory.manage", room=room)
    if item.status != "active":
        raise HTTPException(status_code=409, detail="Cannot restock an archived item")

    alloc = await db.scalar(
        select(StockRoomAllocation)
        .where(
            StockRoomAllocation.school_id == sid,
            StockRoomAllocation.item_id == item.id,
            StockRoomAllocation.room_id == room.id,
        )
        .with_for_update()
    )
    if alloc is None:
        alloc = StockRoomAllocation(school_id=sid, item_id=item.id, room_id=room.id, quantity=Decimal("0"))
        db.add(alloc)

    prev_total = item.total_quantity
    alloc.quantity += body.quantity
    item.total_quantity += body.quantity
    if body.unit_cost_paisa is not None:
        item.unit_cost_paisa = body.unit_cost_paisa

    cb_entry_id: uuid.UUID | None = None
    pay_status = "not_required"
    if body.source_type == "purchase":
        expected_total = (
            int((Decimal(body.unit_cost_paisa) * body.quantity).to_integral_value())
            if body.unit_cost_paisa is not None
            else None
        )
        cb_entry_id, pay_status = await apply_finance_link(
            db,
            actor,
            body.finance,
            entry_type="expense",
            category="inventory_purchase",
            default_description=f"Stock purchase: {item.name} ({body.quantity} {item.unit})",
            campus_id=item.campus_id,
            expected_amount_paisa=expected_total,
        )

    tx_date = body.transaction_date or await school_local_today(db, sid)
    ref = body.reference_no.strip() if body.reference_no and body.reference_no.strip() else await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
    mov_type = "opening_balance" if body.source_type == "opening_balance" else "stock_in"
    mov = StockMovement(
        school_id=sid,
        reference_no=ref,
        item_id=item.id,
        movement_type=mov_type,
        to_room_id=room.id,
        quantity=body.quantity,
        previous_balance=prev_total,
        new_balance=item.total_quantity,
        transaction_date=tx_date,
        source_type=body.source_type,
        supplier=body.supplier.strip() if body.supplier else None,
        unit_cost_paisa=body.unit_cost_paisa,
        performed_by_user_id=actor.user_id,
        cashbook_entry_id=cb_entry_id,
        payment_status=pay_status,
        reason=body.notes.strip(),
    )
    db.add(mov)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.received",
        target_type="stock_movement",
        target_id=str(mov.id),
        metadata={"item_id": str(item.id), "quantity": str(body.quantity), "source_type": body.source_type},
    )
    return (await _hydrate_movements(db, sid, [mov]))[0]


async def issue_stock_out(
    db: AsyncSession, actor: TenantContext, body: s.StockOutRequest, *, reviewed=False
) -> s.StockMovementOut | s.PendingWriteOff:
    await writable(db, actor.school_id)
    sid = actor.school_id
    room = await _validate_room_in_scope(
        db, actor, body.room_id, "inventory.issue", "inventory.manage", "setup.manage"
    )
    if body.recipient_staff_id is not None:
        stf = await db.scalar(
            select(StaffProfile).where(
                StaffProfile.school_id == sid, StaffProfile.id == body.recipient_staff_id
            )
        )
        if stf is None:
            raise HTTPException(status_code=404, detail="Recipient staff member not found in this school")
        await require_ops_campus(db, actor, stf.campus_id, "inventory.issue", "inventory.manage", "setup.manage")

    item = await db.scalar(
        select(StockItem).where(StockItem.school_id == sid, StockItem.id == body.item_id).with_for_update()
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Stock item not found")
    await _check_item(db, actor, item, "inventory.issue", "inventory.manage", room=room)
    alloc = await db.scalar(
        select(StockRoomAllocation)
        .where(
            StockRoomAllocation.school_id == sid,
            StockRoomAllocation.item_id == item.id,
            StockRoomAllocation.room_id == room.id,
        )
        .with_for_update()
    )
    if alloc is None or alloc.quantity < body.quantity:
        raise HTTPException(status_code=409, detail="Insufficient stock in selected room")

    if body.reason_type in ("damage", "loss", "disposal"):
        can_approve = await has_permission(db, actor, "inventory.approve") or await has_permission(
            db, actor, "setup.manage"
        )
        if not reviewed:
            approval = await ask_approval(db, actor, "stock_writeoff", "stock_writeoff", item.id, payload={
                "body": body.model_dump(mode="json"), "campus": str(item.campus_id) if item.campus_id else None,
                "title": f"Stock {body.reason_type}: {item.name}",
                "facts": [["Room", room.name], ["Quantity", f"{body.quantity} {item.unit}"], ["Reason", body.notes]],
            })
            if approval:
                return s.PendingWriteOff()
        if not can_approve:
            raise HTTPException(
                status_code=403,
                detail="Losses, damage, and disposals require inventory.approve permission or an Adjustment request",
            )

    prev_total = item.total_quantity
    alloc.quantity -= body.quantity
    item.total_quantity -= body.quantity

    mov_type_map = {
        "consumption": "consumption",
        "issued_classroom": "stock_out",
        "issued_staff": "stock_out",
        "damage": "damage",
        "loss": "loss",
        "disposal": "stock_out",
    }
    tx_date = body.transaction_date or await school_local_today(db, sid)
    ref = await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
    mov = StockMovement(
        school_id=sid,
        reference_no=ref,
        item_id=item.id,
        movement_type=mov_type_map[body.reason_type],
        from_room_id=room.id,
        quantity=body.quantity,
        previous_balance=prev_total,
        new_balance=item.total_quantity,
        transaction_date=tx_date,
        source_type=body.reason_type,
        recipient_staff_id=body.recipient_staff_id,
        department_or_class=body.department_or_class.strip() if body.department_or_class else None,
        performed_by_user_id=actor.user_id,
        reason=body.notes.strip(),
    )
    db.add(mov)
    await db.flush()
    await _maybe_notify_low_stock(db, actor, item, prev_total)
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.issued_out",
        target_type="stock_movement",
        target_id=str(mov.id),
        metadata={"item_id": str(item.id), "quantity": str(body.quantity), "reason_type": body.reason_type},
    )
    return (await _hydrate_movements(db, sid, [mov]))[0]


async def transfer_stock_between_rooms(
    db: AsyncSession, actor: TenantContext, body: s.StockTransferRequest
) -> s.StockMovementOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    if body.from_room_id == body.to_room_id:
        raise HTTPException(status_code=422, detail="Source and destination rooms must differ")

    item = await db.scalar(select(StockItem).where(
        StockItem.school_id == sid, StockItem.id == body.item_id).with_for_update())
    for room_id in (body.from_room_id, body.to_room_id):
        room = await _validate_room_in_scope(
            db, actor, room_id, "inventory.transfer", "inventory.manage", "setup.manage"
        )
        await _check_item(db, actor, item, "inventory.transfer", "inventory.manage", room=room)

    # Lock room allocations in deterministic order to avoid deadlocks.
    first_rid, second_rid = sorted([body.from_room_id, body.to_room_id], key=str)
    allocs = list(
        await db.scalars(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == body.item_id,
                StockRoomAllocation.room_id.in_([first_rid, second_rid]),
            )
            .order_by(StockRoomAllocation.room_id.asc())
            .with_for_update()
        )
    )
    by_room = {a.room_id: a for a in allocs}
    from_alloc = by_room.get(body.from_room_id)
    if from_alloc is None or from_alloc.quantity < body.quantity:
        raise HTTPException(status_code=409, detail="Insufficient stock in source room")

    to_alloc = by_room.get(body.to_room_id)
    if to_alloc is None:
        to_alloc = StockRoomAllocation(
            school_id=sid, item_id=body.item_id, room_id=body.to_room_id, quantity=Decimal("0")
        )
        db.add(to_alloc)

    prev_src = from_alloc.quantity
    from_alloc.quantity -= body.quantity
    to_alloc.quantity += body.quantity

    tx_date = body.transaction_date or await school_local_today(db, sid)
    ref = await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
    mov = StockMovement(
        school_id=sid,
        reference_no=ref,
        item_id=body.item_id,
        movement_type="transfer",
        from_room_id=body.from_room_id,
        to_room_id=body.to_room_id,
        quantity=body.quantity,
        previous_balance=prev_src,
        new_balance=from_alloc.quantity,
        transaction_date=tx_date,
        performed_by_user_id=actor.user_id,
        reason=body.reason.strip(),
    )
    db.add(mov)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.transferred",
        target_type="stock_movement",
        target_id=str(mov.id),
        metadata={"item_id": str(body.item_id), "quantity": str(body.quantity)},
    )
    return (await _hydrate_movements(db, sid, [mov]))[0]


async def create_stock_adjustment(
    db: AsyncSession, actor: TenantContext, body: s.StockAdjustmentCreate
) -> s.StockAdjustmentOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    room = await _validate_room_in_scope(
        db, actor, body.room_id, "inventory.adjust", "inventory.manage", "setup.manage"
    )
    item = await db.scalar(select(StockItem).where(StockItem.school_id == sid, StockItem.id == body.item_id))
    if item is None:
        raise HTTPException(status_code=404, detail="Stock item not found")
    await _check_item(db, actor, item, "inventory.adjust", "inventory.manage", room=room)
    alloc = await db.scalar(
        select(StockRoomAllocation).where(
            StockRoomAllocation.school_id == sid,
            StockRoomAllocation.item_id == item.id,
            StockRoomAllocation.room_id == body.room_id,
        )
    )
    recorded = alloc.quantity if alloc else Decimal("0")
    diff = body.counted_qty - recorded
    adj = StockAdjustment(
        school_id=sid,
        item_id=item.id,
        room_id=body.room_id,
        recorded_qty=recorded,
        counted_qty=body.counted_qty,
        difference_qty=diff,
        reason=body.reason.strip(),
        remarks=body.remarks.strip() if body.remarks else None,
        status="pending",
        requested_by_user_id=actor.user_id,
    )
    db.add(adj)
    await db.flush()
    await ask_approval(db, actor, "inventory", "stock_adjustment", adj.id)
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.adjustment_requested",
        target_type="stock_adjustment",
        target_id=str(adj.id),
        metadata={"difference_qty": str(diff), "reason": adj.reason},
    )
    return (await _hydrate_adjustments(db, sid, [adj]))[0]


async def decide_stock_adjustment(
    db: AsyncSession,
    actor: TenantContext,
    adjustment_id: uuid.UUID,
    body: s.StockAdjustmentDecide,
    *,
    _from_central_approval: bool = False,
) -> s.StockAdjustmentOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    adj = await db.scalar(
        select(StockAdjustment)
        .where(StockAdjustment.school_id == sid, StockAdjustment.id == adjustment_id)
        .with_for_update()
    )
    if adj is None:
        raise HTTPException(status_code=404, detail="Stock adjustment not found")
    if adj.status != "pending" or adj.applied_movement_id is not None:
        raise HTTPException(status_code=409, detail=f"Stock adjustment is already {adj.status}")

    target = await db.scalar(select(StockItem).where(StockItem.school_id == sid, StockItem.id == adj.item_id))
    await _check_item(db, actor, target, "inventory.approve")
    await _validate_room_in_scope(db, actor, adj.room_id, "inventory.approve", "setup.manage")
    actor_is_owner = await is_school_owner(db, actor)
    if adj.requested_by_user_id == actor.user_id and not actor_is_owner:
        raise HTTPException(status_code=403, detail="Cannot self-approve your own stock adjustment")
    if (
        adj.requested_by_user_id is not None
        and await user_holds_system_role(db, sid, adj.requested_by_user_id, "principal")
        and not actor_is_owner
    ):
        raise HTTPException(status_code=403, detail="Principal stock adjustments must be reviewed by the school owner")

    if not _from_central_approval:
        handled = await decide_record(
            db, actor, "stock_adjustment", adjustment_id, body.decision == "approved", body.decision_note
        )
        if handled:
            await db.refresh(adj)
            return (await _hydrate_adjustments(db, sid, [adj]))[0]

    now = datetime.now(UTC)
    adj.status = body.decision
    adj.decided_by_user_id = actor.user_id
    adj.decided_at = now
    adj.decision_note = body.decision_note.strip()

    if body.decision == "approved":
        item = await db.scalar(
            select(StockItem).where(StockItem.school_id == sid, StockItem.id == adj.item_id).with_for_update()
        )
        if item is None:
            raise HTTPException(status_code=404, detail="Stock item not found")
        alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == adj.item_id,
                StockRoomAllocation.room_id == adj.room_id,
            )
            .with_for_update()
        )
        current_qty = alloc.quantity if alloc else Decimal("0")
        if current_qty != adj.recorded_qty:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Room stock changed since this adjustment was submitted "
                    f"(recorded {adj.recorded_qty}, current {current_qty}). "
                    f"Reject this request and submit a new physical count."
                ),
            )
        if alloc is None:
            alloc = StockRoomAllocation(
                school_id=sid, item_id=adj.item_id, room_id=adj.room_id, quantity=Decimal("0")
            )
            db.add(alloc)
        delta = adj.counted_qty - alloc.quantity
        new_total = item.total_quantity + delta
        if new_total < Decimal("0") or adj.counted_qty < Decimal("0"):
            raise HTTPException(status_code=409, detail="Adjustment would cause negative inventory balance")

        prev_total = item.total_quantity
        alloc.quantity = adj.counted_qty
        item.total_quantity = new_total
        tx_date = await school_local_today(db, sid)
        ref = await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
        mov = StockMovement(
            school_id=sid,
            reference_no=ref,
            item_id=item.id,
            movement_type="adjustment",
            from_room_id=adj.room_id if delta < 0 else None,
            to_room_id=adj.room_id if delta >= 0 else None,
            quantity=abs(delta),
            previous_balance=prev_total,
            new_balance=item.total_quantity,
            transaction_date=tx_date,
            performed_by_user_id=adj.requested_by_user_id,
            approved_by_user_id=actor.user_id,
            reason=f"Adjustment approved: {adj.reason}",
        )
        db.add(mov)
        await db.flush()
        adj.applied_movement_id = mov.id
        await _maybe_notify_low_stock(db, actor, item, prev_total)

    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.adjustment_decided",
        target_type="stock_adjustment",
        target_id=str(adj.id),
        metadata={"decision": body.decision, "decision_note": adj.decision_note},
    )
    return (await _hydrate_adjustments(db, sid, [adj]))[0]


async def list_stock_adjustments(
    db: AsyncSession, actor: TenantContext, *, status_filter: str = "all"
) -> list[s.StockAdjustmentOut]:
    school_id = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.read", "inventory.adjust", "inventory.approve", "setup.manage")
    stmt = (
        select(StockAdjustment)
        .join(StockItem, and_(StockItem.school_id == StockAdjustment.school_id, StockItem.id == StockAdjustment.item_id))
        .where(StockAdjustment.school_id == school_id, _visible_rooms(school_id, campuses, StockAdjustment.room_id))
    )
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(StockItem.campus_id.is_(None), StockItem.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(StockItem.campus_id.is_(None))
    if status_filter and status_filter != "all":
        stmt = stmt.where(StockAdjustment.status == status_filter)
    rows = list(await db.scalars(stmt.order_by(StockAdjustment.created_at.desc()).limit(200)))
    return await _hydrate_adjustments(db, school_id, rows)


async def _hydrate_adjustments(
    db: AsyncSession, school_id: uuid.UUID, rows: list[StockAdjustment]
) -> list[s.StockAdjustmentOut]:
    if not rows:
        return []
    item_ids = {r.item_id for r in rows}
    room_ids = {r.room_id for r in rows}
    uids = {r.requested_by_user_id for r in rows} | {r.decided_by_user_id for r in rows if r.decided_by_user_id}
    items = {it.id: (it.name, it.unit) for it in await db.scalars(select(StockItem).where(StockItem.school_id == school_id, StockItem.id.in_(item_ids)))}
    rooms = {rm.id: rm.name for rm in await db.scalars(select(SchoolRoom).where(SchoolRoom.school_id == school_id, SchoolRoom.id.in_(room_ids)))}
    names = await user_names_map(db, uids)
    return [
        s.StockAdjustmentOut(
            id=r.id,
            item_id=r.item_id,
            item_name=items.get(r.item_id, ("Item", "pieces"))[0],
            unit=items.get(r.item_id, ("Item", "pieces"))[1],
            room_id=r.room_id,
            room_name=rooms.get(r.room_id, ""),
            recorded_qty=r.recorded_qty,
            counted_qty=r.counted_qty,
            difference_qty=r.difference_qty,
            reason=r.reason,
            remarks=r.remarks,
            status=r.status,
            requested_by_name=names.get(r.requested_by_user_id, "Staff"),
            decided_by_name=names.get(r.decided_by_user_id) if r.decided_by_user_id else None,
            decided_at=r.decided_at,
            decision_note=r.decision_note,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def reverse_stock_movement(
    db: AsyncSession, actor: TenantContext, movement_id: uuid.UUID, reason: str
) -> s.StockMovementOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    mov = await db.scalar(
        select(StockMovement)
        .where(StockMovement.school_id == sid, StockMovement.id == movement_id)
        .with_for_update()
    )
    if mov is None:
        raise HTTPException(status_code=404, detail="Stock movement not found")
    if mov.movement_type in ("reversal", "opening_balance"):
        raise HTTPException(status_code=409, detail="This movement type cannot be reversed")
    already = await db.scalar(
        select(StockMovement.id).where(
            StockMovement.school_id == sid, StockMovement.reversed_movement_id == mov.id
        )
    )
    if already is not None:
        raise HTTPException(status_code=409, detail="Movement has already been reversed")

    item = await db.scalar(
        select(StockItem).where(StockItem.school_id == sid, StockItem.id == mov.item_id).with_for_update()
    )
    assert item is not None
    await _check_item(db, actor, item, "inventory.approve")
    prev_total = item.total_quantity

    for room_id in (mov.from_room_id, mov.to_room_id):
        if room_id:
            await _validate_room_in_scope(db, actor, room_id, "inventory.approve", "setup.manage")
    if mov.payment_status == "pending_approval":
        raise HTTPException(409, "Resolve the pending expense before reversing this receipt")
    if mov.movement_type == "transfer" and mov.from_room_id and mov.to_room_id:
        to_alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == item.id,
                StockRoomAllocation.room_id == mov.to_room_id,
            )
            .with_for_update()
        )
        from_alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == item.id,
                StockRoomAllocation.room_id == mov.from_room_id,
            )
            .with_for_update()
        )
        if to_alloc is None or to_alloc.quantity < mov.quantity:
            raise HTTPException(status_code=409, detail="Insufficient balance in destination room to reverse transfer")
        to_alloc.quantity -= mov.quantity
        assert from_alloc is not None
        from_alloc.quantity += mov.quantity
    elif mov.movement_type == "stock_in" and mov.to_room_id:
        alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == item.id,
                StockRoomAllocation.room_id == mov.to_room_id,
            )
            .with_for_update()
        )
        if alloc is None or alloc.quantity < mov.quantity or item.total_quantity < mov.quantity:
            raise HTTPException(status_code=409, detail="Insufficient stock remaining to reverse receipt")
        alloc.quantity -= mov.quantity
        item.total_quantity -= mov.quantity
    elif mov.movement_type in ("stock_out", "consumption", "damage", "loss") and mov.from_room_id:
        alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == item.id,
                StockRoomAllocation.room_id == mov.from_room_id,
            )
            .with_for_update()
        )
        if alloc is None:
            alloc = StockRoomAllocation(
                school_id=sid, item_id=item.id, room_id=mov.from_room_id, quantity=Decimal("0")
            )
            db.add(alloc)
        alloc.quantity += mov.quantity
        item.total_quantity += mov.quantity
    else:
        raise HTTPException(status_code=409, detail="Movement cannot be reversed automatically")

    if mov.source_type == "supply_request":
        ful = await db.scalar(
            select(SupplyFulfilment)
            .where(SupplyFulfilment.school_id == sid, SupplyFulfilment.movement_id == mov.id)
            .with_for_update()
        )
        if ful is None:
            raise HTTPException(status_code=409, detail="Linked supply fulfilment record not found")
        s_req = await db.scalar(
            select(SupplyRequest)
            .where(SupplyRequest.school_id == sid, SupplyRequest.id == ful.request_id)
            .with_for_update()
        )
        s_item = await db.scalar(
            select(SupplyRequestItem)
            .where(SupplyRequestItem.school_id == sid, SupplyRequestItem.id == ful.request_item_id)
            .with_for_update()
        )
        if s_req is not None and s_item is not None:
            s_item.issued_qty = max(Decimal("0"), s_item.issued_qty - ful.quantity)
            all_lines = list(
                await db.scalars(
                    select(SupplyRequestItem).where(
                        SupplyRequestItem.school_id == sid, SupplyRequestItem.request_id == s_req.id
                    )
                )
            )
            if all(ln.issued_qty <= Decimal("0") for ln in all_lines):
                s_req.status = "approved"
            else:
                s_req.status = "partially_issued"

    tx_date = await school_local_today(db, sid)
    ref = await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
    rev = StockMovement(
        school_id=sid,
        reference_no=ref,
        item_id=item.id,
        movement_type="reversal",
        from_room_id=mov.to_room_id,
        to_room_id=mov.from_room_id,
        quantity=mov.quantity,
        previous_balance=prev_total,
        new_balance=item.total_quantity,
        transaction_date=tx_date,
        performed_by_user_id=actor.user_id,
        approved_by_user_id=actor.user_id,
        reversed_movement_id=mov.id,
        reason=f"Reversal: {reason.strip()}",
    )
    db.add(rev)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.stock.movement_reversed",
        target_type="stock_movement",
        target_id=str(rev.id),
        metadata={"reversed_movement_id": str(mov.id), "reason": reason.strip()},
    )
    return (await _hydrate_movements(db, sid, [rev]))[0]


async def _hydrate_movements(
    db: AsyncSession, school_id: uuid.UUID, rows: list[StockMovement]
) -> list[s.StockMovementOut]:
    if not rows:
        return []
    item_ids = {r.item_id for r in rows}
    room_ids = {r.from_room_id for r in rows if r.from_room_id} | {r.to_room_id for r in rows if r.to_room_id}
    uids = {r.performed_by_user_id for r in rows if r.performed_by_user_id} | {
        r.approved_by_user_id for r in rows if r.approved_by_user_id
    }
    items = {
        it.id: (it.name, it.unit)
        for it in await db.scalars(
            select(StockItem).where(StockItem.school_id == school_id, StockItem.id.in_(item_ids))
        )
    }
    rooms = (
        {
            rm.id: rm.name
            for rm in await db.scalars(
                select(SchoolRoom).where(SchoolRoom.school_id == school_id, SchoolRoom.id.in_(room_ids))
            )
        }
        if room_ids
        else {}
    )
    names = await user_names_map(db, uids)
    return [
        s.StockMovementOut(
            id=r.id,
            reference_no=r.reference_no,
            item_id=r.item_id,
            item_name=items.get(r.item_id, ("Item", "pieces"))[0],
            unit=items.get(r.item_id, ("Item", "pieces"))[1],
            movement_type=r.movement_type,
            from_room_id=r.from_room_id,
            from_room_name=rooms.get(r.from_room_id, "") if r.from_room_id else "",
            to_room_id=r.to_room_id,
            to_room_name=rooms.get(r.to_room_id, "") if r.to_room_id else "",
            quantity=r.quantity,
            previous_balance=r.previous_balance,
            new_balance=r.new_balance,
            transaction_date=r.transaction_date,
            source_type=r.source_type,
            supplier=r.supplier,
            unit_cost_paisa=r.unit_cost_paisa,
            performed_by_name=names.get(r.performed_by_user_id, "Staff") if r.performed_by_user_id else "Staff",
            approved_by_name=names.get(r.approved_by_user_id) if r.approved_by_user_id else None,
            cashbook_entry_id=r.cashbook_entry_id,
            payment_status=r.payment_status,
            reversed_movement_id=r.reversed_movement_id,
            reason=r.reason,
            created_at=r.created_at,
        )
        for r in rows
    ]


async def list_stock_movements(
    db: AsyncSession,
    actor: TenantContext,
    *,
    item_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    movement_type: str = "",
    from_date: date | None = None,
    to_date: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[s.StockMovementOut]:
    school_id = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "inventory.read", "inventory.manage", "setup.manage")
    stmt = (
        select(StockMovement)
        .join(StockItem, and_(StockItem.school_id == StockMovement.school_id, StockItem.id == StockMovement.item_id))
        .where(StockMovement.school_id == school_id,
               _visible_rooms(school_id, campuses, StockMovement.from_room_id, StockMovement.to_room_id))
    )
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(StockItem.campus_id.is_(None), StockItem.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(StockItem.campus_id.is_(None))
    if item_id is not None:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if room_id is not None:
        stmt = stmt.where(
            or_(StockMovement.from_room_id == room_id, StockMovement.to_room_id == room_id)
        )
    if movement_type.strip():
        stmt = stmt.where(StockMovement.movement_type == movement_type.strip())
    if from_date is not None:
        stmt = stmt.where(StockMovement.transaction_date >= from_date)
    if to_date is not None:
        stmt = stmt.where(StockMovement.transaction_date <= to_date)
    rows = list(
        await db.scalars(
            stmt.order_by(StockMovement.created_at.desc()).limit(min(limit, 300)).offset(max(offset, 0))
        )
    )
    return await _hydrate_movements(db, school_id, rows)


# --- Supply Requests ---


async def create_supply_request(
    db: AsyncSession, actor: TenantContext, body: s.SupplyRequestCreate
) -> s.SupplyRequestOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    item_ids = {i.item_id for i in body.items}
    existing = set(
        await db.scalars(
            select(StockItem.id).where(
                StockItem.school_id == sid, StockItem.id.in_(item_ids), StockItem.status == "active"
            )
        )
    )
    if len(existing) != len(item_ids):
        raise HTTPException(status_code=404, detail="One or more requested stock items do not exist or are archived")

    stf_id = await db.scalar(
        select(StaffProfile.id).where(
            StaffProfile.school_id == sid, StaffProfile.membership_id == actor.membership_id
        )
    )
    request_campuses = set(await db.scalars(select(StockItem.campus_id).where(
        StockItem.school_id == sid, StockItem.id.in_(item_ids), StockItem.campus_id.is_not(None))))
    if body.campus_id:
        request_campuses.add(body.campus_id)
    if len(request_campuses) > 1:
        raise HTTPException(422, "Choose items from one campus per request")
    campus = await require_ops_campus(db, actor, next(iter(request_campuses), None),
                                      "inventory.request", "inventory.manage", "setup.manage", creating=True)
    req = SupplyRequest(
        school_id=sid,
        requester_user_id=actor.user_id,
        requester_staff_id=stf_id,
        campus_id=campus,
        department_or_class=body.department_or_class.strip(),
        required_date=body.required_date,
        purpose=body.purpose.strip(),
        remarks=body.remarks.strip() if body.remarks else None,
        status="submitted" if body.submit else "draft",
    )
    db.add(req)
    await db.flush()
    for line in body.items:
        db.add(
            SupplyRequestItem(
                school_id=sid,
                request_id=req.id,
                item_id=line.item_id,
                requested_qty=line.requested_qty,
                issued_qty=Decimal("0"),
            )
        )
    await db.flush()
    if req.status == "submitted":
        await ask_approval(db, actor, "inventory", "supply_request", req.id)
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.supply_request.created",
        target_type="supply_request",
        target_id=str(req.id),
        metadata={"status": req.status, "department_or_class": req.department_or_class},
    )
    return (await _hydrate_supply_requests(db, sid, [req]))[0]


async def review_supply_request(
    db: AsyncSession,
    actor: TenantContext,
    request_id: uuid.UUID,
    body: s.SupplyRequestReviewIn,
    *,
    _from_central_approval: bool = False,
) -> s.SupplyRequestOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    req = await db.scalar(
        select(SupplyRequest)
        .where(SupplyRequest.school_id == sid, SupplyRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Supply request not found")
    await require_ops_campus(db, actor, req.campus_id, "inventory.approve", "setup.manage")
    if req.status != "submitted":
        raise HTTPException(status_code=409, detail=f"Supply request cannot be reviewed in status '{req.status}'")
    actor_is_owner = await is_school_owner(db, actor)
    if req.requester_user_id == actor.user_id and not actor_is_owner:
        raise HTTPException(status_code=403, detail="Cannot self-approve your own supply request")
    if (
        await user_holds_system_role(db, sid, req.requester_user_id, "principal")
        and not actor_is_owner
    ):
        raise HTTPException(status_code=403, detail="Principal supply requests must be reviewed by the school owner")

    if not _from_central_approval:
        handled = await decide_record(
            db, actor, "supply_request", request_id, body.decision == "approved", body.review_note
        )
        if handled:
            await db.refresh(req)
            return (await _hydrate_supply_requests(db, sid, [req]))[0]

    req.status = body.decision
    req.reviewed_by_user_id = actor.user_id
    req.reviewed_at = datetime.now(UTC)
    req.review_note = body.review_note.strip()
    await db.flush()

    req_mid = await db.scalar(
        select(Membership.id).where(
            Membership.school_id == sid,
            Membership.user_id == req.requester_user_id,
            Membership.context_type == "staff",
            Membership.status == "active",
        )
    )
    if req_mid is not None:
        await send_notice(
            db,
            sid,
            ("supply_request", req.id),
            f"Supply Request {body.decision.title()}",
            staff=[req_mid],
            staff_body=f"Your supply request for {req.department_or_class} was {body.decision}: {req.review_note}",
        )
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.supply_request.reviewed",
        target_type="supply_request",
        target_id=str(req.id),
        metadata={"decision": body.decision, "review_note": req.review_note},
    )
    return (await _hydrate_supply_requests(db, sid, [req]))[0]


async def fulfil_supply_request(
    db: AsyncSession, actor: TenantContext, request_id: uuid.UUID, body: s.SupplyRequestFulfilIn
) -> s.SupplyRequestOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    req = await db.scalar(
        select(SupplyRequest)
        .where(SupplyRequest.school_id == sid, SupplyRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Supply request not found")
    await require_ops_campus(db, actor, req.campus_id, "inventory.issue", "inventory.manage", "setup.manage")
    if req.status not in ("approved", "partially_issued"):
        raise HTTPException(
            status_code=409,
            detail=f"Only approved or partially issued supply requests can be fulfilled (current: {req.status})",
        )

    req_items = {
        ri.id: ri
        for ri in await db.scalars(
            select(SupplyRequestItem)
            .where(SupplyRequestItem.school_id == sid, SupplyRequestItem.request_id == req.id)
            .with_for_update()
        )
    }

    tx_date = await school_local_today(db, sid)
    for line in body.items:
        ri = req_items.get(line.request_item_id)
        if ri is None:
            raise HTTPException(status_code=404, detail="Supply request item not found")
        remaining = ri.requested_qty - ri.issued_qty
        if line.quantity > remaining:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot issue {line.quantity}; only {remaining} remaining on request",
            )
        room = await _validate_room_in_scope(
            db, actor, line.room_id, "inventory.issue", "inventory.manage", "setup.manage"
        )
        item = await db.scalar(
            select(StockItem).where(StockItem.school_id == sid, StockItem.id == ri.item_id).with_for_update()
        )
        assert item is not None
        await _check_item(db, actor, item, "inventory.issue", "inventory.manage", room=room)
        alloc = await db.scalar(
            select(StockRoomAllocation)
            .where(
                StockRoomAllocation.school_id == sid,
                StockRoomAllocation.item_id == ri.item_id,
                StockRoomAllocation.room_id == line.room_id,
            )
            .with_for_update()
        )
        if alloc is None or alloc.quantity < line.quantity:
            raise HTTPException(status_code=409, detail=f"Insufficient stock of {item.name} in selected room")

        prev_total = item.total_quantity
        alloc.quantity -= line.quantity
        item.total_quantity -= line.quantity
        ri.issued_qty += line.quantity

        ref = await next_ops_code(db, sid, f"MOV-{tx_date.year}", pad=6)
        mov = StockMovement(
            school_id=sid,
            reference_no=ref,
            item_id=item.id,
            movement_type="stock_out",
            from_room_id=line.room_id,
            quantity=line.quantity,
            previous_balance=prev_total,
            new_balance=item.total_quantity,
            transaction_date=tx_date,
            source_type="supply_request",
            department_or_class=req.department_or_class,
            performed_by_user_id=actor.user_id,
            reason=f"Supply request fulfilment ({req.department_or_class})",
        )
        db.add(mov)
        await db.flush()
        db.add(
            SupplyFulfilment(
                school_id=sid,
                request_id=req.id,
                request_item_id=ri.id,
                room_id=line.room_id,
                quantity=line.quantity,
                issued_by_user_id=actor.user_id,
                movement_id=mov.id,
                notes=body.notes.strip() if body.notes else None,
            )
        )
        await _maybe_notify_low_stock(db, actor, item, prev_total)

    all_done = all(ri.issued_qty >= ri.requested_qty for ri in req_items.values())
    req.status = "issued" if all_done else "partially_issued"
    await db.flush()

    req_mid = await db.scalar(
        select(Membership.id).where(
            Membership.school_id == sid,
            Membership.user_id == req.requester_user_id,
            Membership.context_type == "staff",
            Membership.status == "active",
        )
    )
    if req_mid is not None:
        await send_notice(
            db,
            sid,
            ("supply_request", req.id),
            "Supply Request Fulfilment Update",
            staff=[req_mid],
            staff_body=f"Your supply request for {req.department_or_class} is now {req.status.replace('_', ' ')}.",
        )
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.supply_request.fulfilled",
        target_type="supply_request",
        target_id=str(req.id),
        metadata={"status": req.status},
    )
    return (await _hydrate_supply_requests(db, sid, [req]))[0]


async def list_supply_requests(
    db: AsyncSession, actor: TenantContext, *, status_filter: str = "all"
) -> list[s.SupplyRequestOut]:
    sid = actor.school_id
    can_view_all = any(
        [
            await has_permission(db, actor, "inventory.read"),
            await has_permission(db, actor, "inventory.approve"),
            await has_permission(db, actor, "inventory.issue"),
            await has_permission(db, actor, "setup.manage"),
        ]
    )
    stmt = select(SupplyRequest).where(SupplyRequest.school_id == sid)
    if can_view_all:
        campuses = await allowed_campuses_for_ops(
            db, actor, "inventory.read", "inventory.approve", "inventory.issue", "setup.manage"
        )
        if campuses is not None:
            if campuses:
                stmt = stmt.where(or_(SupplyRequest.campus_id.is_(None), SupplyRequest.campus_id.in_(campuses)))
            else:
                stmt = stmt.where(SupplyRequest.campus_id.is_(None))
    else:
        stmt = stmt.where(SupplyRequest.requester_user_id == actor.user_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(SupplyRequest.status == status_filter)
    rows = list(await db.scalars(stmt.order_by(SupplyRequest.created_at.desc()).limit(200)))
    return await _hydrate_supply_requests(db, sid, rows)


async def _hydrate_supply_requests(
    db: AsyncSession, school_id: uuid.UUID, rows: list[SupplyRequest]
) -> list[s.SupplyRequestOut]:
    if not rows:
        return []
    req_ids = {r.id for r in rows}
    items_rows = list(
        await db.scalars(
            select(SupplyRequestItem).where(
                SupplyRequestItem.school_id == school_id, SupplyRequestItem.request_id.in_(req_ids)
            )
        )
    )
    ful_rows = list(
        await db.scalars(
            select(SupplyFulfilment)
            .where(SupplyFulfilment.school_id == school_id, SupplyFulfilment.request_id.in_(req_ids))
            .order_by(SupplyFulfilment.issued_at.asc())
        )
    )
    stock_ids = {ri.item_id for ri in items_rows}
    room_ids = {f.room_id for f in ful_rows}
    uids = (
        {r.requester_user_id for r in rows}
        | {r.reviewed_by_user_id for r in rows if r.reviewed_by_user_id}
        | {f.issued_by_user_id for f in ful_rows}
    )
    stock_map = (
        {
            st.id: (st.name, st.unit)
            for st in await db.scalars(
                select(StockItem).where(StockItem.school_id == school_id, StockItem.id.in_(stock_ids))
            )
        }
        if stock_ids
        else {}
    )
    room_map = (
        {
            rm.id: rm.name
            for rm in await db.scalars(
                select(SchoolRoom).where(SchoolRoom.school_id == school_id, SchoolRoom.id.in_(room_ids))
            )
        }
        if room_ids
        else {}
    )
    names = await user_names_map(db, uids)

    ri_by_req: dict[uuid.UUID, list[s.SupplyRequestItemOut]] = {}
    ri_item_name: dict[uuid.UUID, str] = {}
    for ri in items_rows:
        iname, unit = stock_map.get(ri.item_id, ("Item", "pieces"))
        ri_item_name[ri.id] = iname
        ri_by_req.setdefault(ri.request_id, []).append(
            s.SupplyRequestItemOut(
                id=ri.id,
                item_id=ri.item_id,
                item_name=iname,
                unit=unit,
                requested_qty=ri.requested_qty,
                issued_qty=ri.issued_qty,
                remaining_qty=ri.requested_qty - ri.issued_qty,
            )
        )

    ful_by_req: dict[uuid.UUID, list[s.SupplyFulfilmentOut]] = {}
    for f in ful_rows:
        ful_by_req.setdefault(f.request_id, []).append(
            s.SupplyFulfilmentOut(
                id=f.id,
                request_item_id=f.request_item_id,
                item_name=ri_item_name.get(f.request_item_id, "Item"),
                room_id=f.room_id,
                room_name=room_map.get(f.room_id, ""),
                quantity=f.quantity,
                issued_by_name=names.get(f.issued_by_user_id, "Staff"),
                notes=f.notes,
                issued_at=f.issued_at,
            )
        )

    return [
        s.SupplyRequestOut(
            id=r.id,
            requester_user_id=r.requester_user_id,
            requester_name=names.get(r.requester_user_id, "Staff"),
            department_or_class=r.department_or_class,
            required_date=r.required_date,
            purpose=r.purpose,
            remarks=r.remarks,
            status=r.status,
            reviewed_by_name=names.get(r.reviewed_by_user_id) if r.reviewed_by_user_id else None,
            reviewed_at=r.reviewed_at,
            review_note=r.review_note,
            created_at=r.created_at,
            items=ri_by_req.get(r.id, []),
            fulfilments=ful_by_req.get(r.id, []),
        )
        for r in rows
    ]


async def export_inventory_csv(db: AsyncSession, actor: TenantContext, report_type: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    if report_type in ("current_stock", "low_stock"):
        items = await list_stock_items(
            db,
            actor,
            stock_status=("low_stock" if report_type == "low_stock" else "all"),
            limit=300,
        )
        w.writerow(["Code", "Item", "Category", "Unit", "Total Qty", "Min Level", "Status"])
        for it in items:
            w.writerow([it.item_code or "", it.name, it.category, it.unit, it.total_quantity, it.min_stock_level, it.stock_status])
    elif report_type == "room_wise":
        items = await list_stock_items(db, actor, limit=300)
        w.writerow(["Item", "Code", "Unit", "Room", "Campus", "Quantity"])
        for it in items:
            for rb in it.room_balances:
                w.writerow([it.name, it.item_code or "", it.unit, rb.room_name, rb.campus_name, rb.quantity])
    elif report_type == "adjustments":
        adjs = await list_stock_adjustments(db, actor)
        w.writerow(["Item", "Room", "Recorded", "Counted", "Difference", "Status", "Reason", "Requested By"])
        for a in adjs:
            w.writerow([a.item_name, a.room_name, a.recorded_qty, a.counted_qty, a.difference_qty, a.status, a.reason, a.requested_by_name])
    else:
        mov_filter = {
            "receipts": "stock_in",
            "consumption": "consumption",
            "transfers": "transfer",
            "damage_losses": "loss",
        }.get(report_type, "")
        movs = await list_stock_movements(db, actor, movement_type=mov_filter, limit=300)
        w.writerow(["Reference", "Date", "Item", "Type", "Quantity", "From Room", "To Room", "Prev Balance", "New Balance", "Reason", "Performed By"])
        for m in movs:
            w.writerow([
                m.reference_no or "", m.transaction_date or m.created_at.date(), m.item_name, m.movement_type,
                m.quantity, m.from_room_name, m.to_room_name, m.previous_balance or "", m.new_balance or "",
                m.reason, m.performed_by_name,
            ])
    return buf.getvalue()
