import uuid
from datetime import UTC, date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import record_audit_event
from app.core.policy import campuses_in_scope, has_permission
from app.core.tenancy import TenantContext
from app.modules.setup.models import ClassLevel, Section, Subject
from app.modules.staff.models import StaffProfile
from app.modules.staff_ops.service import away_on
from app.modules.tenancy.models import SchoolYear
from app.modules.students.models import school_day
from app.modules.timetable import schemas as s
from app.modules.timetable.models import (
    CoverAssignment,
    SchoolPeriod,
    SchoolRoom,
    TimetableDraftRun,
    TimetableDraftSlot,
    TimetableSlot,
)


DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


async def _lock_timetable(db: AsyncSession, school_id: uuid.UUID) -> None:
    """Serialise timetable changes per school until the transaction ends.

    Row locks cannot stop two new lessons that do not exist yet from both
    passing the clash check.
    """
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"timetable:{school_id}", 0)))
    )


async def _flush_or_conflict(db: AsyncSession, detail: str) -> None:
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(status_code=409, detail=detail) from exc


def _dates_overlap(a_start: date, a_end: date | None, b_start: date, b_end: date | None) -> bool:
    if a_end is not None and b_start > a_end:
        return False
    if b_end is not None and a_start > b_end:
        return False
    return True


async def create_room(db: AsyncSession, actor: TenantContext, body: s.RoomCreate) -> SchoolRoom:
    from app.modules.operations.service import require_ops_campus

    campus_id = await require_ops_campus(db, actor, body.campus_id, "setup.manage", creating=True)
    row = SchoolRoom(school_id=actor.school_id, name=body.name.strip(), capacity=body.capacity, campus_id=campus_id)
    db.add(row)
    await _flush_or_conflict(db, "A room with that name already exists")
    return row


async def delete_room(db: AsyncSession, actor: TenantContext, room_id: uuid.UUID) -> None:
    row = await db.scalar(
        select(SchoolRoom).where(SchoolRoom.school_id == actor.school_id, SchoolRoom.id == room_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Room not found")
    if not await has_permission(db, actor, "setup.manage", campus_id=row.campus_id,
                                require_school_wide=row.campus_id is None):
        raise HTTPException(403, "You do not manage this room")
    await db.delete(row)
    await _flush_or_conflict(db, "This room is in use, so it cannot be deleted")


async def list_rooms(db: AsyncSession, school_id: uuid.UUID) -> list[SchoolRoom]:
    return list(await db.scalars(select(SchoolRoom).where(SchoolRoom.school_id == school_id).order_by(SchoolRoom.name)))


async def _check_period_times(
    db: AsyncSession, school_id: uuid.UUID, body: s.PeriodCreate, exclude: uuid.UUID | None = None
) -> None:
    if body.ends_at <= body.starts_at:
        raise HTTPException(status_code=422, detail="Period end time must be after start time")
    # Clashes are checked per period, so two periods must never share a minute.
    for other in await list_periods(db, school_id):
        if (
            other.id != exclude
            and body.starts_at < other.ends_at
            and other.starts_at < body.ends_at
        ):
            raise HTTPException(status_code=409, detail=f"These times overlap {other.label}")


async def create_period(db: AsyncSession, actor: TenantContext, body: s.PeriodCreate) -> SchoolPeriod:
    await _lock_timetable(db, actor.school_id)
    await _check_period_times(db, actor.school_id, body)
    row = SchoolPeriod(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await _flush_or_conflict(db, "A period with that code already exists")
    return row


async def _get_period(
    db: AsyncSession, actor: TenantContext, period_id: uuid.UUID
) -> SchoolPeriod:
    row = await db.scalar(
        select(SchoolPeriod).where(
            SchoolPeriod.school_id == actor.school_id, SchoolPeriod.id == period_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Period not found")
    return row


async def update_period(
    db: AsyncSession, actor: TenantContext, period_id: uuid.UUID, body: s.PeriodCreate
) -> SchoolPeriod:
    await _lock_timetable(db, actor.school_id)
    row = await _get_period(db, actor, period_id)
    await _check_period_times(db, actor.school_id, body, exclude=row.id)
    for field, value in body.model_dump().items():
        setattr(row, field, value)
    await _flush_or_conflict(db, "A period with that code already exists")
    return row


async def delete_period(db: AsyncSession, actor: TenantContext, period_id: uuid.UUID) -> None:
    await db.delete(await _get_period(db, actor, period_id))
    await _flush_or_conflict(db, "This period has lessons, so it cannot be deleted")


async def list_periods(db: AsyncSession, school_id: uuid.UUID) -> list[SchoolPeriod]:
    return list(
        await db.scalars(
            select(SchoolPeriod)
            .where(SchoolPeriod.school_id == school_id)
            .order_by(SchoolPeriod.starts_at.asc())
        )
    )


async def _refuse_clash(
    db: AsyncSession, slot: TimetableSlot, *, exclude: uuid.UUID | None = None
) -> None:
    """A teacher, room or section can be in only one lesson at a time."""
    room_campus = await db.scalar(select(SchoolRoom.campus_id).where(
        SchoolRoom.school_id == slot.school_id, SchoolRoom.id == slot.room_id))
    if room_campus and room_campus != await db.scalar(select(Section.campus_id).where(
        Section.school_id == slot.school_id, Section.id == slot.section_id)):
        raise HTTPException(422, "Choose a room on the section's campus")
    rows = await db.execute(
        select(TimetableSlot, StaffProfile.full_name, Section.name, SchoolRoom.name, SchoolPeriod.label)
        .join(StaffProfile, StaffProfile.id == TimetableSlot.staff_id)
        .join(Section, Section.id == TimetableSlot.section_id)
        .join(SchoolRoom, SchoolRoom.id == TimetableSlot.room_id)
        .join(SchoolPeriod, SchoolPeriod.id == TimetableSlot.period_id)
        .where(
            TimetableSlot.school_id == slot.school_id,
            TimetableSlot.day_of_week == slot.day_of_week,
            TimetableSlot.period_id == slot.period_id,
            TimetableSlot.status == "published",
            or_(
                TimetableSlot.staff_id == slot.staff_id,
                TimetableSlot.room_id == slot.room_id,
                TimetableSlot.section_id == slot.section_id,
            ),
        )
    )
    for other, teacher, section, room, period in rows:
        if other.id == exclude or not _dates_overlap(
            other.effective_from, other.effective_to, slot.effective_from, slot.effective_to
        ):
            continue
        if other.section_id == slot.section_id:
            reason = f"{section} already has a lesson"
        elif other.staff_id == slot.staff_id:
            reason = f"{teacher} is already teaching {section}"
        else:
            reason = f"{room} is already used by {section}"
        raise HTTPException(
            status_code=409,
            detail=f"Timetable clash: {reason} on {DAY_NAMES[slot.day_of_week - 1]}, {period}",
        )


async def _audit_slot(
    db: AsyncSession, actor: TenantContext, action: str, slot: TimetableSlot
) -> None:
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"timetable.slot.{action}",
        target_type="timetable_slot",
        target_id=str(slot.id),
    )


async def _require_section(
    db: AsyncSession, actor: TenantContext, section_id: uuid.UUID
) -> Section:
    section = await db.scalar(
        select(Section).where(Section.school_id == actor.school_id, Section.id == section_id)
    )
    if section is None:
        raise HTTPException(status_code=404, detail="Section not found")
    # A manager of one campus must not edit another campus's timetable.
    if not await has_permission(db, actor, "setup.manage", campus_id=section.campus_id):
        raise HTTPException(status_code=403, detail="You do not manage this section's campus")
    return section


async def _require_active_teacher(
    db: AsyncSession, actor: TenantContext, staff_id: uuid.UUID
) -> None:
    active = await db.scalar(
        select(StaffProfile.id).where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.id == staff_id,
            StaffProfile.status == "active",
        )
    )
    if active is None:
        raise HTTPException(status_code=404, detail="Teacher not found or no longer active")


async def publish_timetable_slot(
    db: AsyncSession, actor: TenantContext, body: s.TimetableSlotCreate
) -> TimetableSlot:
    await _lock_timetable(db, actor.school_id)
    await _require_section(db, actor, body.section_id)
    slot = TimetableSlot(school_id=actor.school_id, status="published", **body.model_dump())
    await _refuse_clash(db, slot)
    db.add(slot)
    await _flush_or_conflict(db, "Unknown period, section, subject, teacher or room")
    await _audit_slot(db, actor, "published", slot)
    return slot


async def publish_weekly_slots(
    db: AsyncSession, actor: TenantContext, body: s.WeeklySlotCreate
) -> list[TimetableSlot]:
    """Add one lesson on every chosen day, or on none of them if any day clashes."""
    section = await _require_section(db, actor, body.section_id)
    await _require_active_teacher(db, actor, body.staff_id)
    year = await db.scalar(
        select(SchoolYear).where(
            SchoolYear.school_id == actor.school_id, SchoolYear.id == section.school_year_id
        )
    )
    today = await db.scalar(select(school_day(actor.school_id)))
    if year is None or year.ends_on < today:
        raise HTTPException(status_code=422, detail="This section's school year has ended")
    lesson = body.model_dump(exclude={"days"})
    return [
        await publish_timetable_slot(
            db,
            actor,
            s.TimetableSlotCreate(
                **lesson,
                day_of_week=day,
                effective_from=max(today, year.starts_on),
                effective_to=year.ends_on,
            ),
        )
        for day in body.days
    ]


async def _editable_slot(
    db: AsyncSession, actor: TenantContext, slot_id: uuid.UUID, today: date
) -> TimetableSlot:
    slot = await db.scalar(
        select(TimetableSlot).where(
            TimetableSlot.school_id == actor.school_id,
            TimetableSlot.id == slot_id,
            TimetableSlot.status == "published",
        )
    )
    if slot is None or (slot.effective_to is not None and slot.effective_to < today):
        raise HTTPException(status_code=404, detail="This lesson is no longer on the timetable")
    await _require_section(db, actor, slot.section_id)
    return slot


async def _end_slot(db: AsyncSession, slot: TimetableSlot, today: date) -> None:
    """Take a lesson off from today, keeping the record of days already taught."""
    if slot.effective_from >= today:
        await db.delete(slot)
        return
    slot.effective_to = today - timedelta(days=1)
    await db.execute(
        update(CoverAssignment)
        .where(
            CoverAssignment.school_id == slot.school_id,
            CoverAssignment.timetable_slot_id == slot.id,
            CoverAssignment.cover_date >= today,
            CoverAssignment.status == "active",
        )
        .values(status="cancelled", access_expires_at=datetime.now(UTC))
    )


async def update_timetable_slot(
    db: AsyncSession, actor: TenantContext, slot_id: uuid.UUID, body: s.TimetableSlotUpdate
) -> TimetableSlot:
    await _lock_timetable(db, actor.school_id)
    today = await db.scalar(select(school_day(actor.school_id)))
    slot = await _editable_slot(db, actor, slot_id, today)
    await _require_active_teacher(db, actor, body.staff_id)
    changed = TimetableSlot(
        school_id=slot.school_id,
        day_of_week=slot.day_of_week,
        period_id=slot.period_id,
        section_id=slot.section_id,
        effective_from=max(today, slot.effective_from),
        effective_to=slot.effective_to,
        status="published",
        **body.model_dump(),
    )
    await _refuse_clash(db, changed, exclude=slot.id)
    await _end_slot(db, slot, today)
    db.add(changed)
    await _flush_or_conflict(db, "Unknown subject, teacher or room")
    await _audit_slot(db, actor, "changed", changed)
    return changed


async def remove_timetable_slot(
    db: AsyncSession, actor: TenantContext, slot_id: uuid.UUID
) -> None:
    await _lock_timetable(db, actor.school_id)
    today = await db.scalar(select(school_day(actor.school_id)))
    slot = await _editable_slot(db, actor, slot_id, today)
    await _audit_slot(db, actor, "removed", slot)
    await _end_slot(db, slot, today)
    await db.flush()


async def get_own_timetable(db: AsyncSession, actor: TenantContext) -> s.TeacherTimetableOut:
    """The caller's lessons, found from their own membership and nothing they send."""
    today = await db.scalar(select(school_day(actor.school_id)))
    staff_id = await db.scalar(
        select(StaffProfile.id).where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.membership_id == actor.membership_id,
            StaffProfile.status == "active",
        )
    )
    entries: list[s.TeacherTimetableEntry] = []
    if staff_id is not None:
        rows = await db.execute(
            select(TimetableSlot, ClassLevel.name, Section.name, Subject.name, SchoolRoom.name)
            .join(Section, Section.id == TimetableSlot.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .join(Subject, Subject.id == TimetableSlot.subject_id)
            .join(SchoolRoom, SchoolRoom.id == TimetableSlot.room_id)
            .where(
                TimetableSlot.school_id == actor.school_id,
                TimetableSlot.staff_id == staff_id,
                TimetableSlot.status == "published",
                # Lessons that start later are included, so a timetable made
                # before the school year opens is visible straight away.
                or_(TimetableSlot.effective_to.is_(None), TimetableSlot.effective_to >= today),
            )
            .order_by(TimetableSlot.day_of_week, TimetableSlot.effective_from)
        )
        entries = [
            s.TeacherTimetableEntry(
                id=slot.id,
                day_of_week=slot.day_of_week,
                period_id=slot.period_id,
                class_name=class_name,
                section_name=section_name,
                subject_name=subject_name,
                room_name=room_name,
                effective_from=slot.effective_from,
                effective_to=slot.effective_to,
            )
            for slot, class_name, section_name, subject_name, room_name in rows
        ]
    periods = await list_periods(db, actor.school_id)
    return s.TeacherTimetableOut(
        today=today,
        staff_profile_id=staff_id,
        periods=[s.PeriodOut.model_validate(p, from_attributes=True) for p in periods],
        entries=entries,
    )


async def list_timetable_slots(db: AsyncSession, school_id: uuid.UUID) -> list[TimetableSlot]:
    return list(
        await db.scalars(
            select(TimetableSlot)
            .where(TimetableSlot.school_id == school_id, TimetableSlot.status == "published")
            .order_by(TimetableSlot.day_of_week.asc())
        )
    )


def _taught_on(school_id: uuid.UUID, day: date):
    """Limits a TimetableSlot query to the lessons that really take place that day."""
    return (
        TimetableSlot.school_id == school_id,
        TimetableSlot.status == "published",
        TimetableSlot.day_of_week == day.isoweekday(),
        TimetableSlot.effective_from <= day,
        or_(TimetableSlot.effective_to.is_(None), TimetableSlot.effective_to >= day),
    )


async def _busy_on(db: AsyncSession, school_id: uuid.UUID, day: date) -> set[tuple[uuid.UUID, uuid.UUID]]:
    """Every (period, teacher) already taken that day, by a lesson of their own or by cover."""
    own = await db.execute(select(TimetableSlot.period_id, TimetableSlot.staff_id).where(*_taught_on(school_id, day)))
    covering = await db.execute(
        select(TimetableSlot.period_id, CoverAssignment.substitute_staff_id)
        .join(TimetableSlot, TimetableSlot.id == CoverAssignment.timetable_slot_id)
        .where(
            CoverAssignment.school_id == school_id,
            CoverAssignment.cover_date == day,
            CoverAssignment.status == "active",
        )
    )
    return {(period, staff) for rows in (own, covering) for period, staff in rows}


async def cover_day(db: AsyncSession, actor: TenantContext, day: date | None) -> s.CoverDayOut:
    """The lessons of everyone away that day, each with its substitute or the teachers who are free."""
    sid = actor.school_id
    today = await db.scalar(select(school_day(sid)))
    day = day or today
    away = await away_on(db, sid, day)
    stmt = (
        select(TimetableSlot, SchoolPeriod, ClassLevel.name, Section, Subject.name, StaffProfile.full_name)
        .join(SchoolPeriod, SchoolPeriod.id == TimetableSlot.period_id)
        .join(Section, Section.id == TimetableSlot.section_id)
        .join(ClassLevel, ClassLevel.id == Section.class_level_id)
        .join(Subject, Subject.id == TimetableSlot.subject_id)
        .join(StaffProfile, StaffProfile.id == TimetableSlot.staff_id)
        .where(*_taught_on(sid, day), TimetableSlot.staff_id.in_(list(away)))
        .order_by(SchoolPeriod.starts_at, StaffProfile.full_name)
    )
    campuses = await campuses_in_scope(db, actor, "staff.read")
    if campuses is not None:
        stmt = stmt.where(Section.campus_id.in_(campuses))
    busy = await _busy_on(db, sid, day)
    people = list(
        await db.scalars(
            select(StaffProfile)
            .where(StaffProfile.school_id == sid, StaffProfile.status == "active")
            .order_by(StaffProfile.full_name, StaffProfile.id)
        )
    )
    covers = {
        slot_id: (cover_id, name)
        for slot_id, cover_id, name in await db.execute(
            select(CoverAssignment.timetable_slot_id, CoverAssignment.id, StaffProfile.full_name)
            .join(StaffProfile, StaffProfile.id == CoverAssignment.substitute_staff_id)
            .where(
                CoverAssignment.school_id == sid,
                CoverAssignment.cover_date == day,
                CoverAssignment.status == "active",
            )
        )
    }
    lessons = []
    for slot, period, class_name, section, subject_name, teacher_name in await db.execute(stmt):
        cover_id, substitute = covers.get(slot.id, (None, None))
        lessons.append(
            s.CoverLesson(
                timetable_slot_id=slot.id,
                period_label=period.label,
                starts_at=period.starts_at,
                ends_at=period.ends_at,
                class_name=f"{class_name} - {section.name}",
                subject_name=subject_name,
                teacher_name=teacher_name,
                reason=away[slot.staff_id],
                cover_id=cover_id,
                substitute_name=substitute,
                free=[
                    s.CoverPerson(id=p.id, full_name=p.full_name, designation=p.designation)
                    for p in people
                    if cover_id is None
                    and p.id not in away
                    and (slot.period_id, p.id) not in busy
                    and p.campus_id in (None, section.campus_id)
                ],
            )
        )
    return s.CoverDayOut(today=today, cover_date=day, lessons=lessons)


async def _require_cover_campus(db: AsyncSession, actor: TenantContext, slot: TimetableSlot) -> None:
    campus = await db.scalar(select(Section.campus_id).where(Section.id == slot.section_id))
    if not await has_permission(db, actor, "staff.manage", campus_id=campus):
        raise HTTPException(status_code=403, detail="You do not manage this section's campus")


async def assign_cover(
    db: AsyncSession, actor: TenantContext, body: s.CoverAssignRequest
) -> CoverAssignment:
    sid = actor.school_id
    # Two people assigning at once wait for each other, so no lesson or teacher is booked twice.
    await _lock_timetable(db, sid)
    if body.cover_date < await db.scalar(select(school_day(sid))):
        raise HTTPException(status_code=422, detail="Cover cannot be arranged for a day that has passed")
    slot = await db.scalar(
        select(TimetableSlot).where(
            TimetableSlot.id == body.timetable_slot_id, *_taught_on(sid, body.cover_date)
        )
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="This lesson does not take place on that day")
    await _require_cover_campus(db, actor, slot)
    if body.substitute_staff_id == slot.staff_id:
        raise HTTPException(status_code=422, detail="Substitute cannot be the absent teacher")
    await _require_active_teacher(db, actor, body.substitute_staff_id)
    taken = await db.scalar(
        select(CoverAssignment.id).where(
            CoverAssignment.school_id == sid,
            CoverAssignment.timetable_slot_id == slot.id,
            CoverAssignment.cover_date == body.cover_date,
            CoverAssignment.status == "active",
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail="This lesson already has a substitute")
    if body.substitute_staff_id in await away_on(db, sid, body.cover_date):
        raise HTTPException(status_code=409, detail="Selected substitute teacher is away that day")
    if (slot.period_id, body.substitute_staff_id) in await _busy_on(db, sid, body.cover_date):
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
    slot = await db.get(TimetableSlot, row.timetable_slot_id)
    await _require_cover_campus(db, actor, slot)
    if row.status != "active":
        raise HTTPException(status_code=409, detail="This cover has already ended")
    row.status = "cancelled"
    row.access_expires_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="timetable.cover.cancelled",
        target_type="cover_assignment",
        target_id=str(row.id),
        metadata={"substitute_staff_id": str(row.substitute_staff_id)},
    )
    return row


def has_active_cover_access(cover: CoverAssignment, now: datetime | None = None) -> bool:
    """Return True only when cover is active and not expired."""
    check_time = now or datetime.now(UTC)
    return cover.status == "active" and cover.access_expires_at >= check_time


async def list_covers(
    db: AsyncSession, actor: TenantContext, from_date: date | None = None
) -> list[s.CoverRow]:
    away, sub = aliased(StaffProfile), aliased(StaffProfile)
    stmt = (
        select(
            CoverAssignment, SchoolPeriod.label, ClassLevel.name, Section.name, Subject.name, away.full_name, sub.full_name
        )
        .join(TimetableSlot, TimetableSlot.id == CoverAssignment.timetable_slot_id)
        .join(SchoolPeriod, SchoolPeriod.id == TimetableSlot.period_id)
        .join(Section, Section.id == TimetableSlot.section_id)
        .join(ClassLevel, ClassLevel.id == Section.class_level_id)
        .join(Subject, Subject.id == TimetableSlot.subject_id)
        .join(away, away.id == CoverAssignment.absent_staff_id)
        .join(sub, sub.id == CoverAssignment.substitute_staff_id)
        .where(CoverAssignment.school_id == actor.school_id)
        .order_by(CoverAssignment.cover_date, SchoolPeriod.starts_at)
    )
    if from_date:
        stmt = stmt.where(CoverAssignment.cover_date >= from_date)
    campuses = await campuses_in_scope(db, actor, "staff.read")
    if campuses is not None:
        stmt = stmt.where(Section.campus_id.in_(campuses))
    return [
        s.CoverRow(
            **s.CoverAssignmentOut.model_validate(cover, from_attributes=True).model_dump(),
            period_label=period,
            class_name=f"{level} - {section}",
            subject_name=subject,
            absent_name=absent,
            substitute_name=substitute,
        )
        for cover, period, level, section, subject, absent, substitute in await db.execute(stmt)
    ]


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
        section = await _require_section(db, actor, req.section_id)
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
                        if rm.campus_id and rm.campus_id != section.campus_id:
                            continue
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
