"""Parent-teacher meeting days: appointments made for each teacher, and booked by parents."""

import uuid
from collections.abc import Iterator
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import require_permission, writable
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.communications.audience import (
    Places,
    children_of,
    in_class_now,
    parents_for,
    require_writer,
    school_now,
    teaching_now,
    writer_of,
)
from app.modules.communications.models import MeetingSlot, ParentMeeting
from app.modules.communications.notices import text, to_parents
from app.modules.communications.schemas import (
    FamilyMeetingOut,
    FamilyMeetingTeacherOut,
    FamilySlotOut,
    MeetingBookRequest,
    MeetingNotesUpdateRequest,
    MeetingSlotCreateRequest,
    MeetingSlotSummary,
    MeetingTeacherOut,
    ParentMeetingCreateRequest,
    ParentMeetingSummary,
)
from app.modules.guardians.models import Guardian
from app.modules.notifications.messages import send_notice
from app.modules.payroll.service import own_staff_ids
from app.modules.setup.models import Subject
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import User

router = APIRouter()
Pair = tuple[AsyncSession, TenantContext]
Teaches = dict[uuid.UUID, dict[uuid.UUID, set[str]]]


def slot_times(
    starts_at: time, ends_at: time, minutes: int, gap: int = 0, rest: tuple[time, time] | None = None
) -> Iterator[tuple[time, time]]:
    """Appointments one after another that fit before the end and do not touch the break."""
    day = date(2000, 1, 1)
    at, end = datetime.combine(day, starts_at), datetime.combine(day, ends_at)
    pause = [datetime.combine(day, t) for t in rest] if rest else None
    while (until := at + timedelta(minutes=minutes)) <= end:
        if pause and at < pause[1] and until > pause[0]:
            at = pause[1]
            continue
        yield at.time(), until.time()
        at = until + timedelta(minutes=gap)


async def _teaches(db: AsyncSession, school_id: uuid.UUID, section_ids: list[uuid.UUID]) -> Teaches:
    """Who teaches these classes now: teacher -> class -> subjects."""
    found: Teaches = {}
    rows = await db.execute(
        select(TeachingAssignment.staff_profile_id, TeachingAssignment.section_id, Subject.name)
        .join(StaffProfile, StaffProfile.id == TeachingAssignment.staff_profile_id)
        .outerjoin(Subject, Subject.id == TeachingAssignment.subject_id)
        .where(
            *teaching_now(school_id),
            StaffProfile.status == "active",
            TeachingAssignment.section_id.in_(section_ids),
        )
    )
    for staff, section, subject in rows:
        found.setdefault(staff, {}).setdefault(section, set()).update([subject] if subject else [])
    return found


def _subjects(teaches: Teaches, staff_id: uuid.UUID, section_id: uuid.UUID | None = None) -> list[str]:
    classes = teaches.get(staff_id, {})
    chosen = classes.values() if section_id is None else [classes.get(section_id, set())]
    return sorted(set().union(*chosen))


async def _staff_names(db: AsyncSession, school_id: uuid.UUID) -> dict[uuid.UUID, str]:
    rows = await db.execute(select(StaffProfile.id, StaffProfile.full_name).where(StaffProfile.school_id == school_id))
    return {row.id: row.full_name for row in rows}


@router.get("/meetings/teachers", response_model=list[MeetingTeacherOut], operation_id="listMeetingTeachers")
async def list_meeting_teachers(
    section_id: list[uuid.UUID] = Query(max_length=200), pair: Pair = Depends(get_tenant_db)
) -> list[MeetingTeacherOut]:
    """Everyone on the active staff list, with what they teach in these classes."""
    db, actor = pair
    if not await writer_of(db, actor):
        raise HTTPException(403, "Permission denied")
    teaches = await _teaches(db, actor.school_id, section_id)
    staff = await db.scalars(
        select(StaffProfile)
        .where(StaffProfile.school_id == actor.school_id, StaffProfile.status == "active")
        .order_by(StaffProfile.full_name)
    )
    people = [
        MeetingTeacherOut(staff_id=p.id, full_name=p.full_name, subjects=_subjects(teaches, p.id) or (["Class teacher"] if p.id in teaches else []))
        for p in staff
    ]  # fmt: skip
    return sorted(people, key=lambda p: not p.subjects)


async def _refuse_overlap(
    db: AsyncSession, school_id: uuid.UUID, staff_ids: list[uuid.UUID], day: date, times: list[tuple[time, time]]
) -> None:
    """Locks these teachers, so two people cannot plan the same teacher at the same moment."""
    locked = await db.scalars(
        select(StaffProfile)
        .where(
            StaffProfile.school_id == school_id, StaffProfile.id.in_(staff_ids), StaffProfile.status == "active"
        )
        .order_by(StaffProfile.id)
        .with_for_update()
    )
    names = {p.id: p.full_name for p in locked}
    if len(names) != len(set(staff_ids)):
        raise HTTPException(404, "Choose teachers from the active staff list")
    taken = await db.scalars(
        select(MeetingSlot).where(
            MeetingSlot.school_id == school_id,
            MeetingSlot.staff_id.in_(staff_ids),
            MeetingSlot.slot_date == day,
            MeetingSlot.status != "cancelled",
        )
    )
    for slot in taken:
        if any(start < slot.ends_at and end > slot.starts_at for start, end in times):
            raise HTTPException(409, f"{names[slot.staff_id]} already has meetings at this time on that day")


async def _audit(db: AsyncSession, actor: TenantContext, action: str, kind: str, record_id: uuid.UUID, **extra) -> None:
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action=f"{kind}.{action}", target_type=kind, target_id=str(record_id), metadata=extra,
    )  # fmt: skip


async def _summaries(db: AsyncSession, actor: TenantContext, meetings: list[ParentMeeting]) -> list[ParentMeetingSummary]:
    sid = actor.school_id
    places, writer, names = await Places.load(db, sid), await writer_of(db, actor), await _staff_names(db, sid)
    slots: dict[uuid.UUID, list[MeetingSlot]] = {m.id: [] for m in meetings}
    for slot in await db.scalars(
        select(MeetingSlot).where(MeetingSlot.school_id == sid, MeetingSlot.meeting_id.in_(slots))
    ):
        slots[slot.meeting_id].append(slot)
    return [
        ParentMeetingSummary(
            id=m.id, title=m.title, meeting_date=m.meeting_date, starts_at=m.starts_at, ends_at=m.ends_at,
            slot_minutes=m.slot_minutes, location=m.location, notes=m.notes, book_by=m.book_by,
            section_ids=m.section_ids, goes_to=places.names(m), status=m.status,
            teachers=sorted({names[s.staff_id] for s in slots[m.id]}),
            slots=sum(s.status != "cancelled" for s in slots[m.id]),
            booked=sum(s.status in ("booked", "completed") for s in slots[m.id]), can_manage=writer.may(places, m),
        )
        for m in meetings
    ]  # fmt: skip


@router.get("/meetings", response_model=list[ParentMeetingSummary], operation_id="listParentMeetings")
async def list_parent_meetings(pair: Pair = Depends(get_tenant_db)) -> list[ParentMeetingSummary]:
    """All meeting days, or for a teacher those with appointments of their own."""
    db, actor = pair
    if actor.context_type != "staff":
        raise HTTPException(403, "Staff only")
    stmt = select(ParentMeeting).where(ParentMeeting.school_id == actor.school_id)
    if not await writer_of(db, actor):
        own = await own_staff_ids(db, actor)
        stmt = stmt.where(
            ParentMeeting.id.in_(
                select(MeetingSlot.meeting_id).where(
                    MeetingSlot.school_id == actor.school_id, MeetingSlot.staff_id.in_(own)
                )
            )
        )
    rows = await db.scalars(stmt.order_by(ParentMeeting.meeting_date.desc(), ParentMeeting.starts_at).limit(100))
    return await _summaries(db, actor, list(rows))


async def _tell_meeting(db: AsyncSession, actor: TenantContext, m: ParentMeeting, staff_ids: set[uuid.UUID], key: str) -> None:
    when = (m.meeting_date, None, m.starts_at, m.ends_at)
    members = await db.scalars(
        select(StaffProfile.membership_id).where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.id.in_(staff_ids),
            StaffProfile.membership_id != actor.membership_id,
        )
    )
    english = "Your appointments for {} are ready under Calendar & Circulars." if key == "ptm_new" else "The meetings on {} were cancelled."
    day = f"{m.meeting_date.day} {m.meeting_date:%B %Y}"
    await send_notice(
        db, actor.school_id, ("parent_meeting", m.id), m.title,
        parents=to_parents(await parents_for(db, actor.school_id, m), key, when=when),
        staff=list(members), staff_body=english.format(day),
    )  # fmt: skip


@router.post("/meetings", response_model=ParentMeetingSummary, status_code=201, operation_id="createParentMeeting")
async def create_parent_meeting(
    body: ParentMeetingCreateRequest, pair: Pair = Depends(get_tenant_db)
) -> ParentMeetingSummary:
    """Plan a meeting day and make every teacher's appointments at once."""
    db, actor = pair
    sid = actor.school_id
    writer, places = await require_writer(db, actor), await Places.load(db, sid)
    m = ParentMeeting(
        school_id=sid, status="scheduled", created_by_user_id=actor.user_id,
        section_ids=list(dict.fromkeys(body.section_ids)), title=body.title.strip(),
        location=(body.location or "").strip() or None, notes=(body.notes or "").strip() or None,
        **body.model_dump(exclude={"section_ids", "staff_ids", "title", "location", "notes"}),
    )  # fmt: skip
    places.check(m)
    writer.require(places, m)
    if datetime.combine(m.meeting_date, m.starts_at) <= await school_now(db, sid):
        raise HTTPException(422, "Choose a time that is not in the past")
    staff = list(dict.fromkeys(body.staff_ids)) or list(await _teaches(db, sid, m.section_ids))
    if not staff:
        raise HTTPException(409, "No teacher is assigned to these classes yet. Choose the teachers yourself")
    rest = (body.break_starts_at, body.break_ends_at) if body.break_starts_at and body.break_ends_at else None
    times = list(slot_times(body.starts_at, body.ends_at, body.slot_minutes, body.gap_minutes, rest))
    if not times:
        raise HTTPException(422, "The time is too short for one appointment")
    if len(times) * len(staff) > 5000:
        raise HTTPException(422, "That is more than 5000 appointments. Choose fewer classes or longer appointments")
    await _refuse_overlap(db, sid, staff, m.meeting_date, times)
    db.add(m)
    await db.flush()
    db.add_all(
        MeetingSlot(
            school_id=sid, meeting_id=m.id, staff_id=who, slot_date=m.meeting_date, starts_at=start, ends_at=end,
            status="available",
        )
        for who in staff
        for start, end in times
    )  # fmt: skip
    await db.flush()
    await _tell_meeting(db, actor, m, set(staff), "ptm_new")
    await _audit(db, actor, "created", "parent_meeting", m.id, title=m.title, slots=len(times) * len(staff))
    return (await _summaries(db, actor, [m]))[0]


@router.post("/meetings/{meeting_id}/cancel", response_model=ParentMeetingSummary, operation_id="cancelParentMeeting")
async def cancel_parent_meeting(meeting_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> ParentMeetingSummary:
    db, actor = pair
    writer = await require_writer(db, actor)
    m = await db.scalar(
        select(ParentMeeting)
        .where(ParentMeeting.school_id == actor.school_id, ParentMeeting.id == meeting_id)
        .with_for_update()
    )
    if m is None:
        raise HTTPException(404, "Meeting day not found")
    writer.require(await Places.load(db, actor.school_id), m)
    if m.status == "cancelled":
        raise HTTPException(409, "This meeting day is already cancelled")
    m.status = "cancelled"
    slots = list(
        await db.scalars(
            select(MeetingSlot)
            .where(MeetingSlot.school_id == actor.school_id, MeetingSlot.meeting_id == m.id)
            .order_by(MeetingSlot.id)
            .with_for_update()
        )
    )
    for slot in slots:
        if slot.status != "completed":
            slot.status = "cancelled"
    await db.flush()
    await _tell_meeting(db, actor, m, {s.staff_id for s in slots}, "ptm_cancelled")
    await _audit(db, actor, "cancelled", "parent_meeting", m.id, title=m.title)
    return (await _summaries(db, actor, [m]))[0]


async def _slots_out(db: AsyncSession, school_id: uuid.UUID, stmt) -> list[MeetingSlotSummary]:
    rows = await db.execute(
        stmt.add_columns(StaffProfile.full_name, Student.full_name, User.full_name)
        .join(StaffProfile, (StaffProfile.school_id == school_id) & (StaffProfile.id == MeetingSlot.staff_id))
        .outerjoin(Student, (Student.school_id == school_id) & (Student.id == MeetingSlot.student_id))
        .outerjoin(User, User.id == MeetingSlot.booked_by_user_id)
        .where(MeetingSlot.school_id == school_id)
        .order_by(MeetingSlot.slot_date, StaffProfile.full_name, MeetingSlot.staff_id, MeetingSlot.starts_at)
    )
    return [
        MeetingSlotSummary(
            id=s.id, meeting_id=s.meeting_id, staff_id=s.staff_id, teacher_name=teacher, slot_date=s.slot_date,
            starts_at=s.starts_at, ends_at=s.ends_at, status=s.status, student_id=s.student_id,
            student_name=student, booked_by=booker, agreed_actions=s.agreed_actions, internal_notes=s.internal_notes,
            follow_up_date=s.follow_up_date,
        )
        for s, teacher, student, booker in rows
    ]  # fmt: skip


async def _slot_out(db: AsyncSession, slot: MeetingSlot) -> MeetingSlotSummary:
    await db.flush()
    return (await _slots_out(db, slot.school_id, select(MeetingSlot).where(MeetingSlot.id == slot.id)))[0]


@router.get("/meetings/slots", response_model=list[MeetingSlotSummary], operation_id="listMeetingSlots")
async def list_meeting_slots(
    meeting_id: uuid.UUID | None = Query(default=None), pair: Pair = Depends(get_tenant_db)
) -> list[MeetingSlotSummary]:
    """Whoever plans meetings sees every appointment, a teacher their own. Parents use the family list."""
    db, actor = pair
    if actor.context_type != "staff":
        raise HTTPException(403, "Staff only")
    stmt = select(MeetingSlot)
    if meeting_id is not None:
        stmt = stmt.where(MeetingSlot.meeting_id == meeting_id)
    if not await writer_of(db, actor):
        stmt = stmt.where(MeetingSlot.staff_id.in_(await own_staff_ids(db, actor)))
    return await _slots_out(db, actor.school_id, stmt)


@router.post("/meetings/slots", response_model=MeetingSlotSummary, operation_id="createMeetingSlot")
async def create_meeting_slot(
    body: MeetingSlotCreateRequest, pair: Pair = Depends(require_permission("attendance.submit"))
) -> MeetingSlotSummary:
    """One extra appointment outside a meeting day, for oneself or by whoever plans meetings."""
    db, actor = pair
    if body.ends_at <= body.starts_at:
        raise HTTPException(422, "End time must be after start time")
    if body.staff_id not in await own_staff_ids(db, actor) and not await writer_of(db, actor):
        raise HTTPException(403, "You can only add your own appointments")
    await _refuse_overlap(db, actor.school_id, [body.staff_id], body.slot_date, [(body.starts_at, body.ends_at)])
    slot = MeetingSlot(school_id=actor.school_id, status="available", **body.model_dump())
    db.add(slot)
    return await _slot_out(db, slot)


async def _find_slot(db: AsyncSession, actor: TenantContext, slot_id: uuid.UUID) -> tuple[MeetingSlot, ParentMeeting | None]:
    slot = await db.scalar(
        select(MeetingSlot)
        .where(MeetingSlot.school_id == actor.school_id, MeetingSlot.id == slot_id)
        .with_for_update()
    )
    if slot is None:
        raise HTTPException(404, "Meeting slot not found")
    meeting = None
    if slot.meeting_id:
        meeting = await db.scalar(
            select(ParentMeeting).where(
                ParentMeeting.school_id == actor.school_id, ParentMeeting.id == slot.meeting_id
            )
        )
    return slot, meeting


def _invited(teaches: Teaches, staff_id: uuid.UUID, section_id: uuid.UUID) -> bool:
    """Parents meet the teachers of their child's class, and those who teach none of the classes, like a head."""
    return staff_id not in teaches or section_id in teaches[staff_id]


async def _section_of(db: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID) -> uuid.UUID | None:
    return await db.scalar(
        select(Enrolment.section_id).where(*in_class_now(school_id), Enrolment.student_id == student_id).limit(1)
    )


@router.post("/meetings/slots/{slot_id}/book", response_model=MeetingSlotSummary, operation_id="bookMeetingSlot")
async def book_meeting_slot(
    slot_id: uuid.UUID, body: MeetingBookRequest, pair: Pair = Depends(get_tenant_db)
) -> MeetingSlotSummary:
    """A parent books for their own child, or the office for a parent who asked. Nothing can be booked twice."""
    db, actor = pair
    sid = actor.school_id
    office = actor.context_type == "staff" and bool(await writer_of(db, actor))
    if not office:
        await children_of(db, actor, body.student_id)
    await writable(db, sid)
    # Locked in this order by everyone, so two bookings for one child or by one parent follow each other.
    child = await db.scalar(
        select(Student).where(Student.school_id == sid, Student.id == body.student_id).with_for_update()
    )
    if child is None:
        raise HTTPException(404, "Student not found")
    if not office:
        await db.execute(
            select(Guardian.id).where(Guardian.school_id == sid, Guardian.user_id == actor.user_id).with_for_update()
        )
    slot, meeting = await _find_slot(db, actor, slot_id)
    if slot.status != "available":
        raise HTTPException(409, "This time was just taken. Choose another one")
    now = await school_now(db, sid)
    if datetime.combine(slot.slot_date, slot.starts_at) <= now or (
        not office and meeting and meeting.book_by and meeting.book_by < now.date()
    ):
        raise HTTPException(409, "Booking is over. Please contact the school office")
    section = await _section_of(db, sid, child.id)
    classes = meeting.section_ids if meeting else [section]
    if section is None or section not in classes:
        raise HTTPException(403, "This meeting is not for your child's class")
    teaches = await _teaches(db, sid, classes)
    if not _invited(teaches, slot.staff_id, section) or (meeting is None and slot.staff_id not in teaches):
        raise HTTPException(403, "This teacher does not teach your child")
    mine = MeetingSlot.student_id == child.id
    if not office:
        mine = or_(mine, MeetingSlot.booked_by_user_id == actor.user_id)
    others = await db.scalars(
        select(MeetingSlot).where(
            MeetingSlot.school_id == sid, MeetingSlot.slot_date == slot.slot_date, MeetingSlot.status == "booked", mine
        )
    )
    for other in others:
        if other.student_id == child.id and other.staff_id == slot.staff_id and other.meeting_id == slot.meeting_id:
            raise HTTPException(409, "A time with this teacher is already booked. Cancel it first to change it")
        if other.starts_at < slot.ends_at and other.ends_at > slot.starts_at:
            raise HTTPException(409, "Another meeting is already booked at this time. Choose another one")
    slot.status, slot.booked_by_user_id, slot.student_id = "booked", actor.user_id, child.id
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(409, "This time was just taken. Choose another one") from exc
    await _tell_slot(db, actor, slot, child, "slot_booked")
    await _audit(db, actor, "booked", "meeting_slot", slot.id, student_id=str(child.id))
    return await _slot_out(db, slot)


async def _tell_slot(
    db: AsyncSession, actor: TenantContext, slot: MeetingSlot, child: Student, key: str, meeting: ParentMeeting | None = None
) -> None:
    """Tell the child's parents and the teacher about one appointment."""
    teacher = await db.scalar(select(StaffProfile).where(StaffProfile.id == slot.staff_id))
    values = {
        "child": child.full_name, "teacher": teacher.full_name,
        "when": (slot.slot_date, None, slot.starts_at, slot.ends_at),
    }  # fmt: skip
    everywhere = ParentMeeting(section_ids=[])
    parents = await parents_for(db, actor.school_id, everywhere, [child.id])
    booked = key == "slot_booked"
    await send_notice(
        db, actor.school_id, ("meeting_slot", slot.id), "Meeting booked" if booked else "Meeting cancelled",
        parents=to_parents(parents, key, student_id=child.id, **values),
        staff=[teacher.membership_id] if teacher.membership_id != actor.membership_id else [],
        staff_body=text(key, **values).split(" Please choose")[0],
    )  # fmt: skip


async def _own_or_office(db: AsyncSession, actor: TenantContext, slot: MeetingSlot) -> bool:
    return actor.context_type == "staff" and (
        slot.staff_id in await own_staff_ids(db, actor) or bool(await writer_of(db, actor))
    )


@router.post("/meetings/slots/{slot_id}/cancel", response_model=MeetingSlotSummary, operation_id="cancelMeetingSlot")
async def cancel_meeting_slot(
    slot_id: uuid.UUID,
    remove: bool = Query(default=False, description="Staff only: nobody can book this time any more"),
    pair: Pair = Depends(get_tenant_db),
) -> MeetingSlotSummary:
    """Give a booked time back, by the child's parent, the teacher or the office."""
    db, actor = pair
    await writable(db, actor.school_id)
    slot, _ = await _find_slot(db, actor, slot_id)
    staff = await _own_or_office(db, actor, slot)
    if not staff and (remove or slot.student_id is None or slot.student_id not in await children_of(db, actor)):
        raise HTTPException(403, "Not authorized to cancel this booking")
    if slot.status != "booked" and not (remove and slot.status == "available"):
        raise HTTPException(409, "There is no booking to cancel")
    if not staff and datetime.combine(slot.slot_date, slot.starts_at) <= await school_now(db, actor.school_id):
        raise HTTPException(409, "This meeting has already started")
    child = await db.scalar(select(Student).where(Student.school_id == actor.school_id, Student.id == slot.student_id))
    slot.status, slot.booked_by_user_id, slot.student_id = "cancelled" if remove else "available", None, None
    await db.flush()
    if child is not None:
        await _tell_slot(db, actor, slot, child, "slot_cancelled")
    await _audit(
        db, actor, "removed" if remove else "cancelled", "meeting_slot", slot.id,
        student_id=str(child.id) if child else None,
    )  # fmt: skip
    return await _slot_out(db, slot)


@router.patch("/meetings/slots/{slot_id}/notes", response_model=MeetingSlotSummary, operation_id="updateMeetingNotes")
async def update_meeting_notes(
    slot_id: uuid.UUID,
    body: MeetingNotesUpdateRequest,
    pair: Pair = Depends(require_permission("attendance.submit")),
) -> MeetingSlotSummary:
    """Written after the meeting. Parents see what was agreed, never the internal notes."""
    db, actor = pair
    slot, _ = await _find_slot(db, actor, slot_id)
    if not await _own_or_office(db, actor, slot):
        raise HTTPException(403, "Only the teacher of this meeting can write its notes")
    if slot.status not in ("booked", "completed"):
        raise HTTPException(409, "Nobody booked this time")
    slot.agreed_actions, slot.internal_notes = body.agreed_actions.strip(), body.internal_notes.strip()
    slot.follow_up_date, slot.status = body.follow_up_date, "completed"
    return await _slot_out(db, slot)


@router.get(
    "/family/children/{student_id}/meetings", response_model=list[FamilyMeetingOut], operation_id="listFamilyMeetings"
)
async def list_family_meetings(student_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> list[FamilyMeetingOut]:
    """Meeting days for this child's class, and past ones the parent came to."""
    db, actor = pair
    sid = actor.school_id
    section = (await children_of(db, actor, student_id))[student_id]
    now = await school_now(db, sid)
    been = select(MeetingSlot.meeting_id).where(MeetingSlot.school_id == sid, MeetingSlot.student_id == student_id)
    meetings = [
        m
        for m in await db.scalars(
            select(ParentMeeting)
            .where(
                ParentMeeting.school_id == sid,
                or_(ParentMeeting.meeting_date >= now.date(), ParentMeeting.id.in_(been)),
            )
            .order_by(ParentMeeting.meeting_date.desc())
            .limit(50)
        )
        if section and section.id in m.section_ids
    ]
    names = await _staff_names(db, sid)
    slots: dict[uuid.UUID, dict[uuid.UUID, list[MeetingSlot]]] = {m.id: {} for m in meetings}
    for slot in await db.scalars(
        select(MeetingSlot)
        .where(MeetingSlot.school_id == sid, MeetingSlot.meeting_id.in_(slots))
        .order_by(MeetingSlot.starts_at)
    ):
        slots[slot.meeting_id].setdefault(slot.staff_id, []).append(slot)
    out = []
    for m in meetings:
        teaches, teachers = await _teaches(db, sid, m.section_ids), []
        for staff_id, times in slots[m.id].items():
            kept = [s for s in times if s.student_id == student_id]
            if not kept and not _invited(teaches, staff_id, section.id):
                continue
            teachers.append(
                FamilyMeetingTeacherOut(
                    staff_id=staff_id, full_name=names[staff_id], subjects=_subjects(teaches, staff_id, section.id),
                    slots=[
                        FamilySlotOut(
                            id=s.id, starts_at=s.starts_at, ends_at=s.ends_at,
                            state="mine" if s.student_id == student_id else "free" if s.status == "available" else "taken",
                        )
                        for s in times
                        if s.status != "cancelled"
                    ],
                    agreed_actions=kept[0].agreed_actions if kept else "",
                    follow_up_date=kept[0].follow_up_date if kept else None,
                )
            )  # fmt: skip
        out.append(
            FamilyMeetingOut(
                id=m.id, title=m.title, meeting_date=m.meeting_date, location=m.location, notes=m.notes,
                book_by=m.book_by, status=m.status,
                open=m.status == "scheduled" and datetime.combine(m.meeting_date, m.ends_at) > now
                and (m.book_by is None or m.book_by >= now.date()),
                teachers=sorted(teachers, key=lambda t: t.full_name),
            )
        )  # fmt: skip
    return out
