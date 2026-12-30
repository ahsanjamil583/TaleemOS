from __future__ import annotations

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.operations import schemas as s
from app.modules.operations.models import AssetHistoryLog, AssetMaintenanceLog, SchoolAsset
from app.modules.operations.service import (
    allowed_campuses_for_ops,
    apply_finance_link,
    require_ops_campus,
    next_ops_code,
    school_local_today,
    user_names_map,
)
from app.modules.staff.models import StaffProfile
from app.modules.timetable.models import SchoolRoom


async def _validate_asset_targets(
    db: AsyncSession,
    actor: TenantContext,
    room_id: uuid.UUID | None,
    staff_id: uuid.UUID | None,
    *perms: str,
) -> tuple[uuid.UUID | None, SchoolRoom | None, StaffProfile | None]:
    sid = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, *perms)
    room: SchoolRoom | None = None
    staff: StaffProfile | None = None
    if room_id is not None:
        room = await db.scalar(
            select(SchoolRoom).where(SchoolRoom.school_id == sid, SchoolRoom.id == room_id)
        )
        if room is None:
            raise HTTPException(status_code=404, detail="Room not found in this school")
    if staff_id is not None:
        staff = await db.scalar(
            select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == staff_id)
        )
        if staff is None:
            raise HTTPException(status_code=404, detail="Staff member not found in this school")
        if staff.status != "active":
            raise HTTPException(status_code=409, detail="Cannot assign an asset to an inactive staff member")
        if campuses is not None and staff.campus_id is not None and staff.campus_id not in campuses:
            raise HTTPException(status_code=403, detail="Staff member belongs to another campus")
    if room and campuses is not None and room.campus_id and room.campus_id not in campuses:
        raise HTTPException(403, "Room belongs to another campus")
    resolved_campus = staff.campus_id if staff else None
    if room and room.campus_id:
        if resolved_campus and room.campus_id != resolved_campus:
            raise HTTPException(422, "Staff and room must belong to the same campus")
        resolved_campus = room.campus_id
    return resolved_campus, room, staff


async def get_asset_dashboard(db: AsyncSession, actor: TenantContext) -> s.AssetDashboardOut:
    school_id = actor.school_id
    today = await school_local_today(db, school_id)
    soon = today + timedelta(days=60)
    campuses = await allowed_campuses_for_ops(db, actor, "assets.read", "assets.manage", "setup.manage")
    stmt = select(SchoolAsset).where(SchoolAsset.school_id == school_id)
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(SchoolAsset.campus_id.is_(None), SchoolAsset.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(SchoolAsset.campus_id.is_(None))
    assets = list(await db.scalars(stmt))
    return s.AssetDashboardOut(
        total_assets=len(assets),
        active_assets=sum(1 for a in assets if a.status == "active"),
        assigned_assets=sum(
            1 for a in assets if a.status == "active" and (a.room_id is not None or a.assigned_staff_id is not None)
        ),
        unassigned_assets=sum(
            1 for a in assets if a.status == "active" and a.room_id is None and a.assigned_staff_id is None
        ),
        in_repair_assets=sum(1 for a in assets if a.status == "in_repair"),
        retired_assets=sum(1 for a in assets if a.status in ("retired", "disposed")),
        lost_assets=sum(1 for a in assets if a.status == "lost"),
        upcoming_warranty_expiries=sum(
            1
            for a in assets
            if a.warranty_expiry is not None and today <= a.warranty_expiry <= soon and a.status not in ("retired", "disposed", "lost")
        ),
    )


async def create_asset(
    db: AsyncSession, actor: TenantContext, body: s.SchoolAssetCreate
) -> s.SchoolAssetOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    resolved_campus, _, _ = await _validate_asset_targets(
        db, actor, body.room_id, body.assigned_staff_id, "assets.manage", "setup.manage"
    )
    tag = (
        body.asset_tag.strip()
        if body.asset_tag and body.asset_tag.strip()
        else await next_ops_code(db, sid, "AST")
    )
    if body.campus_id and resolved_campus and body.campus_id != resolved_campus:
        raise HTTPException(422, "Choose a matching asset campus")
    campus_id = await require_ops_campus(db, actor, body.campus_id or resolved_campus,
                                         "assets.manage", "setup.manage", creating=True)

    cb_entry_id, pay_status = await apply_finance_link(
        db,
        actor,
        body.finance,
        entry_type="expense",
        category="asset_purchase",
        default_description=f"Asset purchase: {body.name.strip()} ({tag})",
        campus_id=campus_id,
        expected_amount_paisa=body.purchase_cost_paisa,
    )

    asset = SchoolAsset(
        school_id=sid,
        asset_tag=tag,
        name=body.name.strip(),
        category=body.category.strip(),
        serial_number=body.serial_number.strip() if body.serial_number else None,
        brand=body.brand.strip() if body.brand else None,
        model=body.model.strip() if body.model else None,
        purchase_date=body.purchase_date,
        purchase_cost_paisa=body.purchase_cost_paisa,
        supplier=body.supplier.strip() if body.supplier else None,
        warranty_expiry=body.warranty_expiry,
        campus_id=campus_id,
        room_id=body.room_id,
        assigned_staff_id=body.assigned_staff_id,
        department=body.department.strip() if body.department else None,
        condition=body.condition,
        status="active",
        notes=body.notes.strip() if body.notes else None,
        cashbook_entry_id=cb_entry_id,
        payment_status=pay_status,
    )
    try:
        async with db.begin_nested():
            db.add(asset)
            await db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Asset tag '{tag}' already exists in this school",
        ) from exc

    db.add(
        AssetHistoryLog(
            school_id=sid,
            asset_id=asset.id,
            event_type="registered",
            to_room_id=asset.room_id,
            to_staff_id=asset.assigned_staff_id,
            department=asset.department,
            reason="Asset registered",
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.asset.registered",
        target_type="school_asset",
        target_id=str(asset.id),
        metadata={"asset_tag": tag, "name": asset.name},
    )
    return (await _hydrate_assets(db, sid, [asset]))[0]


async def reassign_asset(
    db: AsyncSession, actor: TenantContext, asset_id: uuid.UUID, body: s.SchoolAssetReassignRequest
) -> s.SchoolAssetOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    asset = await db.scalar(
        select(SchoolAsset)
        .where(SchoolAsset.school_id == sid, SchoolAsset.id == asset_id)
        .with_for_update()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    await require_ops_campus(db, actor, asset.campus_id, "assets.assign", "assets.manage", "setup.manage")

    if body.status is None and asset.status in ("in_repair", "lost", "retired", "disposed"):
        raise HTTPException(
            status_code=409,
            detail=f"Cannot assign an asset while its status is '{asset.status}'",
        )

    prev_room = asset.room_id
    prev_staff = asset.assigned_staff_id

    if body.return_to_store:
        asset.room_id = None
        asset.assigned_staff_id = None
        asset.department = None
        event_type = "returned"
    else:
        resolved_campus, _, _ = await _validate_asset_targets(
            db, actor, body.room_id, body.assigned_staff_id, "assets.assign", "assets.manage", "setup.manage"
        )
        asset.room_id = body.room_id
        asset.assigned_staff_id = body.assigned_staff_id
        asset.department = body.department.strip() if body.department else None
        if resolved_campus is not None:
            asset.campus_id = resolved_campus
        event_type = "reassigned" if (prev_room is not None or prev_staff is not None) else "assigned"

    if body.status is not None and body.status != asset.status:
        raise HTTPException(422, "Use the asset lifecycle or maintenance action to change status")

    db.add(
        AssetHistoryLog(
            school_id=sid,
            asset_id=asset.id,
            event_type=event_type,
            from_room_id=prev_room,
            to_room_id=asset.room_id,
            from_staff_id=prev_staff,
            to_staff_id=asset.assigned_staff_id,
            department=asset.department,
            reason=body.reason.strip(),
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"operations.asset.{event_type}",
        target_type="school_asset",
        target_id=str(asset.id),
        metadata={"reason": body.reason.strip(), "status": asset.status},
    )
    return (await _hydrate_assets(db, sid, [asset]))[0]


async def update_asset_lifecycle(
    db: AsyncSession, actor: TenantContext, asset_id: uuid.UUID, body: s.AssetLifecycleRequest, *, reviewed=False
) -> s.SchoolAssetOut | s.PendingWriteOff:
    await writable(db, actor.school_id)
    sid = actor.school_id
    asset = await db.scalar(
        select(SchoolAsset)
        .where(SchoolAsset.school_id == sid, SchoolAsset.id == asset_id)
        .with_for_update()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    await require_ops_campus(db, actor, asset.campus_id, "assets.retire", "assets.approve", "assets.manage", "setup.manage")

    if asset.status == "disposed":
        raise HTTPException(status_code=409, detail="Disposed assets cannot change status")

    if body.action in ("retire", "dispose", "mark_lost"):
        can_approve = await has_permission(db, actor, "assets.approve") or await has_permission(
            db, actor, "setup.manage"
        )
        if not reviewed:
            from app.modules.approvals.service import ask_approval

            approval = await ask_approval(db, actor, "asset_writeoff", "asset_writeoff", asset.id, payload={
                "body": body.model_dump(mode="json"), "campus": str(asset.campus_id) if asset.campus_id else None,
                "title": f"{body.action.replace('_', ' ').capitalize()}: {asset.name}",
                "previous_status": asset.status,
                "facts": [["Tag", asset.asset_tag], ["Current status", asset.status], ["Reason", body.reason]],
            })
            if approval:
                return s.PendingWriteOff()
        if not can_approve:
            raise HTTPException(
                status_code=403,
                detail="Asset retirement, disposal, and loss write-offs require assets.approve permission",
            )

    prev_status = asset.status
    if body.action == "mark_damaged":
        asset.status = "damaged"
        asset.condition = "damaged"
        event_type = "damaged"
    elif body.action == "mark_lost":
        asset.status = "lost"
        event_type = "lost"
    elif body.action == "retire":
        asset.status = "retired"
        event_type = "retired"
    elif body.action == "dispose":
        asset.status = "disposed"
        event_type = "disposed"
    else:  # recover
        if prev_status not in ("damaged", "lost", "in_repair"):
            raise HTTPException(status_code=409, detail="Only damaged, lost, or in-repair assets can be recovered")
        asset.status = "active"
        asset.condition = "good"
        if body.room_id is not None:
            campus, _, _ = await _validate_asset_targets(db, actor, body.room_id, None, "assets.manage", "setup.manage")
            if campus:
                asset.campus_id = campus
            asset.room_id = body.room_id
        event_type = "recovered"

    db.add(
        AssetHistoryLog(
            school_id=sid,
            asset_id=asset.id,
            event_type=event_type,
            to_room_id=asset.room_id,
            reason=body.reason.strip(),
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"operations.asset.{event_type}",
        target_type="school_asset",
        target_id=str(asset.id),
        metadata={"previous_status": prev_status, "new_status": asset.status, "reason": body.reason.strip()},
    )
    return (await _hydrate_assets(db, sid, [asset]))[0]


async def add_asset_maintenance(
    db: AsyncSession, actor: TenantContext, asset_id: uuid.UUID, body: s.AssetMaintenanceCreate
) -> s.AssetMaintenanceOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    asset = await db.scalar(
        select(SchoolAsset)
        .where(SchoolAsset.school_id == sid, SchoolAsset.id == asset_id)
        .with_for_update()
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    if asset.status in ("retired", "disposed", "lost"):
        raise HTTPException(status_code=409, detail=f"Cannot report maintenance on a {asset.status} asset")

    has_full_maint = await has_permission(db, actor, "assets.maintenance") or await has_permission(
        db, actor, "setup.manage"
    )
    if not has_full_maint:
        own_staff_id = await db.scalar(
            select(StaffProfile.id).where(
                StaffProfile.school_id == sid, StaffProfile.membership_id == actor.membership_id
            )
        )
        if own_staff_id is None or asset.assigned_staff_id != own_staff_id:
            raise HTTPException(
                status_code=403,
                detail="You can only report maintenance issues on assets assigned to you",
            )
        if (
            body.start_repair_now
            or (body.resolution and body.resolution.strip())
            or (body.cost_paisa is not None and body.cost_paisa > 0)
        ):
            raise HTTPException(
                status_code=403,
                detail="Only maintenance staff can start repairs, resolve issues, or record repair costs",
            )
    else:
        campuses = await allowed_campuses_for_ops(db, actor, "assets.maintenance", "setup.manage")
        if campuses is not None and asset.campus_id is not None and asset.campus_id not in campuses:
            raise HTTPException(status_code=403, detail="Asset belongs to another campus")

    if body.resolution and body.resolution.strip():
        init_status = "completed"
        repaired_at = datetime.now(UTC)
        actual_cost = body.cost_paisa
    elif body.start_repair_now:
        init_status = "under_repair"
        repaired_at = None
        actual_cost = None
        asset.status = "in_repair"
    else:
        init_status = "reported"
        repaired_at = None
        actual_cost = None

    log = AssetMaintenanceLog(
        school_id=sid,
        asset_id=asset_id,
        issue=body.issue.strip(),
        resolution=body.resolution.strip() if body.resolution else None,
        cost_paisa=actual_cost or 0,
        actual_cost_paisa=actual_cost,
        estimated_cost_paisa=body.estimated_cost_paisa,
        repair_provider=body.repair_provider.strip() if body.repair_provider else None,
        expected_completion_date=body.expected_completion_date,
        report_date=body.report_date or await school_local_today(db, sid),
        reported_by_user_id=actor.user_id,
        status=init_status,
        repaired_at=repaired_at,
    )
    db.add(log)
    db.add(
        AssetHistoryLog(
            school_id=sid,
            asset_id=asset.id,
            event_type="maintenance_started" if init_status == "under_repair" else "maintenance_reported",
            reason=body.issue.strip(),
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.asset.maintenance_reported",
        target_type="asset_maintenance",
        target_id=str(log.id),
        metadata={"asset_id": str(asset.id), "status": init_status},
    )
    names = await user_names_map(db, {actor.user_id})
    return s.AssetMaintenanceOut(
        id=log.id,
        asset_id=log.asset_id,
        issue=log.issue,
        resolution=log.resolution,
        cost_paisa=log.cost_paisa,
        actual_cost_paisa=log.actual_cost_paisa,
        estimated_cost_paisa=log.estimated_cost_paisa,
        repair_provider=log.repair_provider,
        expected_completion_date=log.expected_completion_date,
        report_date=log.report_date,
        reported_by_name=names.get(actor.user_id, "Staff"),
        status=log.status,
        cashbook_entry_id=log.cashbook_entry_id,
        payment_status=log.payment_status,
        reported_at=log.reported_at,
        repaired_at=log.repaired_at,
    )


async def update_asset_maintenance(
    db: AsyncSession, actor: TenantContext, log_id: uuid.UUID, body: s.AssetMaintenanceUpdate
) -> s.AssetMaintenanceOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    log = await db.scalar(
        select(AssetMaintenanceLog)
        .where(AssetMaintenanceLog.school_id == sid, AssetMaintenanceLog.id == log_id)
        .with_for_update()
    )
    if log is None:
        raise HTTPException(status_code=404, detail="Maintenance log not found")
    if log.status in ("completed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Maintenance log is already {log.status}")

    asset = await db.scalar(
        select(SchoolAsset)
        .where(SchoolAsset.school_id == sid, SchoolAsset.id == log.asset_id)
        .with_for_update()
    )
    assert asset is not None
    await require_ops_campus(db, actor, asset.campus_id, "assets.maintenance", "assets.manage", "setup.manage")

    if body.repair_provider is not None:
        log.repair_provider = body.repair_provider.strip() or None

    if body.status == "under_repair":
        log.status = "under_repair"
        asset.status = "in_repair"
        event_type = "maintenance_started"
    elif body.status == "cancelled":
        log.status = "cancelled"
        if asset.status == "in_repair":
            other_under_repair = await db.scalar(
                select(AssetMaintenanceLog.id)
                .where(
                    AssetMaintenanceLog.school_id == sid,
                    AssetMaintenanceLog.asset_id == asset.id,
                    AssetMaintenanceLog.id != log.id,
                    AssetMaintenanceLog.status == "under_repair",
                )
                .limit(1)
            )
            if other_under_repair is None:
                asset.status = "active"
        event_type = "maintenance_cancelled"
    else:  # completed
        if not body.resolution or not body.resolution.strip():
            raise HTTPException(status_code=422, detail="Resolution notes are required when completing repair")
        log.status = "completed"
        log.resolution = body.resolution.strip()
        log.repaired_at = datetime.now(UTC)
        if body.actual_cost_paisa is not None:
            log.actual_cost_paisa = body.actual_cost_paisa
            log.cost_paisa = body.actual_cost_paisa
        if body.finance.mode != "none":
            if log.cashbook_entry_id is not None and body.finance.mode in ("new_payment", "existing_entry"):
                raise HTTPException(status_code=409, detail="Financial transaction already linked to this repair")
            fin_payload = body.finance
            if fin_payload.mode == "new_payment" and fin_payload.amount_paisa is None and body.actual_cost_paisa:
                fin_payload = fin_payload.model_copy(update={"amount_paisa": body.actual_cost_paisa})
            cb_id, pay_status = await apply_finance_link(
                db,
                actor,
                fin_payload,
                entry_type="expense",
                category="asset_maintenance",
                default_description=f"Asset repair: {asset.name} ({asset.asset_tag})",
                campus_id=asset.campus_id,
                expected_amount_paisa=log.actual_cost_paisa,
            )
            if cb_id is not None:
                log.cashbook_entry_id = cb_id
            log.payment_status = pay_status
        if asset.status == "in_repair":
            other_under_repair = await db.scalar(
                select(AssetMaintenanceLog.id)
                .where(
                    AssetMaintenanceLog.school_id == sid,
                    AssetMaintenanceLog.asset_id == asset.id,
                    AssetMaintenanceLog.id != log.id,
                    AssetMaintenanceLog.status == "under_repair",
                )
                .limit(1)
            )
            if other_under_repair is None:
                asset.status = "active"
                asset.condition = "good"
        event_type = "maintenance_completed"

    db.add(
        AssetHistoryLog(
            school_id=sid,
            asset_id=asset.id,
            event_type=event_type,
            reason=log.resolution or log.issue,
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"operations.asset.{event_type}",
        target_type="asset_maintenance",
        target_id=str(log.id),
        metadata={"status": log.status, "actual_cost_paisa": log.actual_cost_paisa},
    )
    names = await user_names_map(
        db, {log.reported_by_user_id} if log.reported_by_user_id else set()
    )
    return s.AssetMaintenanceOut(
        id=log.id,
        asset_id=log.asset_id,
        issue=log.issue,
        resolution=log.resolution,
        cost_paisa=log.cost_paisa,
        actual_cost_paisa=log.actual_cost_paisa,
        estimated_cost_paisa=log.estimated_cost_paisa,
        repair_provider=log.repair_provider,
        expected_completion_date=log.expected_completion_date,
        report_date=log.report_date,
        reported_by_name=names.get(log.reported_by_user_id, "Staff") if log.reported_by_user_id else None,
        status=log.status,
        cashbook_entry_id=log.cashbook_entry_id,
        payment_status=log.payment_status,
        reported_at=log.reported_at,
        repaired_at=log.repaired_at,
    )


async def _hydrate_assets(
    db: AsyncSession, school_id: uuid.UUID, assets: list[SchoolAsset]
) -> list[s.SchoolAssetOut]:
    if not assets:
        return []
    asset_ids = {a.id for a in assets}
    logs = list(
        await db.scalars(
            select(AssetMaintenanceLog)
            .where(AssetMaintenanceLog.school_id == school_id, AssetMaintenanceLog.asset_id.in_(asset_ids))
            .order_by(AssetMaintenanceLog.reported_at.desc())
        )
    )
    history = list(
        await db.scalars(
            select(AssetHistoryLog)
            .where(AssetHistoryLog.school_id == school_id, AssetHistoryLog.asset_id.in_(asset_ids))
            .order_by(AssetHistoryLog.occurred_at.desc())
        )
    )
    room_ids = (
        {a.room_id for a in assets if a.room_id}
        | {h.from_room_id for h in history if h.from_room_id}
        | {h.to_room_id for h in history if h.to_room_id}
    )
    staff_ids = (
        {a.assigned_staff_id for a in assets if a.assigned_staff_id}
        | {h.from_staff_id for h in history if h.from_staff_id}
        | {h.to_staff_id for h in history if h.to_staff_id}
    )
    uids = (
        {lg.reported_by_user_id for lg in logs if lg.reported_by_user_id}
        | {h.actor_user_id for h in history if h.actor_user_id}
    )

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
    staff = (
        {
            st.id: st.full_name
            for st in await db.scalars(
                select(StaffProfile).where(StaffProfile.school_id == school_id, StaffProfile.id.in_(staff_ids))
            )
        }
        if staff_ids
        else {}
    )
    names = await user_names_map(db, uids)

    by_aid_logs: dict[uuid.UUID, list[s.AssetMaintenanceOut]] = {}
    for lg in logs:
        by_aid_logs.setdefault(lg.asset_id, []).append(
            s.AssetMaintenanceOut(
                id=lg.id,
                asset_id=lg.asset_id,
                issue=lg.issue,
                resolution=lg.resolution,
                cost_paisa=lg.cost_paisa,
                actual_cost_paisa=lg.actual_cost_paisa,
                estimated_cost_paisa=lg.estimated_cost_paisa,
                repair_provider=lg.repair_provider,
                expected_completion_date=lg.expected_completion_date,
                report_date=lg.report_date,
                reported_by_name=names.get(lg.reported_by_user_id) if lg.reported_by_user_id else None,
                status=lg.status,
                cashbook_entry_id=lg.cashbook_entry_id,
                payment_status=lg.payment_status,
                reported_at=lg.reported_at,
                repaired_at=lg.repaired_at,
            )
        )

    by_aid_hist: dict[uuid.UUID, list[s.AssetHistoryOut]] = {}
    for h in history:
        by_aid_hist.setdefault(h.asset_id, []).append(
            s.AssetHistoryOut(
                id=h.id,
                event_type=h.event_type,
                from_room_name=rooms.get(h.from_room_id) if h.from_room_id else None,
                to_room_name=rooms.get(h.to_room_id) if h.to_room_id else None,
                from_staff_name=staff.get(h.from_staff_id) if h.from_staff_id else None,
                to_staff_name=staff.get(h.to_staff_id) if h.to_staff_id else None,
                department=h.department,
                reason=h.reason,
                actor_name=names.get(h.actor_user_id, "Staff") if h.actor_user_id else "Staff",
                occurred_at=h.occurred_at,
            )
        )

    return [
        s.SchoolAssetOut(
            id=a.id,
            asset_tag=a.asset_tag,
            name=a.name,
            category=a.category,
            serial_number=a.serial_number,
            brand=a.brand,
            model=a.model,
            purchase_date=a.purchase_date,
            purchase_cost_paisa=a.purchase_cost_paisa,
            supplier=a.supplier,
            warranty_expiry=a.warranty_expiry,
            campus_id=a.campus_id,
            room_id=a.room_id,
            room_name=rooms.get(a.room_id, "") if a.room_id else "",
            assigned_staff_id=a.assigned_staff_id,
            assigned_staff_name=staff.get(a.assigned_staff_id, "") if a.assigned_staff_id else "",
            department=a.department,
            condition=a.condition,
            status=a.status,
            notes=a.notes,
            cashbook_entry_id=a.cashbook_entry_id,
            payment_status=a.payment_status,
            maintenance_logs=by_aid_logs.get(a.id, []),
            history=by_aid_hist.get(a.id, []),
        )
        for a in assets
    ]


async def list_assets(
    db: AsyncSession,
    actor: TenantContext,
    *,
    q: str = "",
    category: str = "",
    status_filter: str = "all",
    limit: int = 100,
    offset: int = 0,
) -> list[s.SchoolAssetOut]:
    sid = actor.school_id
    can_manage = any(
        [
            await has_permission(db, actor, "assets.manage"),
            await has_permission(db, actor, "assets.assign"),
            await has_permission(db, actor, "assets.retire"),
            await has_permission(db, actor, "assets.approve"),
            await has_permission(db, actor, "setup.manage"),
            await has_permission(db, actor, "staff.read"),
        ]
    )
    stmt = select(SchoolAsset).where(SchoolAsset.school_id == sid)
    if can_manage:
        campuses = await allowed_campuses_for_ops(db, actor, "assets.read", "assets.manage", "setup.manage")
        if campuses is not None:
            if campuses:
                stmt = stmt.where(or_(SchoolAsset.campus_id.is_(None), SchoolAsset.campus_id.in_(campuses)))
            else:
                stmt = stmt.where(SchoolAsset.campus_id.is_(None))
    else:
        own_staff_id = await db.scalar(
            select(StaffProfile.id).where(
                StaffProfile.school_id == sid, StaffProfile.membership_id == actor.membership_id
            )
        )
        if own_staff_id is None:
            return []
        stmt = stmt.where(SchoolAsset.assigned_staff_id == own_staff_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(SchoolAsset.status == status_filter)
    if category.strip():
        stmt = stmt.where(SchoolAsset.category == category.strip())
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                SchoolAsset.asset_tag.ilike(pat),
                SchoolAsset.name.ilike(pat),
                SchoolAsset.serial_number.ilike(pat),
                SchoolAsset.brand.ilike(pat),
            )
        )
    assets = list(
        await db.scalars(
            stmt.order_by(SchoolAsset.name.asc()).limit(min(limit, 300)).offset(max(offset, 0))
        )
    )
    return await _hydrate_assets(db, sid, assets)


async def export_assets_csv(db: AsyncSession, actor: TenantContext, report_type: str) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    assets = await list_assets(db, actor, limit=300)
    if report_type == "maintenance":
        w.writerow(["Tag", "Asset", "Issue", "Status", "Provider", "Estimated PKR", "Actual PKR", "Resolution", "Reported At"])
        for a in assets:
            for lg in a.maintenance_logs:
                w.writerow([
                    a.asset_tag, a.name, lg.issue, lg.status, lg.repair_provider or "",
                    (lg.estimated_cost_paisa / 100) if lg.estimated_cost_paisa is not None else "",
                    (lg.actual_cost_paisa / 100) if lg.actual_cost_paisa is not None else "",
                    lg.resolution or "", lg.reported_at,
                ])
    else:
        if report_type == "assigned":
            assets = [a for a in assets if a.room_id is not None or a.assigned_staff_id is not None]
        elif report_type == "retired_lost":
            assets = [a for a in assets if a.status in ("retired", "disposed", "lost")]
        elif report_type == "warranty":
            assets = [a for a in assets if a.warranty_expiry is not None]
        w.writerow(["Tag", "Name", "Category", "Serial", "Status", "Condition", "Room", "Assigned Staff", "Warranty Expiry"])
        for a in assets:
            w.writerow([
                a.asset_tag, a.name, a.category, a.serial_number or "", a.status,
                a.condition, a.room_name, a.assigned_staff_name, a.warranty_expiry or "",
            ])
    return buf.getvalue()
