import uuid
from datetime import UTC, date, datetime, time

from fastapi import HTTPException
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.timetable import schemas as s
from app.modules.timetable.models import (
    CoverAssignment,
    SchoolPeriod,
    SchoolRoom,
    TimetableDraftRun,
    TimetableDraftSlot,
    TimetableSlot,
)


def _dates_overlap(a_start: date, a_end: date | None, b_start: date, b_end: date | None) -> bool:
    if a_end is not None and b_start > a_end:
        return False
    if b_end is not None and a_start > b_end:
        return False
    return True


async def create_room(db: AsyncSession, actor: TenantContext, body: s.RoomCreate) -> SchoolRoom:
    row = SchoolRoom(school_id=actor.school_id, name=body.name, capacity=body.capacity)
    db.add(row)
    await db.flush()
    return row


async def list_rooms(db: AsyncSession, school_id: uuid.UUID) -> list[SchoolRoom]:
    return list(await db.scalars(select(SchoolRoom).where(SchoolRoom.school_id == school_id)))


async def create_period(db: AsyncSession, actor: TenantContext, body: s.PeriodCreate) -> SchoolPeriod:
    if body.ends_at <= body.starts_at:
        raise HTTPException(status_code=422, detail="Period end time must be after start time")
    row = SchoolPeriod(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def list_periods(db: AsyncSession, school_id: uuid.UUID) -> list[SchoolPeriod]:
    return list(
        await db.scalars(
            select(SchoolPeriod)
            .where(SchoolPeriod.school_id == school_id)
            .order_by(SchoolPeriod.starts_at.asc())
        )
    )


async def publish_timetable_slot(
    db: AsyncSession, actor: TenantContext, body: s.TimetableSlotCreate
) -> TimetableSlot:
    sid = actor.school_id
    candidates = list(
        await db.scalars(
            select(TimetableSlot)
            .where(
                TimetableSlot.school_id == sid,
                TimetableSlot.day_of_week == body.day_of_week,
                TimetableSlot.period_id == body.period_id,
                TimetableSlot.status == "published",
                or_(
                    TimetableSlot.staff_id == body.staff_id,
                    TimetableSlot.room_id == body.room_id,
                    TimetableSlot.section_id == body.section_id,
                ),
            )
            .with_for_update()
        )
    )
    for existing in candidates:
        if _dates_overlap(
            existing.effective_from, existing.effective_to, body.effective_from, body.effective_to
        ):
            raise HTTPException(
                status_code=409,
                detail="Timetable clash: teacher, room, or section is already booked for this period",
            )

    slot = TimetableSlot(school_id=sid, status="published", **body.model_dump())
    db.add(slot)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="timetable.slot.published",
        target_type="timetable_slot",
        target_id=str(slot.id),
    )
    return slot


async def list_timetable_slots(db: AsyncSession, school_id: uuid.UUID) -> list[TimetableSlot]:
    return list(
        await db.scalars(
            select(TimetableSlot)
            .where(TimetableSlot.school_id == school_id, TimetableSlot.status == "published")
            .order_by(TimetableSlot.day_of_week.asc())
        )
    )


async def assign_cover(
    db: AsyncSession, actor: TenantContext, body: s.CoverAssignRequest
) -> CoverAssignment:
    sid = actor.school_id
    slot = await db.scalar(
        select(TimetableSlot).where(
            TimetableSlot.school_id == sid, TimetableSlot.id == body.timetable_slot_id
        )
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="Timetable slot not found")
    if body.substitute_staff_id == slot.staff_id:
        raise HTTPException(status_code=422, detail="Substitute cannot be the absent teacher")

    busy = await db.scalar(
        select(TimetableSlot)
        .where(
            TimetableSlot.school_id == sid,
            TimetableSlot.day_of_week == slot.day_of_week,
            TimetableSlot.period_id == slot.period_id,
            TimetableSlot.staff_id == body.substitute_staff_id,
            TimetableSlot.status == "published",
        )
        .with_for_update()
    )
    if busy is not None:
        raise HTTPException(
            status_code=409,
            detail="Selected substitute teacher has a conflicting class during this period",
        )

    expires_at = datetime.combine(body.cover_date, time(23, 59, 59), tzinfo=UTC)
    cover = CoverAssignment(
        school_id=sid,
        timetable_slot_id=slot.id,
        cover_date=body.cover_date,
        absent_staff_id=slot.staff_id,
        substitute_staff_id=body.substitute_staff_id,
        status="active",
        access_expires_at=expires_at,
    )
    db.add(cover)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="timetable.cover.assigned",
        target_type="cover_assignment",
        target_id=str(cover.id),
        metadata={"substitute_staff_id": str(body.substitute_staff_id)},
    )
    return cover


async def cancel_cover(
    db: AsyncSession, actor: TenantContext, cover_id: uuid.UUID
) -> CoverAssignment:
    row = await db.scalar(
        select(CoverAssignment).where(
            CoverAssignment.school_id == actor.school_id, CoverAssignment.id == cover_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Cover assignment not found")
    row.status = "cancelled"
    row.access_expires_at = datetime.now(UTC)
    await db.flush()
    return row


def has_active_cover_access(cover: CoverAssignment, now: datetime | None = None) -> bool:
    """Return True only when cover is active and not expired."""
    check_time = now or datetime.now(UTC)
    return cover.status == "active" and cover.access_expires_at >= check_time


async def list_covers(db: AsyncSession, school_id: uuid.UUID) -> list[CoverAssignment]:
    return list(
        await db.scalars(
            select(CoverAssignment)
            .where(CoverAssignment.school_id == school_id)
            .order_by(CoverAssignment.cover_date.desc())
        )
    )


async def generate_schedule_draft(
    db: AsyncSession, actor: TenantContext, body: s.ScheduleGenerateRequest
) -> s.ScheduleDraftOut:
    """Constraint-based draft generator preserving manual overrides and flagging infeasible slots."""
    sid = actor.school_id
    periods = await list_periods(db, sid)
    rooms = await list_rooms(db, sid)
    if not periods or not rooms:
        raise HTTPException(status_code=422, detail="Configure at least one period and room first")

    run: TimetableDraftRun | None = None
    manual_slots: list[TimetableDraftSlot] = []
    if body.draft_run_id:
        run = await db.scalar(
            select(TimetableDraftRun).where(
                TimetableDraftRun.school_id == sid, TimetableDraftRun.id == body.draft_run_id
            )
        )
        if run:
            manual_slots = list(
                await db.scalars(
                    select(TimetableDraftSlot).where(
                        TimetableDraftSlot.school_id == sid,
                        TimetableDraftSlot.draft_run_id == run.id,
                        TimetableDraftSlot.is_manual_override.is_(True),
                    )
                )
            )
            await db.execute(
                delete(TimetableDraftSlot).where(
                    TimetableDraftSlot.school_id == sid,
                    TimetableDraftSlot.draft_run_id == run.id,
                    TimetableDraftSlot.is_manual_override.is_(False),
                )
            )

    if run is None:
        run = TimetableDraftRun(
            school_id=sid,
            title=body.title,
            status="draft",
            created_by_user_id=actor.user_id,
        )
        db.add(run)
        await db.flush()

    busy_staff: set[tuple[int, uuid.UUID, uuid.UUID]] = set()
    busy_room: set[tuple[int, uuid.UUID, uuid.UUID]] = set()
    busy_section: set[tuple[int, uuid.UUID, uuid.UUID]] = set()
    for ms in manual_slots:
        busy_staff.add((ms.day_of_week, ms.period_id, ms.staff_id))
        busy_room.add((ms.day_of_week, ms.period_id, ms.room_id))
        busy_section.add((ms.day_of_week, ms.period_id, ms.section_id))

    generated: list[TimetableDraftSlot] = list(manual_slots)
    infeasible: list[dict] = []

    for req in body.requirements:
        placed = sum(
            1
            for ms in manual_slots
            if ms.section_id == req.section_id and ms.subject_id == req.subject_id
        )
        while placed < req.periods_per_week:
            found = False
            for d in body.days:
                for p in periods:
                    if (d, p.id, req.staff_id) in busy_staff or (d, p.id, req.section_id) in busy_section:
                        continue
                    for rm in rooms:
                        if (d, p.id, rm.id) in busy_room:
                            continue
                        slot = TimetableDraftSlot(
                            school_id=sid,
                            draft_run_id=run.id,
                            day_of_week=d,
                            period_id=p.id,
                            section_id=req.section_id,
                            subject_id=req.subject_id,
                            staff_id=req.staff_id,
                            room_id=rm.id,
                            is_manual_override=False,
                        )
                        db.add(slot)
                        generated.append(slot)
                        busy_staff.add((d, p.id, req.staff_id))
                        busy_room.add((d, p.id, rm.id))
                        busy_section.add((d, p.id, req.section_id))
                        placed += 1
                        found = True
                        break
                    if found:
                        break
                if found:
                    break
            if not found:
                infeasible.append(
                    {
                        "section_id": str(req.section_id),
                        "subject_id": str(req.subject_id),
                        "staff_id": str(req.staff_id),
                        "unfilled_periods": req.periods_per_week - placed,
                    }
                )
                break

    run.infeasible_slots_json = infeasible
    await db.flush()
    return s.ScheduleDraftOut(
        id=run.id,
        title=run.title,
        status=run.status,
        infeasible_slots_json=run.infeasible_slots_json,
        slots=[
            s.DraftSlotOut(
                id=sl.id,
                day_of_week=sl.day_of_week,
                period_id=sl.period_id,
                section_id=sl.section_id,
                subject_id=sl.subject_id,
                staff_id=sl.staff_id,
                room_id=sl.room_id,
                is_manual_override=sl.is_manual_override,
            )
            for sl in generated
        ],
    )


async def publish_schedule_draft(
    db: AsyncSession, actor: TenantContext, draft_run_id: uuid.UUID
) -> s.ScheduleDraftOut:
    sid = actor.school_id
    run = await db.scalar(
        select(TimetableDraftRun).where(
            TimetableDraftRun.school_id == sid, TimetableDraftRun.id == draft_run_id
        )
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Schedule draft not found")
    slots = list(
        await db.scalars(
            select(TimetableDraftSlot).where(
                TimetableDraftSlot.school_id == sid, TimetableDraftSlot.draft_run_id == run.id
            )
        )
    )
    today = date.today()
    for sl in slots:
        await publish_timetable_slot(
            db,
            actor,
            s.TimetableSlotCreate(
                day_of_week=sl.day_of_week,
                period_id=sl.period_id,
                section_id=sl.section_id,
                subject_id=sl.subject_id,
                staff_id=sl.staff_id,
                room_id=sl.room_id,
                effective_from=today,
            ),
        )
    run.status = "published"
    run.approved_by_user_id = actor.user_id
    await db.flush()
    return s.ScheduleDraftOut(
        id=run.id,
        title=run.title,
        status=run.status,
        infeasible_slots_json=run.infeasible_slots_json,
        slots=[
            s.DraftSlotOut(
                id=sl.id,
                day_of_week=sl.day_of_week,
                period_id=sl.period_id,
                section_id=sl.section_id,
                subject_id=sl.subject_id,
                staff_id=sl.staff_id,
                room_id=sl.room_id,
                is_manual_override=sl.is_manual_override,
            )
            for sl in slots
        ],
    )
