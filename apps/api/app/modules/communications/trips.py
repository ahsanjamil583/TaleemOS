"""Trip consent: what the trip is, which classes it is for, and what each parent answered."""

import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import writable
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.communications.audience import (
    Places,
    Writer,
    children_of,
    in_class_now,
    parents_for,
    reader_of,
    require_writer,
    school_now,
    writer_of,
)
from app.modules.communications.models import TripConsentForm, TripConsentResponse
from app.modules.communications.notices import tell, to_parents
from app.modules.communications.schemas import (
    RemindedOut,
    TripConsentFormCreateRequest,
    TripConsentFormSummary,
    TripConsentReplyRequest,
    TripPupilOut,
)
from app.modules.guardians.models import Guardian
from app.modules.notifications.messages import send_notice
from app.modules.students.models import Enrolment, Student

router = APIRouter()
Pair = tuple[AsyncSession, TenantContext]
WORDS = ("title", "details", "destination", "meeting_point", "transport", "in_charge", "bring")
REST = ("event_date", "starts_at", "ends_at", "fee_paisa", "respond_by")


def _fill(form: TripConsentForm, body: TripConsentFormCreateRequest) -> None:
    for name in WORDS:
        setattr(form, name, (getattr(body, name) or "").strip() or (None if name != "details" else ""))
    for name in REST:
        setattr(form, name, getattr(body, name))
    form.section_ids = list(dict.fromkeys(body.section_ids))


def _last_day(form: TripConsentForm):
    return form.respond_by or form.event_date


async def _summaries(
    db: AsyncSession, actor: TenantContext, forms: list[TripConsentForm], student_id: uuid.UUID | None = None
) -> list[TripConsentFormSummary]:
    sid = actor.school_id
    places, today = await Places.load(db, sid), (await school_now(db, sid)).date()
    writer = await writer_of(db, actor) if student_id is None else Writer(False, set())
    pupils = (await db.execute(select(Enrolment.student_id, Enrolment.section_id).where(*in_class_now(sid)))).all()
    versions = {f.id: f.version for f in forms}
    answers: dict[uuid.UUID, dict[uuid.UUID, TripConsentResponse]] = {f.id: {} for f in forms}
    for row in await db.scalars(
        select(TripConsentResponse).where(
            TripConsentResponse.school_id == sid, TripConsentResponse.form_id.in_(versions)
        )
    ):
        if row.form_version == versions[row.form_id]:
            answers[row.form_id][row.student_id] = row
    out = []
    for f in forms:
        counts: Counter = Counter()
        if student_id is None:
            invited = {s for s, section in pupils if not f.section_ids or section in f.section_ids}
            counts.update(answers[f.id][s].decision if s in answers[f.id] else "pending" for s in invited)
        mine = answers[f.id].get(student_id) if student_id else None
        out.append(
            TripConsentFormSummary(
                id=f.id, school_id=sid, section_ids=f.section_ids, goes_to=places.names(f),
                **{name: getattr(f, name) for name in WORDS + REST}, version=f.version, status=f.status,
                open=f.status == "active" and _last_day(f) >= today,
                approved_count=counts["approved"], declined_count=counts["declined"], pending_count=counts["pending"],
                my_decision=mine.decision if mine else None, my_note=mine.note if mine else None,
                can_manage=writer.may(places, f),
            )
        )  # fmt: skip
    return out


@router.get("/trip-consent-forms", response_model=list[TripConsentFormSummary], operation_id="listTripConsentForms")
async def list_trip_consent_forms(
    student_id: uuid.UUID | None = Query(default=None), pair: Pair = Depends(get_tenant_db)
) -> list[TripConsentFormSummary]:
    """For one child, or for staff: all of them, or those of the classes they teach."""
    db, actor = pair
    if student_id is None and actor.context_type != "staff":
        raise HTTPException(403, "Choose one of your children")
    forms = list(
        await db.scalars(
            select(TripConsentForm)
            .where(TripConsentForm.school_id == actor.school_id)
            .order_by(TripConsentForm.event_date.desc())
            .limit(200)
        )
    )
    if student_id is not None or not await writer_of(db, actor):
        reader = await reader_of(db, actor, student_id)
        forms = [f for f in forms if reader.sees(f, "everyone")]
    return await _summaries(db, actor, forms, student_id)


async def _find(db: AsyncSession, actor: TenantContext, form_id: uuid.UUID) -> TripConsentForm:
    form = await db.scalar(
        select(TripConsentForm)
        .where(TripConsentForm.school_id == actor.school_id, TripConsentForm.id == form_id)
        .with_for_update()
    )
    if form is None:
        raise HTTPException(404, "Consent form not found")
    return form


async def _saved(
    db: AsyncSession, actor: TenantContext, form: TripConsentForm, done: str, notice: str | None = None
) -> TripConsentFormSummary:
    await db.flush()
    if notice:
        await tell(
            db, actor, ("trip_consent_form", form.id), form.title, form, "everyone" if form.section_ids else "parents",
            notice, by=_last_day(form), when=(form.event_date, None, form.starts_at, form.ends_at),
        )  # fmt: skip
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action=f"trip_consent.{done}", target_type="trip_consent_form", target_id=str(form.id),
        revision=form.version, metadata={"title": form.title, "event_date": form.event_date.isoformat()},
    )  # fmt: skip
    return (await _summaries(db, actor, [form]))[0]


async def _check(db: AsyncSession, actor: TenantContext, body: TripConsentFormCreateRequest, writer: Writer) -> None:
    places = await Places.load(db, actor.school_id)
    target = TripConsentForm(section_ids=body.section_ids)
    places.check(target)
    writer.require(places, target)
    today = (await school_now(db, actor.school_id)).date()
    if body.event_date < today or (body.respond_by and body.respond_by < today):
        raise HTTPException(422, "Choose dates that are not in the past")


@router.post(
    "/trip-consent-forms", response_model=TripConsentFormSummary, status_code=201, operation_id="createTripConsentForm"
)
async def create_trip_consent_form(
    body: TripConsentFormCreateRequest, pair: Pair = Depends(get_tenant_db)
) -> TripConsentFormSummary:
    db, actor = pair
    await _check(db, actor, body, await require_writer(db, actor))
    form = TripConsentForm(school_id=actor.school_id, version=1, status="active", created_by_user_id=actor.user_id)
    _fill(form, body)
    db.add(form)
    return await _saved(db, actor, form, "created", "trip_new")


@router.put(
    "/trip-consent-forms/{form_id}", response_model=TripConsentFormSummary, operation_id="replaceTripConsentForm"
)
async def replace_trip_consent_form(
    form_id: uuid.UUID, body: TripConsentFormCreateRequest, pair: Pair = Depends(get_tenant_db)
) -> TripConsentFormSummary:
    """Changing a consent form makes a new version, which every parent answers again."""
    db, actor = pair
    writer = await require_writer(db, actor)
    form = await _find(db, actor, form_id)
    writer.require(await Places.load(db, actor.school_id), form)
    await _check(db, actor, body, writer)
    if form.status == "cancelled":
        raise HTTPException(409, "This trip was cancelled")
    _fill(form, body)
    form.version += 1
    form.status = "active"
    return await _saved(db, actor, form, "changed", "trip_changed")


async def _managed(db: AsyncSession, actor: TenantContext, form_id: uuid.UUID) -> TripConsentForm:
    writer = await require_writer(db, actor)
    form = await _find(db, actor, form_id)
    writer.require(await Places.load(db, actor.school_id), form)
    return form


@router.post(
    "/trip-consent-forms/{form_id}/close", response_model=TripConsentFormSummary, operation_id="closeTripConsentForm"
)
async def close_trip_consent_form(form_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> TripConsentFormSummary:
    """Take no more answers. The trip itself goes ahead."""
    db, actor = pair
    form = await _managed(db, actor, form_id)
    if form.status != "active":
        raise HTTPException(409, "This form does not take answers any more")
    form.status = "closed"
    return await _saved(db, actor, form, "closed")


@router.post(
    "/trip-consent-forms/{form_id}/cancel", response_model=TripConsentFormSummary, operation_id="cancelTripConsentForm"
)
async def cancel_trip_consent_form(form_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> TripConsentFormSummary:
    db, actor = pair
    form = await _managed(db, actor, form_id)
    if form.status == "cancelled":
        raise HTTPException(409, "This trip is already cancelled")
    form.status = "cancelled"
    return await _saved(db, actor, form, "cancelled", "trip_cancelled")


async def _pupils(
    db: AsyncSession, form: TripConsentForm, only: frozenset[uuid.UUID] | None = None
) -> list[TripPupilOut]:
    """Every pupil it is for with the answer, those without one first. `only` limits it to some classes."""
    sid = form.school_id
    places = await Places.load(db, sid)
    stmt = (
        select(Student.id, Student.full_name, Enrolment.section_id, TripConsentResponse, Guardian.full_name)
        .join(Enrolment, Enrolment.student_id == Student.id)
        .outerjoin(
            TripConsentResponse,
            (TripConsentResponse.school_id == sid)
            & (TripConsentResponse.student_id == Student.id)
            & (TripConsentResponse.form_id == form.id)
            & (TripConsentResponse.form_version == form.version),
        )
        .outerjoin(Guardian, (Guardian.school_id == sid) & (Guardian.id == TripConsentResponse.guardian_id))
        .where(Student.school_id == sid, *in_class_now(sid))
    )
    if form.section_ids:
        stmt = stmt.where(Enrolment.section_id.in_(form.section_ids))
    if only is not None:
        stmt = stmt.where(Enrolment.section_id.in_(only))
    order = {section: n for n, section in enumerate(places.sections)}
    rows = sorted(await db.execute(stmt), key=lambda r: (r[3] is not None, order[r[2]], r[1].casefold()))
    return [
        TripPupilOut(
            student_id=pupil, full_name=name, class_name=places.sections[section][0],
            decision=answer.decision if answer else None, note=answer.note if answer else None,
            answered_by=parent, responded_at=answer.responded_at if answer else None,
        )
        for pupil, name, section, answer, parent in rows
    ]  # fmt: skip


@router.get(
    "/trip-consent-forms/{form_id}/pupils", response_model=list[TripPupilOut], operation_id="listTripConsentPupils"
)
async def list_trip_consent_pupils(form_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> list[TripPupilOut]:
    """Whoever may write forms sees every pupil; a teacher sees the classes they teach."""
    db, actor = pair
    if actor.context_type != "staff":
        raise HTTPException(403, "Staff only")
    form = await _find(db, actor, form_id)
    if (await writer_of(db, actor)).may(await Places.load(db, actor.school_id), form):
        return await _pupils(db, form)
    reader = await reader_of(db, actor)
    if not reader.sees(form, "everyone"):
        raise HTTPException(404, "Consent form not found")
    return await _pupils(db, form, reader.sections)


@router.post("/trip-consent-forms/{form_id}/remind", response_model=RemindedOut, operation_id="remindTripConsentForm")
async def remind_trip_consent_form(form_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> RemindedOut:
    """Write to the parents of every pupil without an answer."""
    db, actor = pair
    form = await _managed(db, actor, form_id)
    if form.status != "active" or _last_day(form) < (await school_now(db, actor.school_id)).date():
        raise HTTPException(409, "This form does not take answers any more")
    waiting = [p.student_id for p in await _pupils(db, form) if p.decision is None]
    notices = to_parents(await parents_for(db, actor.school_id, form, waiting), "trip_remind", by=_last_day(form))
    await send_notice(
        db, actor.school_id, ("trip_consent_form", form.id), f"Reminder: {form.title}", parents=notices
    )
    return RemindedOut(reminded=len(notices))


@router.post(
    "/trip-consent-forms/{form_id}/respond", response_model=TripConsentFormSummary, operation_id="respondTripConsentForm"
)
async def respond_trip_consent_form(
    form_id: uuid.UUID, body: TripConsentReplyRequest, pair: Pair = Depends(get_tenant_db)
) -> TripConsentFormSummary:
    """A verified parent answers for their child, and can change the answer until the last day."""
    db, actor = pair
    sid = actor.school_id
    await children_of(db, actor, body.student_id)
    await writable(db, sid)
    form = await _find(db, actor, form_id)
    if not (await reader_of(db, actor, body.student_id)).sees(form, "parents"):
        raise HTTPException(404, "Consent form not found")
    if form.status != "active" or _last_day(form) < (await school_now(db, sid)).date():
        raise HTTPException(409, "The time to answer is over. Please contact the school office")
    guardian_id = await db.scalar(
        select(Guardian.id).where(Guardian.school_id == sid, Guardian.user_id == actor.user_id).limit(1)
    )
    now = await db.scalar(select(func.now()))
    # The form is locked above, so two answers for one child cannot be added at the same moment.
    answer = await db.scalar(
        select(TripConsentResponse).where(
            TripConsentResponse.school_id == sid,
            TripConsentResponse.form_id == form.id,
            TripConsentResponse.form_version == form.version,
            TripConsentResponse.student_id == body.student_id,
        )
    )
    if answer is None:
        answer = TripConsentResponse(
            school_id=sid, form_id=form.id, form_version=form.version, student_id=body.student_id
        )
        db.add(answer)
    answer.guardian_id, answer.decision, answer.responded_at = guardian_id, body.decision, now
    answer.note = (body.note or "").strip() or None
    await db.flush()
    await record_audit_event(
        db, school_id=sid, actor_user_id=actor.user_id, actor_context="guardian", action="trip_consent.answered",
        target_type="trip_consent_form", target_id=str(form.id), revision=form.version,
        metadata={"student_id": str(body.student_id), "decision": body.decision},
    )  # fmt: skip
    return (await _summaries(db, actor, [form], body.student_id))[0]
