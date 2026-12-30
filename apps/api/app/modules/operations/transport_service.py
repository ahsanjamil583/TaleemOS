"""Transport Management v2 service (Phase 1 core + Phase 2 capacity, alerts, print, guardian)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import writable
from app.core.tenancy import TenantContext
from app.modules.files.models import AuditEvent
from app.modules.finance.models import FeeRule
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.messages import ParentNotice, send_notice
from app.modules.notifications.models import NotificationDelivery
from app.modules.operations import schemas as s
from app.modules.operations.models import TransportDelayAlert, TransportRider, TransportRoute
from app.modules.operations.service import (
    allowed_campuses_for_ops,
    require_ops_campus,
    school_local_today,
)
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, School
from app.workers.models import OutboxEvent


async def _lock_transport(db: AsyncSession, school_id: uuid.UUID) -> None:
    """Serialize transport route/rider changes per school to prevent double-assignment and overbooking."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"transport:{school_id}", 0)))
    )


async def _active_rider_count(
    db: AsyncSession, school_id: uuid.UUID, route_id: uuid.UUID, *, include_scheduled: bool = True
) -> int:
    """Count active riders on a route (optionally including future scheduled assignments for capacity)."""
    today = await school_local_today(db, school_id)
    conds = [
        TransportRider.school_id == school_id,
        TransportRider.route_id == route_id,
        TransportRider.status == "active",
        or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
    ]
    if not include_scheduled:
        conds.append(TransportRider.starts_on <= today)
    return int(await db.scalar(select(func.count(TransportRider.id)).where(*conds)) or 0)


async def _student_campus_id(db: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID) -> uuid.UUID | None:
    return await db.scalar(
        select(Section.campus_id)
        .join(Enrolment, and_(Enrolment.school_id == school_id, Enrolment.section_id == Section.id))
        .where(
            Enrolment.school_id == school_id,
            Enrolment.student_id == student_id,
            Enrolment.status == "active",
        )
        .limit(1)
    )


async def _require_student_in_scope(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID, *perms: str
) -> None:
    campuses = await allowed_campuses_for_ops(db, actor, *perms)
    if campuses is None:
        return
    if not campuses:
        raise HTTPException(status_code=403, detail="This student is outside your authorised campuses")
    stu_campus = await _student_campus_id(db, actor.school_id, student_id)
    if stu_campus is None or stu_campus not in campuses:
        raise HTTPException(status_code=403, detail="This student is outside your authorised campuses")


async def _validate_fee_rule(db: AsyncSession, school_id: uuid.UUID, fee_rule_id: uuid.UUID | None) -> None:
    if fee_rule_id is None:
        return
    rule = await db.scalar(
        select(FeeRule.id).where(FeeRule.school_id == school_id, FeeRule.id == fee_rule_id)
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Selected fee rule was not found in this school")


async def _check_duplicate_route(
    db: AsyncSession,
    school_id: uuid.UUID,
    route_name: str,
    vehicle_no: str,
    *,
    exclude_route_id: uuid.UUID | None = None,
) -> None:
    stmt_name = select(TransportRoute.id).where(
        TransportRoute.school_id == school_id,
        TransportRoute.status == "active",
        func.lower(TransportRoute.route_name) == route_name.strip().lower(),
    )
    stmt_veh = select(TransportRoute.id).where(
        TransportRoute.school_id == school_id,
        TransportRoute.status == "active",
        func.lower(TransportRoute.vehicle_no) == vehicle_no.strip().lower(),
    )
    if exclude_route_id is not None:
        stmt_name = stmt_name.where(TransportRoute.id != exclude_route_id)
        stmt_veh = stmt_veh.where(TransportRoute.id != exclude_route_id)
    if await db.scalar(stmt_name.limit(1)) is not None:
        raise HTTPException(status_code=409, detail=f"An active route named '{route_name.strip()}' already exists")
    if await db.scalar(stmt_veh.limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Vehicle '{vehicle_no.strip()}' is already assigned to another active route",
        )


def _scope_riders(stmt, school_id: uuid.UUID, campuses: set[uuid.UUID] | None):
    """Use the same student visibility for lists, stop filters and notifications."""
    if campuses is None:
        return stmt
    visible_students = (
        select(Enrolment.student_id)
        .join(Section, and_(Section.school_id == school_id, Section.id == Enrolment.section_id))
        .where(
            Enrolment.school_id == school_id,
            Enrolment.status == "active",
            Section.campus_id.in_(campuses),
        )
    )
    return stmt.where(TransportRider.student_id.in_(visible_students))


async def _hydrate_routes(
    db: AsyncSession, school_id: uuid.UUID, routes: list[TransportRoute], campuses: set[uuid.UUID] | None
) -> list[s.TransportRouteOut]:
    if not routes:
        return []
    today = await school_local_today(db, school_id)
    route_ids = [r.id for r in routes]
    campus_ids = {r.campus_id for r in routes if r.campus_id is not None}
    fee_ids = {r.fee_rule_id for r in routes if r.fee_rule_id is not None}

    campus_map = (
        {
            cid: cname
            for cid, cname in (
                await db.execute(
                    select(Campus.id, Campus.name).where(
                        Campus.school_id == school_id, Campus.id.in_(campus_ids)
                    )
                )
            ).all()
        }
        if campus_ids
        else {}
    )
    fee_map = (
        {
            fid: (fname, famt)
            for fid, fname, famt in (
                await db.execute(
                    select(FeeRule.id, FeeRule.name, FeeRule.amount_paisa).where(
                        FeeRule.school_id == school_id, FeeRule.id.in_(fee_ids)
                    )
                )
            ).all()
        }
        if fee_ids
        else {}
    )

    # Current passengers (starts_on <= today)
    cur_rows = (
        await db.execute(
            select(
                TransportRider.route_id,
                func.count(TransportRider.id),
            )
            .where(
                TransportRider.school_id == school_id,
                TransportRider.route_id.in_(route_ids),
                TransportRider.status == "active",
                TransportRider.starts_on <= today,
                or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
            )
            .group_by(TransportRider.route_id)
        )
    ).all()
    cur_stats = {rid: int(cnt) for rid, cnt in cur_rows}

    # Scheduled future passengers (starts_on > today)
    sched_rows = (
        await db.execute(
            select(TransportRider.route_id, func.count(TransportRider.id))
            .where(
                TransportRider.school_id == school_id,
                TransportRider.route_id.in_(route_ids),
                TransportRider.status == "active",
                TransportRider.starts_on > today,
            )
            .group_by(TransportRider.route_id)
        )
    ).all()
    sched_stats = {rid: int(cnt) for rid, cnt in sched_rows}

    # Vehicle capacity is shared, but stop names and counts follow passenger visibility.
    stop_stmt = select(
        TransportRider.route_id, TransportRider.stop_name, TransportRider.starts_on <= today
    ).where(
        TransportRider.school_id == school_id,
        TransportRider.route_id.in_(route_ids),
        TransportRider.status == "active",
        or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
    )
    all_stop_rows = await db.execute(_scope_riders(stop_stmt, school_id, campuses).distinct())
    stops_by_route: dict[uuid.UUID, dict[str, str]] = {}
    current_stops: dict[uuid.UUID, set[str]] = {}
    for rid, sname, current in all_stop_rows:
        stops_by_route.setdefault(rid, {}).setdefault(sname.lower(), sname)
        if current:
            current_stops.setdefault(rid, set()).add(sname.lower())

    out: list[s.TransportRouteOut] = []
    for r in routes:
        cnt = cur_stats.get(r.id, 0)
        sched_cnt = sched_stats.get(r.id, 0)
        cap = r.seating_capacity
        reserved = cnt + sched_cnt
        avail = max(cap - reserved, 0) if cap is not None else None
        pct = min(round((reserved / cap) * 100), 100) if cap is not None and cap > 0 else None
        fee_info = fee_map.get(r.fee_rule_id) if r.fee_rule_id else None
        distinct_stops = sorted(stops_by_route.get(r.id, {}).values(), key=lambda x: x.lower())
        out.append(
            s.TransportRouteOut(
                id=r.id,
                campus_id=r.campus_id,
                campus_name=campus_map.get(r.campus_id, "") if r.campus_id else "",
                route_name=r.route_name,
                vehicle_no=r.vehicle_no,
                driver_name=r.driver_name,
                seating_capacity=cap,
                status=r.status,
                fee_rule_id=r.fee_rule_id,
                fee_rule_name=fee_info[0] if fee_info else None,
                fee_amount_paisa=fee_info[1] if fee_info else None,
                active_riders_count=cnt,
                scheduled_riders_count=sched_cnt,
                distinct_stops_count=len(current_stops.get(r.id, ())),
                distinct_stops=distinct_stops,
                available_seats=avail,
                occupancy_percent=pct,
                school_today=today,
            )
        )
    return out


async def list_transport_routes(
    db: AsyncSession, actor: TenantContext, *, status_filter: str = "active"
) -> list[s.TransportRouteOut]:
    sid = actor.school_id
    campuses = await allowed_campuses_for_ops(db, actor, "students.read", "students.manage", "setup.manage")
    stmt = select(TransportRoute).where(TransportRoute.school_id == sid)
    if campuses is not None:
        if campuses:
            stmt = stmt.where(or_(TransportRoute.campus_id.is_(None), TransportRoute.campus_id.in_(campuses)))
        else:
            stmt = stmt.where(TransportRoute.campus_id.is_(None))
    if status_filter in ("active", "inactive"):
        stmt = stmt.where(TransportRoute.status == status_filter)
    routes = list(await db.scalars(stmt.order_by(TransportRoute.route_name.asc())))
    return await _hydrate_routes(db, sid, routes, campuses)


async def create_transport_route(
    db: AsyncSession, actor: TenantContext, body: s.TransportRouteCreate
) -> s.TransportRouteOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    campus_id = await require_ops_campus(db, actor, body.campus_id, "setup.manage", creating=True)
    name = body.route_name.strip()
    vehicle = body.vehicle_no.strip()
    driver = body.driver_name.strip()
    await _check_duplicate_route(db, sid, name, vehicle)
    await _validate_fee_rule(db, sid, body.fee_rule_id)

    row = TransportRoute(
        school_id=sid,
        campus_id=campus_id,
        route_name=name,
        vehicle_no=vehicle,
        driver_name=driver,
        seating_capacity=body.seating_capacity,
        status="active",
        fee_rule_id=body.fee_rule_id,
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.route_created",
        target_type="transport_route",
        target_id=str(row.id),
        metadata={"route_name": name, "vehicle_no": vehicle, "seating_capacity": body.seating_capacity},
    )
    campuses = await allowed_campuses_for_ops(db, actor, "setup.manage")
    return (await _hydrate_routes(db, sid, [row], campuses))[0]


async def update_transport_route(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID, body: s.TransportRouteUpdate
) -> s.TransportRouteOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    row = await db.scalar(
        select(TransportRoute)
        .where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    await require_ops_campus(db, actor, row.campus_id, "setup.manage")

    new_name = body.route_name.strip() if body.route_name is not None else row.route_name
    new_vehicle = body.vehicle_no.strip() if body.vehicle_no is not None else row.vehicle_no
    if row.status == "active" and (new_name != row.route_name or new_vehicle != row.vehicle_no):
        await _check_duplicate_route(db, sid, new_name, new_vehicle, exclude_route_id=row.id)

    if body.campus_id is not None:
        row.campus_id = await require_ops_campus(
            db, actor, body.campus_id, "setup.manage", creating=True
        )
    if body.clear_capacity:
        row.seating_capacity = None
    elif body.seating_capacity is not None:
        occupied = await _active_rider_count(db, sid, row.id, include_scheduled=True)
        if body.seating_capacity < occupied:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot reduce capacity to {body.seating_capacity}. "
                    f"This route currently has {occupied} assigned or scheduled students."
                ),
            )
        row.seating_capacity = body.seating_capacity
    if body.clear_fee_rule:
        row.fee_rule_id = None
    elif body.fee_rule_id is not None:
        await _validate_fee_rule(db, sid, body.fee_rule_id)
        row.fee_rule_id = body.fee_rule_id

    row.route_name = new_name
    row.vehicle_no = new_vehicle
    if body.driver_name is not None:
        row.driver_name = body.driver_name.strip()
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.route_updated",
        target_type="transport_route",
        target_id=str(row.id),
        metadata={"route_name": row.route_name, "vehicle_no": row.vehicle_no, "seating_capacity": row.seating_capacity},
    )
    campuses = await allowed_campuses_for_ops(db, actor, "setup.manage")
    return (await _hydrate_routes(db, sid, [row], campuses))[0]


async def update_transport_route_status(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID, body: s.TransportRouteStatusUpdate
) -> s.TransportRouteOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    row = await db.scalar(
        select(TransportRoute)
        .where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    await require_ops_campus(db, actor, row.campus_id, "setup.manage")

    if body.status == "inactive":
        occupied = await _active_rider_count(db, sid, row.id, include_scheduled=True)
        if occupied > 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"This route has {occupied} assigned student"
                    f"{'s' if occupied != 1 else ''}. "
                    "Transfer or remove them before deactivating the route."
                ),
            )
    else:
        await _check_duplicate_route(db, sid, row.route_name, row.vehicle_no, exclude_route_id=row.id)

    row.status = body.status
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"operations.transport.route_{'deactivated' if body.status == 'inactive' else 'reactivated'}",
        target_type="transport_route",
        target_id=str(row.id),
        metadata={"status": body.status, "reason": (body.reason or "").strip()},
    )
    campuses = await allowed_campuses_for_ops(db, actor, "setup.manage")
    return (await _hydrate_routes(db, sid, [row], campuses))[0]


async def _hydrate_riders(
    db: AsyncSession, school_id: uuid.UUID, riders: list[TransportRider]
) -> list[s.TransportRiderOut]:
    if not riders:
        return []
    today = await school_local_today(db, school_id)
    student_ids = {r.student_id for r in riders}
    route_ids = {r.route_id for r in riders} | {
        r.transferred_to_route_id for r in riders if r.transferred_to_route_id is not None
    }
    route_names = {
        rid: rname
        for rid, rname in (
            await db.execute(
                select(TransportRoute.id, TransportRoute.route_name).where(
                    TransportRoute.school_id == school_id, TransportRoute.id.in_(route_ids)
                )
            )
        ).all()
    }
    stu_rows = (
        await db.execute(
            select(Student.id, Student.full_name, Student.admission_no, ClassLevel.name, Section.name)
            .outerjoin(
                Enrolment,
                and_(
                    Enrolment.school_id == school_id,
                    Enrolment.student_id == Student.id,
                    Enrolment.status == "active",
                ),
            )
            .outerjoin(Section, and_(Section.school_id == school_id, Section.id == Enrolment.section_id))
            .outerjoin(ClassLevel, and_(ClassLevel.school_id == school_id, ClassLevel.id == Section.class_level_id))
            .where(Student.school_id == school_id, Student.id.in_(student_ids))
        )
    ).all()
    stu_map = {sid: (fname, adm or "", cname or "", sname or "") for sid, fname, adm, cname, sname in stu_rows}
    out: list[s.TransportRiderOut] = []
    for r in riders:
        fname, adm, cname, sname = stu_map.get(r.student_id, ("Student", "", "", ""))
        out.append(
            s.TransportRiderOut(
                id=r.id,
                route_id=r.route_id,
                route_name=route_names.get(r.route_id, ""),
                student_id=r.student_id,
                student_name=fname,
                admission_no=adm,
                class_name=cname,
                section_name=sname,
                stop_name=r.stop_name,
                starts_on=r.starts_on,
                ends_on=r.ends_on,
                status=r.status,
                is_scheduled=(r.status == "active" and r.starts_on > today),
                end_reason=r.end_reason,
                transferred_to_route_id=r.transferred_to_route_id,
                transferred_to_route_name=(
                    route_names.get(r.transferred_to_route_id) if r.transferred_to_route_id else None
                ),
            )
        )
    return out


async def list_route_riders(
    db: AsyncSession,
    actor: TenantContext,
    route_id: uuid.UUID,
    *,
    include_history: bool = False,
    current_only: bool = False,
    q: str = "",
    stop: str = "",
    limit: int | None = 100,
    offset: int = 0,
) -> list[s.TransportRiderOut]:
    sid = actor.school_id
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    campuses = await allowed_campuses_for_ops(db, actor, "students.read", "students.manage", "setup.manage")
    if campuses is not None and route.campus_id is not None and route.campus_id not in campuses:
        raise HTTPException(status_code=403, detail="This route is outside your authorised campuses")

    stmt = (
        select(TransportRider)
        .join(Student, and_(Student.school_id == sid, Student.id == TransportRider.student_id))
        .where(TransportRider.school_id == sid, TransportRider.route_id == route_id)
    )
    stmt = _scope_riders(stmt, sid, campuses)

    today = await school_local_today(db, sid)
    if not include_history:
        stmt = stmt.where(
            TransportRider.status == "active",
            or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
        )
    if current_only:
        stmt = stmt.where(TransportRider.starts_on <= today)
    if stop.strip():
        stmt = stmt.where(func.lower(TransportRider.stop_name) == stop.strip().lower())
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(or_(Student.full_name.ilike(pat), Student.admission_no.ilike(pat)))
    stmt = stmt.order_by(
        TransportRider.status.asc(),
        TransportRider.stop_name.asc(),
        Student.full_name.asc(),
        TransportRider.starts_on.desc(),
    )
    if limit is not None:
        stmt = stmt.limit(min(limit, 300)).offset(max(offset, 0))
    riders = list(await db.scalars(stmt))
    return await _hydrate_riders(db, sid, riders)


async def assign_transport_rider(
    db: AsyncSession, actor: TenantContext, body: s.TransportRiderCreate
) -> s.TransportRiderOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)

    route = await db.scalar(
        select(TransportRoute)
        .where(TransportRoute.school_id == sid, TransportRoute.id == body.route_id)
        .with_for_update()
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    await require_ops_campus(db, actor, route.campus_id, "students.manage", "setup.manage")
    if route.status != "active":
        raise HTTPException(status_code=409, detail="Cannot assign students to an inactive route")

    student = await db.scalar(
        select(Student).where(Student.school_id == sid, Student.id == body.student_id)
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found in this school")
    if student.status != "active":
        raise HTTPException(status_code=409, detail="Only active students can be assigned to transport")
    await _require_student_in_scope(db, actor, student.id, "students.manage", "setup.manage")

    existing = (
        await db.execute(
            select(TransportRider, TransportRoute.route_name)
            .join(
                TransportRoute,
                and_(TransportRoute.school_id == sid, TransportRoute.id == TransportRider.route_id),
            )
            .where(
                TransportRider.school_id == sid,
                TransportRider.student_id == body.student_id,
                TransportRider.status == "active",
            )
            .limit(1)
        )
    ).first()
    if existing is not None:
        old_rider, old_route_name = existing
        raise HTTPException(
            status_code=409,
            detail=(
                f"This student is already assigned to {old_route_name} at "
                f"{old_rider.stop_name}. Please use Transfer Student to change the route."
            ),
        )

    # Assignments are open-ended. Preserve same-day removal and reassignment, but
    # never backdate into an occupied day. Cancelled bookings never carried a rider.
    today = await school_local_today(db, sid)
    first_conflict = body.starts_on + timedelta(days=1) if body.starts_on == today else body.starts_on
    cancelled = select(AuditEvent.id).where(
        AuditEvent.school_id == sid,
        AuditEvent.action == "operations.transport.rider_cancelled",
        AuditEvent.target_type == "transport_rider",
        AuditEvent.target_id == TransportRider.id.cast(String),
    ).exists()
    overlap = await db.scalar(
        select(TransportRider.id).where(
            TransportRider.school_id == sid,
            TransportRider.student_id == student.id,
            TransportRider.status == "ended",
            TransportRider.ends_on >= first_conflict,
            ~cancelled,
        ).limit(1)
    )
    if overlap is not None:
        raise HTTPException(
            status_code=409,
            detail="Start date overlaps a previous transport assignment. Choose a later date.",
        )

    if route.seating_capacity is not None:
        occupied = await _active_rider_count(db, sid, route.id, include_scheduled=True)
        if occupied >= route.seating_capacity:
            raise HTTPException(
                status_code=409,
                detail=f"{route.route_name} is full ({occupied} / {route.seating_capacity} seats occupied).",
            )

    stop = body.stop_name.strip()
    row = TransportRider(
        school_id=sid,
        route_id=route.id,
        student_id=student.id,
        stop_name=stop,
        starts_on=body.starts_on,
        status="active",
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.rider_assigned",
        target_type="transport_rider",
        target_id=str(row.id),
        metadata={"route_id": str(route.id), "student_id": str(student.id), "stop_name": stop},
    )
    return (await _hydrate_riders(db, sid, [row]))[0]


async def update_rider_stop(
    db: AsyncSession, actor: TenantContext, rider_id: uuid.UUID, body: s.TransportRiderStopUpdate
) -> s.TransportRiderOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    row = await db.scalar(
        select(TransportRider)
        .where(TransportRider.school_id == sid, TransportRider.id == rider_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport rider assignment not found")
    if row.status != "active":
        raise HTTPException(status_code=409, detail="Only active rider stops can be edited")
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == row.route_id)
    )
    assert route is not None
    await require_ops_campus(db, actor, route.campus_id, "students.manage", "setup.manage")
    await _require_student_in_scope(db, actor, row.student_id, "students.manage", "setup.manage")

    prev_stop = row.stop_name
    new_stop = body.stop_name.strip()
    row.stop_name = new_stop
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.stop_updated",
        target_type="transport_rider",
        target_id=str(row.id),
        metadata={
            "route_id": str(row.route_id),
            "student_id": str(row.student_id),
            "previous_stop": prev_stop,
            "new_stop": new_stop,
        },
    )
    return (await _hydrate_riders(db, sid, [row]))[0]


async def transfer_transport_rider(
    db: AsyncSession, actor: TenantContext, rider_id: uuid.UUID, body: s.TransportRiderTransferRequest
) -> s.TransportRiderOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)

    src = await db.scalar(
        select(TransportRider)
        .where(TransportRider.school_id == sid, TransportRider.id == rider_id)
        .with_for_update()
    )
    if src is None:
        raise HTTPException(status_code=404, detail="Transport rider assignment not found")
    if src.status != "active":
        raise HTTPException(status_code=409, detail="This assignment is already ended")
    if src.route_id == body.destination_route_id:
        raise HTTPException(status_code=422, detail="Choose a different destination route")

    src_route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == src.route_id)
    )
    dst_route = await db.scalar(
        select(TransportRoute)
        .where(TransportRoute.school_id == sid, TransportRoute.id == body.destination_route_id)
        .with_for_update()
    )
    if dst_route is None:
        raise HTTPException(status_code=404, detail="Destination transport route not found")
    if src_route is not None:
        await require_ops_campus(db, actor, src_route.campus_id, "students.manage", "setup.manage")
    await require_ops_campus(db, actor, dst_route.campus_id, "students.manage", "setup.manage")
    await _require_student_in_scope(db, actor, src.student_id, "students.manage", "setup.manage")
    if dst_route.status != "active":
        raise HTTPException(status_code=409, detail="Cannot transfer student to an inactive route")

    today = await school_local_today(db, sid)
    eff = body.effective_date or today
    if eff > today:
        raise HTTPException(
            status_code=422,
            detail="Scheduled future transfers are not yet supported. Choose today's school date or an earlier date.",
        )
    if eff < src.starts_on:
        raise HTTPException(
            status_code=422,
            detail="Transfer date cannot precede the current assignment start date.",
        )

    if dst_route.seating_capacity is not None:
        occupied = await _active_rider_count(db, sid, dst_route.id, include_scheduled=True)
        if occupied >= dst_route.seating_capacity:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"{dst_route.route_name} is full "
                    f"({occupied} / {dst_route.seating_capacity} seats occupied)."
                ),
            )

    src_end = max(src.starts_on, eff - timedelta(days=1)) if eff > src.starts_on else eff

    src.status = "ended"
    src.ends_on = src_end
    src.end_reason = (body.reason or f"Transferred to {dst_route.route_name}").strip()
    src.transferred_to_route_id = dst_route.id

    new_stop = body.new_stop_name.strip()
    new_rider = TransportRider(
        school_id=sid,
        route_id=dst_route.id,
        student_id=src.student_id,
        stop_name=new_stop,
        starts_on=eff,
        status="active",
    )
    db.add(new_rider)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.rider_transferred",
        target_type="transport_rider",
        target_id=str(new_rider.id),
        metadata={
            "previous_rider_id": str(src.id),
            "from_route_id": str(src.route_id),
            "to_route_id": str(dst_route.id),
            "student_id": str(src.student_id),
            "new_stop": new_stop,
            "effective_date": str(eff),
            "reason": src.end_reason,
        },
    )
    return (await _hydrate_riders(db, sid, [new_rider]))[0]


async def end_transport_rider(
    db: AsyncSession,
    actor: TenantContext,
    rider_id: uuid.UUID,
    body: s.TransportRiderEndRequest | None = None,
) -> s.TransportRiderOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    row = await db.scalar(
        select(TransportRider)
        .where(TransportRider.school_id == sid, TransportRider.id == rider_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport rider not found")
    if row.status == "ended":
        raise HTTPException(status_code=409, detail="This rider assignment is already ended")
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == row.route_id)
    )
    if route is not None:
        await require_ops_campus(db, actor, route.campus_id, "students.manage", "setup.manage")
    await _require_student_in_scope(db, actor, row.student_id, "students.manage", "setup.manage")

    today = await school_local_today(db, sid)
    ends_on = body.ends_on if body and body.ends_on else today
    if ends_on > today:
        raise HTTPException(
            status_code=422,
            detail="Scheduled future removals are not yet supported. Choose today's school date or an earlier date.",
        )
    if ends_on < row.starts_on:
        raise HTTPException(
            status_code=422,
            detail="End date cannot precede the assignment start date.",
        )

    row.status = "ended"
    row.ends_on = ends_on
    row.end_reason = body.reason.strip() if body and body.reason and body.reason.strip() else "Removed from route"
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.rider_ended",
        target_type="transport_rider",
        target_id=str(row.id),
        metadata={
            "route_id": str(row.route_id),
            "student_id": str(row.student_id),
            "ends_on": str(row.ends_on),
            "reason": row.end_reason,
        },
    )
    return (await _hydrate_riders(db, sid, [row]))[0]


async def cancel_scheduled_rider(
    db: AsyncSession,
    actor: TenantContext,
    rider_id: uuid.UUID,
    body: s.TransportRiderEndRequest | None = None,
) -> s.TransportRiderOut:
    """Cancel a future scheduled assignment, releasing its reserved seat and preserving history."""
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)
    row = await db.scalar(
        select(TransportRider)
        .where(TransportRider.school_id == sid, TransportRider.id == rider_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Transport rider assignment not found")
    if row.status != "active":
        raise HTTPException(status_code=409, detail="This rider assignment is already ended")
    today = await school_local_today(db, sid)
    if row.starts_on <= today:
        raise HTTPException(
            status_code=409,
            detail="Only future scheduled assignments can be cancelled. Use Remove Student for active assignments.",
        )
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == row.route_id)
    )
    if route is not None:
        await require_ops_campus(db, actor, route.campus_id, "students.manage", "setup.manage")
    await _require_student_in_scope(db, actor, row.student_id, "students.manage", "setup.manage")

    row.status = "ended"
    row.ends_on = row.starts_on
    row.end_reason = (
        body.reason.strip() if body and body.reason and body.reason.strip() else "Scheduled assignment cancelled"
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.rider_cancelled",
        target_type="transport_rider",
        target_id=str(row.id),
        metadata={
            "route_id": str(row.route_id),
            "student_id": str(row.student_id),
            "starts_on": str(row.starts_on),
            "reason": row.end_reason,
        },
    )
    return (await _hydrate_riders(db, sid, [row]))[0]


async def send_transport_delay_alert(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID, body: s.TransportDelayAlertRequest
) -> s.TransportDelayAlertOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_transport(db, sid)

    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    await require_ops_campus(db, actor, route.campus_id, "students.manage", "setup.manage")

    idem = body.idempotency_key.strip() if body.idempotency_key and body.idempotency_key.strip() else None
    if idem:
        existing = await db.scalar(
            select(TransportDelayAlert).where(
                TransportDelayAlert.school_id == sid,
                TransportDelayAlert.route_id == route_id,
                TransportDelayAlert.idempotency_key == idem,
            )
        )
        if existing is not None:
            return s.TransportDelayAlertOut(
                id=existing.id,
                route_id=existing.route_id,
                delay_minutes=existing.delay_minutes,
                message=existing.message,
                notified_student_ids=[],
                recipient_student_count=existing.recipient_student_count,
                recipient_guardian_count=existing.recipient_guardian_count,
                skipped_count=existing.skipped_count,
                delivery_status=existing.delivery_status,
                sent_at=existing.sent_at,
            )

    today = await school_local_today(db, sid)
    now = datetime.now(UTC)
    campuses = await allowed_campuses_for_ops(db, actor, "students.manage", "setup.manage")
    rider_stmt = select(TransportRider).where(
        TransportRider.school_id == sid,
        TransportRider.route_id == route_id,
        TransportRider.status == "active",
        TransportRider.starts_on <= today,
        or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
    )
    rider_stmt = _scope_riders(rider_stmt, sid, campuses)

    active_riders = list(await db.scalars(rider_stmt))
    student_ids = sorted({r.student_id for r in active_riders})
    notices: list[ParentNotice] = []
    seen_pairs: set[tuple[uuid.UUID, uuid.UUID]] = set()
    skipped = 0
    if student_ids:
        link_rows = (
            await db.execute(
                select(StudentGuardianLink, Guardian)
                .join(Guardian, and_(Guardian.school_id == sid, Guardian.id == StudentGuardianLink.guardian_id))
                .where(
                    StudentGuardianLink.school_id == sid,
                    StudentGuardianLink.student_id.in_(student_ids),
                    StudentGuardianLink.verification_status == "verified",
                    StudentGuardianLink.revoked_at.is_(None),
                )
            )
        ).all()
        for link, guardian in link_rows:
            if link.expires_at is not None and link.expires_at < now:
                skipped += 1
                continue
            if not link.can_receive_alerts:
                skipped += 1
                continue
            pair = (guardian.id, link.student_id)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            notices.append(ParentNotice(guardian_id=guardian.id, body=body.message.strip(), student_id=link.student_id))

    delivery_status = "delivered" if notices else "skipped"
    alert = TransportDelayAlert(
        school_id=sid,
        route_id=route_id,
        delay_minutes=body.delay_minutes,
        message=body.message.strip(),
        idempotency_key=idem,
        recipient_student_count=len(student_ids),
        recipient_guardian_count=len(notices),
        skipped_count=skipped,
        delivery_status=delivery_status,
        sent_by_user_id=actor.user_id,
    )
    try:
        async with db.begin_nested():
            db.add(alert)
            await db.flush()
    except IntegrityError:
        if idem:
            existing = await db.scalar(
                select(TransportDelayAlert).where(
                    TransportDelayAlert.school_id == sid,
                    TransportDelayAlert.route_id == route_id,
                    TransportDelayAlert.idempotency_key == idem,
                )
            )
            if existing is not None:
                return s.TransportDelayAlertOut(
                    id=existing.id,
                    route_id=existing.route_id,
                    delay_minutes=existing.delay_minutes,
                    message=existing.message,
                    notified_student_ids=[],
                    recipient_student_count=existing.recipient_student_count,
                    recipient_guardian_count=existing.recipient_guardian_count,
                    skipped_count=existing.skipped_count,
                    delivery_status=existing.delivery_status,
                    sent_at=existing.sent_at,
                )
        raise

    if notices:
        await send_notice(
            db,
            sid,
            ("transport_delay", alert.id),
            f"Transport Delay: {route.route_name} ({route.vehicle_no})",
            parents=notices,
        )

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="operations.transport.delay_alert",
        target_type="transport_route",
        target_id=str(route_id),
        metadata={
            "alert_id": str(alert.id),
            "delay_minutes": body.delay_minutes,
            "student_count": len(student_ids),
            "guardian_count": len(notices),
            "skipped_count": skipped,
            "delivery_status": delivery_status,
        },
    )
    return s.TransportDelayAlertOut(
        id=alert.id,
        route_id=route_id,
        delay_minutes=alert.delay_minutes,
        message=alert.message,
        notified_student_ids=student_ids,
        recipient_student_count=len(student_ids),
        recipient_guardian_count=len(notices),
        skipped_count=skipped,
        delivery_status=delivery_status,
        sent_at=alert.sent_at,
    )


async def list_transport_delay_alerts(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID
) -> list[s.TransportDelayAlertOut]:
    sid = actor.school_id
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    campuses = await allowed_campuses_for_ops(db, actor, "students.read", "students.manage", "setup.manage")
    if campuses is not None and route.campus_id is not None and route.campus_id not in campuses:
        raise HTTPException(status_code=403, detail="This route is outside your authorised campuses")
    rows = list(
        await db.scalars(
            select(TransportDelayAlert)
            .where(TransportDelayAlert.school_id == sid, TransportDelayAlert.route_id == route_id)
            .order_by(TransportDelayAlert.sent_at.desc())
            .limit(30)
        )
    )
    return [
        s.TransportDelayAlertOut(
            id=a.id,
            route_id=a.route_id,
            delay_minutes=a.delay_minutes,
            message=a.message,
            recipient_student_count=a.recipient_student_count,
            recipient_guardian_count=a.recipient_guardian_count,
            skipped_count=a.skipped_count,
            delivery_status=a.delivery_status,
            sent_at=a.sent_at,
        )
        for a in rows
    ]


async def get_transport_route_print_data(
    db: AsyncSession, actor: TenantContext, route_id: uuid.UUID
) -> s.TransportRoutePrintOut:
    sid = actor.school_id
    route = await db.scalar(
        select(TransportRoute).where(TransportRoute.school_id == sid, TransportRoute.id == route_id)
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Transport route not found")
    school = await db.get(School, sid)
    # Include ALL current passengers (no silent 300-row cap)
    riders = await list_route_riders(
        db, actor, route_id, include_history=False, current_only=True, limit=None
    )
    riders.sort(key=lambda r: (r.stop_name.lower(), r.student_name.lower()))
    today = await school_local_today(db, sid)
    return s.TransportRoutePrintOut(
        school_name=school.name if school else "",
        route_name=route.route_name,
        vehicle_no=route.vehicle_no,
        driver_name=route.driver_name,
        print_date=today,
        total_students=len(riders),
        seating_capacity=route.seating_capacity,
        riders=[
            s.TransportPrintRiderOut(
                serial_no=i,
                student_name=r.student_name,
                admission_no=r.admission_no,
                class_name=r.class_name,
                section_name=r.section_name,
                stop_name=r.stop_name,
            )
            for i, r in enumerate(riders, start=1)
        ],
    )


async def list_transport_fee_rules(
    db: AsyncSession, actor: TenantContext
) -> list[s.TransportFeeRuleOptionOut]:
    rows = list(
        await db.scalars(
            select(FeeRule)
            .where(FeeRule.school_id == actor.school_id)
            .order_by(FeeRule.name.asc())
        )
    )
    return [
        s.TransportFeeRuleOptionOut(
            id=fr.id,
            name=fr.name,
            amount_paisa=fr.amount_paisa,
            frequency=fr.billing_frequency,
        )
        for fr in rows
    ]


async def get_family_child_transport(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> s.FamilyChildTransportOut | None:
    """Return ONLY the linked child's active route details and alerts addressed to THIS guardian & child."""
    sid = actor.school_id
    now = datetime.now(UTC)
    link_row = (
        await db.execute(
            select(StudentGuardianLink, Student, Guardian)
            .join(Guardian, and_(Guardian.school_id == sid, Guardian.id == StudentGuardianLink.guardian_id))
            .join(Student, and_(Student.school_id == sid, Student.id == StudentGuardianLink.student_id))
            .where(
                Guardian.user_id == actor.user_id,
                StudentGuardianLink.school_id == sid,
                StudentGuardianLink.student_id == student_id,
                StudentGuardianLink.verification_status == "verified",
                StudentGuardianLink.revoked_at.is_(None),
            )
        )
    ).first()
    if link_row is None:
        raise HTTPException(status_code=403, detail="Verified guardian link required for this student")
    link, student, guardian = link_row
    if link.expires_at is not None and link.expires_at < now:
        raise HTTPException(status_code=403, detail="Guardian link has expired")

    today = await school_local_today(db, sid)
    rider_row = (
        await db.execute(
            select(TransportRider, TransportRoute)
            .join(TransportRoute, and_(TransportRoute.school_id == sid, TransportRoute.id == TransportRider.route_id))
            .where(
                TransportRider.school_id == sid,
                TransportRider.student_id == student_id,
                TransportRider.status == "active",
                TransportRider.starts_on <= today,
                or_(TransportRider.ends_on.is_(None), TransportRider.ends_on >= today),
            )
            .limit(1)
        )
    ).first()
    if rider_row is None:
        return None
    rider, route = rider_row

    alerts: list[TransportDelayAlert] = []
    if link.can_receive_alerts:
        # Return ONLY delay alerts actually dispatched to THIS guardian & child via NotificationDelivery/OutboxEvent
        matched_ids = (
            select(OutboxEvent.aggregate_id)
            .join(
                NotificationDelivery,
                and_(
                    NotificationDelivery.school_id == sid,
                    NotificationDelivery.outbox_event_id == OutboxEvent.id,
                ),
            )
            .where(
                OutboxEvent.school_id == sid,
                OutboxEvent.event_type == "school.notice",
                OutboxEvent.aggregate_type == "transport_delay",
                NotificationDelivery.guardian_id == guardian.id,
                NotificationDelivery.student_id == student_id,
            )
        )
        raw_ids = [val for val in await db.scalars(matched_ids) if val]
        alert_uuids: list[uuid.UUID] = []
        for raw in raw_ids:
            try:
                alert_uuids.append(uuid.UUID(raw))
            except ValueError:
                continue
        if alert_uuids:
            alerts = list(
                await db.scalars(
                    select(TransportDelayAlert)
                    .where(
                        TransportDelayAlert.school_id == sid,
                        TransportDelayAlert.route_id == route.id,
                        TransportDelayAlert.id.in_(alert_uuids),
                    )
                    .order_by(TransportDelayAlert.sent_at.desc())
                    .limit(10)
                )
            )

    return s.FamilyChildTransportOut(
        student_id=student.id,
        student_name=student.full_name,
        route_id=route.id,
        route_name=route.route_name,
        vehicle_no=route.vehicle_no,
        driver_name=route.driver_name,
        stop_name=rider.stop_name,
        starts_on=rider.starts_on,
        recent_delay_alerts=[
            s.FamilyTransportAlertOut(
                id=a.id,
                delay_minutes=a.delay_minutes,
                message=a.message,
                sent_at=a.sent_at,
            )
            for a in alerts
        ],
    )
