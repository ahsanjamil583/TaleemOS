"""The school calendar: its own events, with school holidays, trips, meeting days and homework shown beside them."""

import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.communications.audience import Places, Reader, Writer, reader_of, require_writer, writer_of
from app.modules.communications.models import CalendarEvent, ParentMeeting, TripConsentForm
from app.modules.communications.notices import tell
from app.modules.communications.schemas import CalendarEventCreateRequest, CalendarEventSummary
from app.modules.homework.models import HomeworkTask
from app.modules.setup.models import SchoolCalendar

router = APIRouter()
Pair = tuple[AsyncSession, TenantContext]


def _event(ev: CalendarEvent, places: Places, can_manage: bool = False) -> CalendarEventSummary:
    return CalendarEventSummary(
        id=ev.id, school_id=ev.school_id, campus_id=ev.campus_id, section_ids=ev.section_ids, audience=ev.audience,
        goes_to=places.label(ev, ev.audience), event_type=ev.event_type, title=ev.title, description=ev.description,
        starts_on=ev.starts_on, ends_on=ev.ends_on, starts_at=ev.starts_at, ends_at=ev.ends_at, status=ev.status,
        can_manage=can_manage,
    )  # fmt: skip


def _setup_holidays(
    calendars: list[SchoolCalendar], places: Places, reader: Reader | None
) -> list[CalendarEventSummary]:
    """Holidays entered in Guided Setup. Days in a row with the same name become one entry."""
    own = {(c.school_year_id, c.campus_id) for c in calendars if c.campus_id}
    out = []
    for cal in calendars:
        if reader is not None and not reader.any_campus and reader.campuses:
            # A campus calendar replaces the school-wide one for that year.
            follows = {c if (cal.school_year_id, c) in own else None for c in reader.campuses}
            if cal.campus_id not in follows:
                continue
        elif reader is not None and cal.campus_id and not reader.any_campus:
            continue
        runs: list[tuple[date, date, str]] = []
        days = sorted((date.fromisoformat(str(h["date"])), str(h.get("label") or "Holiday")) for h in cal.holidays)
        for day, label in days:
            if runs and runs[-1][2] == label and day <= runs[-1][1] + timedelta(days=1):
                runs[-1] = (runs[-1][0], day, label)
            else:
                runs.append((day, day, label))
        out += [
            CalendarEventSummary(
                id=uuid.uuid5(cal.id, f"{first}"), school_id=cal.school_id, campus_id=cal.campus_id,
                goes_to=places.campuses.get(cal.campus_id, "Whole school"), event_type="holiday", title=label,
                starts_on=first, ends_on=last, source="school_holiday",
            )
            for first, last, label in runs
        ]  # fmt: skip
    return out


async def calendar_items(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID | None = None
) -> list[CalendarEventSummary]:
    """Everything on the calendar of the signed-in person, or of one child of a parent."""
    sid = actor.school_id
    places = await Places.load(db, sid)
    writer = await writer_of(db, actor) if student_id is None else Writer(False, set())
    # Whoever plans the calendar sees all of it.
    reader = None if writer else await reader_of(db, actor, student_id)

    events = await db.scalars(
        select(CalendarEvent).where(CalendarEvent.school_id == sid, CalendarEvent.status == "scheduled")
    )
    items = [
        _event(ev, places, writer.may(places, ev))
        for ev in events
        if reader is None or reader.sees(ev, ev.audience)
    ]
    calendars = await db.scalars(select(SchoolCalendar).where(SchoolCalendar.school_id == sid))
    items += _setup_holidays(list(calendars), places, reader)

    trips = await db.scalars(
        select(TripConsentForm).where(TripConsentForm.school_id == sid, TripConsentForm.status != "cancelled")
    )
    items += [
        CalendarEventSummary(
            id=t.id, school_id=sid, section_ids=t.section_ids, goes_to=places.names(t), event_type="trip",
            title=t.title, description=t.destination or t.details or None, starts_on=t.event_date,
            ends_on=t.event_date, starts_at=t.starts_at, ends_at=t.ends_at, source="trip",
        )
        for t in trips
        if reader is None or reader.sees(t, "everyone")
    ]  # fmt: skip
    meetings = await db.scalars(
        select(ParentMeeting).where(ParentMeeting.school_id == sid, ParentMeeting.status == "scheduled")
    )
    items += [
        CalendarEventSummary(
            id=m.id, school_id=sid, section_ids=m.section_ids, goes_to=places.names(m), event_type="meeting",
            title=m.title, description=m.location, starts_on=m.meeting_date, ends_on=m.meeting_date,
            starts_at=m.starts_at, ends_at=m.ends_at, source="meeting",
        )
        for m in meetings
        if reader is None or reader.sees(m, "everyone")
    ]  # fmt: skip

    if student_id is not None and reader is not None and reader.sections:
        homework = await db.scalars(
            select(HomeworkTask).where(
                HomeworkTask.school_id == sid,
                HomeworkTask.section_id.in_(reader.sections),
                HomeworkTask.status == "published",
            )
        )
        items += [
            CalendarEventSummary(
                id=hw.id, school_id=sid, section_ids=[hw.section_id],
                goes_to=places.sections[hw.section_id][0], event_type="event", title=f"Homework Due: {hw.title}",
                description=hw.instructions, starts_on=hw.due_date, ends_on=hw.due_date, source="homework",
            )
            for hw in homework
        ]  # fmt: skip
    return items


def _shown(
    items: list[CalendarEventSummary], event_type: str | None, first_day: date | None, last_day: date | None
) -> list[CalendarEventSummary]:
    chosen = [
        i
        for i in items
        if (not event_type or i.event_type == event_type)
        and (first_day is None or i.ends_on >= first_day)
        and (last_day is None or i.starts_on <= last_day)
    ]
    return sorted(chosen, key=lambda i: (i.starts_on, i.starts_at is not None, str(i.starts_at), i.title))


@router.get("/calendar-events", response_model=list[CalendarEventSummary], operation_id="listCalendarEvents")
async def list_calendar_events(
    event_type: str | None = Query(default=None),
    first_day: date | None = Query(default=None),
    last_day: date | None = Query(default=None),
    pair: Pair = Depends(get_tenant_db),
) -> list[CalendarEventSummary]:
    db, actor = pair
    return _shown(await calendar_items(db, actor), event_type, first_day, last_day)


@router.get(
    "/family/children/{student_id}/calendar",
    response_model=list[CalendarEventSummary],
    operation_id="getFamilyChildCalendar",
)
async def get_family_child_calendar(
    student_id: uuid.UUID,
    event_type: str | None = Query(default=None),
    first_day: date | None = Query(default=None),
    last_day: date | None = Query(default=None),
    pair: Pair = Depends(get_tenant_db),
) -> list[CalendarEventSummary]:
    db, actor = pair
    return _shown(await calendar_items(db, actor, student_id), event_type, first_day, last_day)


async def _find(db: AsyncSession, actor: TenantContext, event_id: uuid.UUID) -> CalendarEvent:
    ev = await db.scalar(
        select(CalendarEvent)
        .where(CalendarEvent.school_id == actor.school_id, CalendarEvent.id == event_id)
        .with_for_update()
    )
    if ev is None or ev.status == "cancelled":
        raise HTTPException(404, "This event no longer exists")
    return ev


def _fill(ev: CalendarEvent, body: CalendarEventCreateRequest) -> None:
    ev.audience, ev.campus_id, ev.section_ids = body.audience, body.campus_id, list(dict.fromkeys(body.section_ids))
    ev.event_type, ev.title = body.event_type, body.title.strip()
    ev.description = (body.description or "").strip() or None
    ev.starts_on, ev.ends_on, ev.starts_at, ev.ends_at = body.starts_on, body.ends_on, body.starts_at, body.ends_at


async def _saved(
    db: AsyncSession, actor: TenantContext, ev: CalendarEvent, places: Places, done: str, notify: bool
) -> CalendarEventSummary:
    await db.flush()
    if notify:
        await tell(
            db, actor, ("calendar_event", ev.id), ev.title, ev, ev.audience, f"event_{done}",
            when=(ev.starts_on, ev.ends_on, ev.starts_at, ev.ends_at),
        )  # fmt: skip
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action=f"calendar_event.{done}", target_type="calendar_event", target_id=str(ev.id),
        metadata={"title": ev.title, "starts_on": ev.starts_on.isoformat(), "notified": notify},
    )  # fmt: skip
    return _event(ev, places, True)


@router.post(
    "/calendar-events", response_model=CalendarEventSummary, status_code=201, operation_id="createCalendarEvent"
)
async def create_calendar_event(
    body: CalendarEventCreateRequest, pair: Pair = Depends(get_tenant_db)
) -> CalendarEventSummary:
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    places.check(body)
    writer.require(places, body)
    ev = CalendarEvent(school_id=actor.school_id, status="scheduled", created_by_user_id=actor.user_id)
    _fill(ev, body)
    db.add(ev)
    return await _saved(db, actor, ev, places, "new", body.notify)


@router.put("/calendar-events/{event_id}", response_model=CalendarEventSummary, operation_id="updateCalendarEvent")
async def update_calendar_event(
    event_id: uuid.UUID, body: CalendarEventCreateRequest, pair: Pair = Depends(get_tenant_db)
) -> CalendarEventSummary:
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    ev = await _find(db, actor, event_id)
    places.check(body)
    writer.require(places, ev)
    writer.require(places, body)
    _fill(ev, body)
    return await _saved(db, actor, ev, places, "changed", body.notify)


@router.post(
    "/calendar-events/{event_id}/cancel", response_model=CalendarEventSummary, operation_id="cancelCalendarEvent"
)
async def cancel_calendar_event(
    event_id: uuid.UUID, notify: bool = Query(default=True), pair: Pair = Depends(get_tenant_db)
) -> CalendarEventSummary:
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    ev = await _find(db, actor, event_id)
    writer.require(places, ev)
    ev.status = "cancelled"
    return await _saved(db, actor, ev, places, "cancelled", notify)
