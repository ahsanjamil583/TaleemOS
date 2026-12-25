import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.attendance.models import StudentLeaveRequest
from app.modules.attendance.schemas import StudentLeaveSummary
from app.modules.communications.models import (
    CalendarEvent,
    Circular,
    CircularAcknowledgement,
    ComplaintMessage,
    FeedbackMessage,
    FeedbackThread,
    MeetingSlot,
    PrivateComplaint,
    TripConsentForm,
    TripConsentResponse,
)
from app.modules.communications.schemas import (
    CalendarEventCreateRequest,
    CalendarEventSummary,
    CircularCreateRequest,
    CircularSummary,
    CircularUpdateRequest,
    ComplaintMessageInput,
    ComplaintMessageSummary,
    FamilyLeaveApplyRequest,
    FeedbackMessageInput,
    FeedbackMessageSummary,
    FeedbackThreadCreateRequest,
    FeedbackThreadSummary,
    MeetingBookRequest,
    MeetingNotesUpdateRequest,
    MeetingSlotCreateRequest,
    MeetingSlotSummary,
    PrivateComplaintCreateRequest,
    PrivateComplaintSummary,
    TripConsentFormCreateRequest,
    TripConsentFormSummary,
    TripConsentReplyRequest,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.homework.models import HomeworkTask
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment

router = APIRouter(prefix="/schools/{school_id}", tags=["communications"])


async def _require_verified_guardian_for_student(
    session: AsyncSession, tenant: TenantContext, student_id: uuid.UUID
) -> tuple[Guardian, StudentGuardianLink]:
    now = datetime.now(timezone.utc)
    row = (
        await session.execute(
            select(Guardian, StudentGuardianLink)
            .join(StudentGuardianLink, StudentGuardianLink.guardian_id == Guardian.id)
            .where(
                Guardian.school_id == tenant.school_id,
                Guardian.user_id == tenant.user_id,
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.student_id == student_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified link required")
    guardian, link = row
    if (
        link.verification_status != "verified"
        or link.revoked_at is not None
        or (link.expires_at is not None and link.expires_at <= now)
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified link required")
    return guardian, link


async def _student_active_section(
    session: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID
) -> Section | None:
    return await session.scalar(
        select(Section)
        .join(Enrolment, Enrolment.section_id == Section.id)
        .where(
            Enrolment.school_id == school_id,
            Enrolment.student_id == student_id,
            Enrolment.status == "active",
            Enrolment.ends_on.is_(None),
            Section.school_id == school_id,
        )
        .limit(1)
    )


async def _assert_feedback_thread_access(
    session: AsyncSession, tenant: TenantContext, thread: FeedbackThread
) -> str:
    """Only the student's verified guardian, assigned teacher, or principal can access a thread."""
    if tenant.context_type == "guardian":
        await _require_verified_guardian_for_student(session, tenant, thread.student_id)
        return "guardian"

    if await has_permission(session, tenant, "setup.manage") or await has_permission(
        session, tenant, "attendance.correct"
    ):
        return "staff"

    today = date.today()
    assigned = await session.scalar(
        select(TeachingAssignment)
        .join(StaffProfile, StaffProfile.id == TeachingAssignment.staff_profile_id)
        .where(
            StaffProfile.school_id == tenant.school_id,
            StaffProfile.membership_id == tenant.membership_id,
            TeachingAssignment.school_id == tenant.school_id,
            TeachingAssignment.section_id == thread.section_id,
            TeachingAssignment.revoked_at.is_(None),
            TeachingAssignment.starts_on <= today,
        )
        .where((TeachingAssignment.ends_on.is_(None)) | (TeachingAssignment.ends_on >= today))
    )
    if assigned is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only assigned teacher or verified guardian may access this thread",
        )
    return "teacher"


@router.get(
    "/calendar-events",
    response_model=list[CalendarEventSummary],
    operation_id="listCalendarEvents",
)
async def list_calendar_events(
    campus_id: uuid.UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[CalendarEventSummary]:
    session, tenant = tenant_db
    stmt = select(CalendarEvent).where(
        CalendarEvent.school_id == tenant.school_id,
        CalendarEvent.status == "scheduled",
    )
    if campus_id is not None:
        stmt = stmt.where(
            or_(CalendarEvent.campus_id.is_(None), CalendarEvent.campus_id == campus_id)
        )
    if event_type:
        stmt = stmt.where(CalendarEvent.event_type == event_type)
    rows = (await session.scalars(stmt.order_by(CalendarEvent.starts_on.asc()))).all()
    return [CalendarEventSummary.model_validate(r) for r in rows]


@router.post(
    "/calendar-events",
    response_model=CalendarEventSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createCalendarEvent",
)
async def create_calendar_event(
    body: CalendarEventCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> CalendarEventSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    ev = CalendarEvent(
        school_id=tenant.school_id,
        campus_id=body.campus_id,
        section_id=body.section_id,
        event_type=body.event_type,
        title=body.title.strip(),
        description=body.description.strip() if body.description else None,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        status="scheduled",
        created_by_user_id=tenant.user_id,
    )
    session.add(ev)
    await session.flush()
    return CalendarEventSummary.model_validate(ev)


@router.get(
    "/family/children/{student_id}/calendar",
    response_model=list[CalendarEventSummary],
    operation_id="getFamilyChildCalendar",
)
async def get_family_child_calendar(
    student_id: uuid.UUID,
    event_type: str | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[CalendarEventSummary]:
    session, tenant = tenant_db
    await _require_verified_guardian_for_student(session, tenant, student_id)
    sec = await _student_active_section(session, tenant.school_id, student_id)
    campus_id = sec.campus_id if sec else None
    section_id = sec.id if sec else None

    stmt = select(CalendarEvent).where(
        CalendarEvent.school_id == tenant.school_id,
        CalendarEvent.status == "scheduled",
    )
    if campus_id is not None:
        stmt = stmt.where(
            or_(CalendarEvent.campus_id.is_(None), CalendarEvent.campus_id == campus_id)
        )
    else:
        stmt = stmt.where(CalendarEvent.campus_id.is_(None))
    if section_id is not None:
        stmt = stmt.where(
            or_(CalendarEvent.section_id.is_(None), CalendarEvent.section_id == section_id)
        )
    else:
        stmt = stmt.where(CalendarEvent.section_id.is_(None))
    if event_type:
        stmt = stmt.where(CalendarEvent.event_type == event_type)

    rows = (await session.scalars(stmt.order_by(CalendarEvent.starts_on.asc()))).all()
    items = [CalendarEventSummary.model_validate(r) for r in rows]

    # Include published (non-cancelled) homework due dates if no specific non-homework filter
    if section_id is not None and event_type in (None, "event"):
        hw_rows = (
            await session.scalars(
                select(HomeworkTask).where(
                    HomeworkTask.school_id == tenant.school_id,
                    HomeworkTask.section_id == section_id,
                    HomeworkTask.status == "published",
                )
            )
        ).all()
        for hw in hw_rows:
            items.append(
                CalendarEventSummary(
                    id=hw.id,
                    school_id=hw.school_id,
                    campus_id=campus_id,
                    section_id=hw.section_id,
                    event_type="event",
                    title=f"Homework Due: {hw.title}",
                    description=hw.instructions,
                    starts_on=hw.due_date,
                    ends_on=hw.due_date,
                    status="scheduled",
                )
            )
    items.sort(key=lambda x: x.starts_on)
    return items


@router.get(
    "/circulars",
    response_model=list[CircularSummary],
    operation_id="listCirculars",
)
async def list_circulars(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[CircularSummary]:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.user_id == tenant.user_id
        )
    )
    rows = (
        await session.scalars(
            select(Circular)
            .where(Circular.school_id == tenant.school_id, Circular.status == "published")
            .order_by(Circular.created_at.desc())
        )
    ).all()

    out: list[CircularSummary] = []
    for c in rows:
        ack_count = await session.scalar(
            select(func.count(CircularAcknowledgement.id)).where(
                CircularAcknowledgement.school_id == tenant.school_id,
                CircularAcknowledgement.circular_id == c.id,
                CircularAcknowledgement.circular_version == c.version,
            )
        ) or 0
        acked_by_me = False
        if guardian is not None:
            mine = await session.scalar(
                select(CircularAcknowledgement.id).where(
                    CircularAcknowledgement.school_id == tenant.school_id,
                    CircularAcknowledgement.circular_id == c.id,
                    CircularAcknowledgement.circular_version == c.version,
                    CircularAcknowledgement.guardian_id == guardian.id,
                )
            )
            acked_by_me = mine is not None
        out.append(
            CircularSummary(
                id=c.id,
                school_id=c.school_id,
                campus_id=c.campus_id,
                section_id=c.section_id,
                title=c.title,
                body=c.body,
                locale=c.locale,
                requires_acknowledgement=c.requires_acknowledgement,
                version=c.version,
                status=c.status,
                acknowledgement_count=ack_count,
                acknowledged_by_me=acked_by_me,
                created_at=c.created_at,
            )
        )
    return out


@router.post(
    "/circulars",
    response_model=CircularSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createCircular",
)
async def create_circular(
    body: CircularCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> CircularSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    circ = Circular(
        school_id=tenant.school_id,
        campus_id=body.campus_id,
        section_id=body.section_id,
        title=body.title.strip(),
        body=body.body.strip(),
        locale=body.locale,
        requires_acknowledgement=body.requires_acknowledgement,
        version=1,
        status="published",
        created_by_user_id=tenant.user_id,
    )
    session.add(circ)
    await session.flush()
    return CircularSummary(
        id=circ.id,
        school_id=circ.school_id,
        campus_id=circ.campus_id,
        section_id=circ.section_id,
        title=circ.title,
        body=circ.body,
        locale=circ.locale,
        requires_acknowledgement=circ.requires_acknowledgement,
        version=circ.version,
        status=circ.status,
        acknowledgement_count=0,
        acknowledged_by_me=False,
        created_at=circ.created_at,
    )


@router.patch(
    "/circulars/{circular_id}",
    response_model=CircularSummary,
    operation_id="updateCircular",
)
async def update_circular(
    circular_id: uuid.UUID,
    body: CircularUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> CircularSummary:
    """Material edit increments version, resetting current-version acknowledgement count."""
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    circ = await session.scalar(
        select(Circular).where(
            Circular.school_id == tenant.school_id, Circular.id == circular_id
        )
    )
    if circ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Circular not found")

    circ.title = body.title.strip()
    circ.body = body.body.strip()
    circ.version += 1
    await session.flush()
    return CircularSummary(
        id=circ.id,
        school_id=circ.school_id,
        campus_id=circ.campus_id,
        section_id=circ.section_id,
        title=circ.title,
        body=circ.body,
        locale=circ.locale,
        requires_acknowledgement=circ.requires_acknowledgement,
        version=circ.version,
        status=circ.status,
        acknowledgement_count=0,
        acknowledged_by_me=False,
        created_at=circ.created_at,
    )


@router.post(
    "/circulars/{circular_id}/acknowledge",
    response_model=CircularSummary,
    operation_id="acknowledgeCircular",
)
async def acknowledge_circular(
    circular_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> CircularSummary:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.user_id == tenant.user_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Guardian profile required")

    circ = await session.scalar(
        select(Circular).where(
            Circular.school_id == tenant.school_id, Circular.id == circular_id
        )
    )
    if circ is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Circular not found")

    existing = await session.scalar(
        select(CircularAcknowledgement).where(
            CircularAcknowledgement.school_id == tenant.school_id,
            CircularAcknowledgement.circular_id == circ.id,
            CircularAcknowledgement.circular_version == circ.version,
            CircularAcknowledgement.guardian_id == guardian.id,
        )
    )
    if existing is None:
        session.add(
            CircularAcknowledgement(
                school_id=tenant.school_id,
                circular_id=circ.id,
                circular_version=circ.version,
                guardian_id=guardian.id,
            )
        )
        await session.flush()

    ack_count = await session.scalar(
        select(func.count(CircularAcknowledgement.id)).where(
            CircularAcknowledgement.school_id == tenant.school_id,
            CircularAcknowledgement.circular_id == circ.id,
            CircularAcknowledgement.circular_version == circ.version,
        )
    ) or 0
    return CircularSummary(
        id=circ.id,
        school_id=circ.school_id,
        campus_id=circ.campus_id,
        section_id=circ.section_id,
        title=circ.title,
        body=circ.body,
        locale=circ.locale,
        requires_acknowledgement=circ.requires_acknowledgement,
        version=circ.version,
        status=circ.status,
        acknowledgement_count=ack_count,
        acknowledged_by_me=True,
        created_at=circ.created_at,
    )


@router.post(
    "/family/children/{student_id}/leave-requests",
    response_model=StudentLeaveSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="applyFamilyStudentLeave",
)
async def apply_family_student_leave(
    student_id: uuid.UUID,
    body: FamilyLeaveApplyRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StudentLeaveSummary:
    session, tenant = tenant_db
    await _require_verified_guardian_for_student(session, tenant, student_id)
    leave = StudentLeaveRequest(
        school_id=tenant.school_id,
        student_id=student_id,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        reason=body.reason.strip(),
        status="pending",
    )
    session.add(leave)
    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="student_leave.requested",
        target_type="student_leave_request",
        target_id=str(leave.id),
    )
    return StudentLeaveSummary.model_validate(leave)


@router.get(
    "/trip-consent-forms",
    response_model=list[TripConsentFormSummary],
    operation_id="listTripConsentForms",
)
async def list_trip_consent_forms(
    student_id: uuid.UUID | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[TripConsentFormSummary]:
    session, tenant = tenant_db
    forms = (
        await session.scalars(
            select(TripConsentForm)
            .where(TripConsentForm.school_id == tenant.school_id)
            .order_by(TripConsentForm.event_date.desc())
        )
    ).all()

    out: list[TripConsentFormSummary] = []
    for f in forms:
        responded = await session.scalar(
            select(func.count(TripConsentResponse.id)).where(
                TripConsentResponse.school_id == tenant.school_id,
                TripConsentResponse.form_id == f.id,
                TripConsentResponse.form_version == f.version,
            )
        ) or 0
        total_target = 0
        if f.section_id is not None:
            total_target = await session.scalar(
                select(func.count(Enrolment.id)).where(
                    Enrolment.school_id == tenant.school_id,
                    Enrolment.section_id == f.section_id,
                    Enrolment.status == "active",
                    Enrolment.ends_on.is_(None),
                )
            ) or 0
        my_decision: str | None = None
        if student_id is not None:
            resp = await session.scalar(
                select(TripConsentResponse).where(
                    TripConsentResponse.school_id == tenant.school_id,
                    TripConsentResponse.form_id == f.id,
                    TripConsentResponse.form_version == f.version,
                    TripConsentResponse.student_id == student_id,
                )
            )
            my_decision = resp.decision if resp else None

        out.append(
            TripConsentFormSummary(
                id=f.id,
                school_id=f.school_id,
                section_id=f.section_id,
                title=f.title,
                details=f.details,
                event_date=f.event_date,
                version=f.version,
                status=f.status,
                responded_count=responded,
                pending_count=max(0, total_target - responded),
                my_decision=my_decision,
            )
        )
    return out


@router.post(
    "/trip-consent-forms",
    response_model=TripConsentFormSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTripConsentForm",
)
async def create_trip_consent_form(
    body: TripConsentFormCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> TripConsentFormSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    form = TripConsentForm(
        school_id=tenant.school_id,
        section_id=body.section_id,
        title=body.title.strip(),
        details=body.details.strip(),
        event_date=body.event_date,
        version=1,
        status="active",
        created_by_user_id=tenant.user_id,
    )
    session.add(form)
    await session.flush()
    return TripConsentFormSummary(
        id=form.id,
        school_id=form.school_id,
        section_id=form.section_id,
        title=form.title,
        details=form.details,
        event_date=form.event_date,
        version=form.version,
        status=form.status,
    )


@router.put(
    "/trip-consent-forms/{form_id}",
    response_model=TripConsentFormSummary,
    operation_id="replaceTripConsentForm",
)
async def replace_trip_consent_form(
    form_id: uuid.UUID,
    body: TripConsentFormCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> TripConsentFormSummary:
    """Replacing a consent form increments version, requiring fresh guardian consent."""
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    form = await session.scalar(
        select(TripConsentForm).where(
            TripConsentForm.school_id == tenant.school_id, TripConsentForm.id == form_id
        )
    )
    if form is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent form not found")

    form.title = body.title.strip()
    form.details = body.details.strip()
    form.event_date = body.event_date
    form.version += 1
    await session.flush()
    return TripConsentFormSummary(
        id=form.id,
        school_id=form.school_id,
        section_id=form.section_id,
        title=form.title,
        details=form.details,
        event_date=form.event_date,
        version=form.version,
        status=form.status,
    )


@router.post(
    "/trip-consent-forms/{form_id}/respond",
    response_model=TripConsentFormSummary,
    operation_id="respondTripConsentForm",
)
async def respond_trip_consent_form(
    form_id: uuid.UUID,
    body: TripConsentReplyRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> TripConsentFormSummary:
    session, tenant = tenant_db
    guardian, _ = await _require_verified_guardian_for_student(session, tenant, body.student_id)
    form = await session.scalar(
        select(TripConsentForm).where(
            TripConsentForm.school_id == tenant.school_id, TripConsentForm.id == form_id
        )
    )
    if form is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Consent form not found")

    existing = await session.scalar(
        select(TripConsentResponse).where(
            TripConsentResponse.school_id == tenant.school_id,
            TripConsentResponse.form_id == form.id,
            TripConsentResponse.form_version == form.version,
            TripConsentResponse.student_id == body.student_id,
        )
    )
    if existing is None:
        session.add(
            TripConsentResponse(
                school_id=tenant.school_id,
                form_id=form.id,
                form_version=form.version,
                student_id=body.student_id,
                guardian_id=guardian.id,
                decision=body.decision,
                note=body.note.strip() if body.note else None,
            )
        )
    else:
        existing.decision = body.decision
        existing.note = body.note.strip() if body.note else None
    await session.flush()

    return TripConsentFormSummary(
        id=form.id,
        school_id=form.school_id,
        section_id=form.section_id,
        title=form.title,
        details=form.details,
        event_date=form.event_date,
        version=form.version,
        status=form.status,
        my_decision=body.decision,
    )


@router.post(
    "/feedback-threads",
    response_model=FeedbackThreadSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createFeedbackThread",
)
async def create_feedback_thread(
    body: FeedbackThreadCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FeedbackThreadSummary:
    session, tenant = tenant_db
    sec = await _student_active_section(session, tenant.school_id, body.student_id)
    if sec is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Student has no active section placement",
        )

    temp_thread = FeedbackThread(
        school_id=tenant.school_id,
        student_id=body.student_id,
        section_id=sec.id,
        subject=body.subject.strip(),
        created_by_user_id=tenant.user_id,
    )
    sender_role = await _assert_feedback_thread_access(session, tenant, temp_thread)
    session.add(temp_thread)
    await session.flush()

    msg = FeedbackMessage(
        school_id=tenant.school_id,
        thread_id=temp_thread.id,
        sender_user_id=tenant.user_id,
        sender_role=sender_role,
        body=body.initial_message.strip(),
    )
    session.add(msg)
    await session.flush()

    return FeedbackThreadSummary(
        id=temp_thread.id,
        student_id=temp_thread.student_id,
        section_id=temp_thread.section_id,
        subject=temp_thread.subject,
        created_at=temp_thread.created_at,
        messages=[FeedbackMessageSummary.model_validate(msg)],
    )


@router.get(
    "/feedback-threads/{thread_id}",
    response_model=FeedbackThreadSummary,
    operation_id="getFeedbackThread",
)
async def get_feedback_thread(
    thread_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FeedbackThreadSummary:
    session, tenant = tenant_db
    thread = await session.scalar(
        select(FeedbackThread).where(
            FeedbackThread.school_id == tenant.school_id, FeedbackThread.id == thread_id
        )
    )
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")

    await _assert_feedback_thread_access(session, tenant, thread)
    msgs = (
        await session.scalars(
            select(FeedbackMessage)
            .where(
                FeedbackMessage.school_id == tenant.school_id,
                FeedbackMessage.thread_id == thread.id,
            )
            .order_by(FeedbackMessage.created_at.asc())
        )
    ).all()
    return FeedbackThreadSummary(
        id=thread.id,
        student_id=thread.student_id,
        section_id=thread.section_id,
        subject=thread.subject,
        created_at=thread.created_at,
        messages=[FeedbackMessageSummary.model_validate(m) for m in msgs],
    )


@router.post(
    "/feedback-threads/{thread_id}/messages",
    response_model=FeedbackMessageSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="postFeedbackMessage",
)
async def post_feedback_message(
    thread_id: uuid.UUID,
    body: FeedbackMessageInput,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FeedbackMessageSummary:
    session, tenant = tenant_db
    thread = await session.scalar(
        select(FeedbackThread).where(
            FeedbackThread.school_id == tenant.school_id, FeedbackThread.id == thread_id
        )
    )
    if thread is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thread not found")

    sender_role = await _assert_feedback_thread_access(session, tenant, thread)
    msg = FeedbackMessage(
        school_id=tenant.school_id,
        thread_id=thread.id,
        sender_user_id=tenant.user_id,
        sender_role=sender_role,
        body=body.body.strip(),
    )
    session.add(msg)
    await session.flush()
    return FeedbackMessageSummary.model_validate(msg)


@router.post("/meetings/slots", response_model=MeetingSlotSummary)
async def create_meeting_slot(
    body: MeetingSlotCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
) -> MeetingSlotSummary:
    session, tenant = tenant_db
    if body.ends_at <= body.starts_at:
        raise HTTPException(status_code=422, detail="End time must be after start time")
    slot = MeetingSlot(
        school_id=tenant.school_id,
        staff_id=body.staff_id,
        slot_date=body.slot_date,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        status="available",
    )
    session.add(slot)
    await session.commit()
    return MeetingSlotSummary(
        id=slot.id,
        staff_id=slot.staff_id,
        slot_date=slot.slot_date,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        status=slot.status,
        student_id=slot.student_id,
        agreed_actions=slot.agreed_actions,
        follow_up_date=slot.follow_up_date,
    )


@router.get("/meetings/slots", response_model=list[MeetingSlotSummary])
async def list_meeting_slots(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[MeetingSlotSummary]:
    session, tenant = tenant_db
    rows = list(
        await session.scalars(
            select(MeetingSlot)
            .where(MeetingSlot.school_id == tenant.school_id)
            .order_by(MeetingSlot.slot_date.asc(), MeetingSlot.starts_at.asc())
        )
    )
    return [
        MeetingSlotSummary(
            id=r.id,
            staff_id=r.staff_id,
            slot_date=r.slot_date,
            starts_at=r.starts_at,
            ends_at=r.ends_at,
            status=r.status,
            student_id=r.student_id,
            agreed_actions=r.agreed_actions,
            follow_up_date=r.follow_up_date,
        )
        for r in rows
    ]


@router.post("/meetings/slots/{slot_id}/book", response_model=MeetingSlotSummary)
async def book_meeting_slot(
    slot_id: uuid.UUID,
    body: MeetingBookRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> MeetingSlotSummary:
    session, tenant = tenant_db
    slot = await session.scalar(
        select(MeetingSlot)
        .where(MeetingSlot.school_id == tenant.school_id, MeetingSlot.id == slot_id)
        .with_for_update()
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="Meeting slot not found")
    if slot.status != "available":
        raise HTTPException(status_code=409, detail="Meeting slot is already reserved")
    slot.status = "booked"
    slot.booked_by_user_id = tenant.user_id
    slot.student_id = body.student_id
    await session.commit()
    return MeetingSlotSummary(
        id=slot.id,
        staff_id=slot.staff_id,
        slot_date=slot.slot_date,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        status=slot.status,
        student_id=slot.student_id,
        agreed_actions=slot.agreed_actions,
        follow_up_date=slot.follow_up_date,
    )


@router.post("/meetings/slots/{slot_id}/cancel", response_model=MeetingSlotSummary)
async def cancel_meeting_slot(
    slot_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> MeetingSlotSummary:
    session, tenant = tenant_db
    slot = await session.scalar(
        select(MeetingSlot)
        .where(MeetingSlot.school_id == tenant.school_id, MeetingSlot.id == slot_id)
        .with_for_update()
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="Meeting slot not found")
    if slot.booked_by_user_id != tenant.user_id and tenant.context_type != "staff":
        raise HTTPException(status_code=403, detail="Not authorized to cancel this booking")
    slot.status = "available"
    slot.booked_by_user_id = None
    slot.student_id = None
    await session.commit()
    return MeetingSlotSummary(
        id=slot.id,
        staff_id=slot.staff_id,
        slot_date=slot.slot_date,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        status=slot.status,
        student_id=slot.student_id,
        agreed_actions=slot.agreed_actions,
        follow_up_date=slot.follow_up_date,
    )


@router.patch("/meetings/slots/{slot_id}/notes", response_model=MeetingSlotSummary)
async def update_meeting_notes(
    slot_id: uuid.UUID,
    body: MeetingNotesUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
) -> MeetingSlotSummary:
    session, tenant = tenant_db
    slot = await session.scalar(
        select(MeetingSlot).where(MeetingSlot.school_id == tenant.school_id, MeetingSlot.id == slot_id)
    )
    if slot is None:
        raise HTTPException(status_code=404, detail="Meeting slot not found")
    slot.agreed_actions = body.agreed_actions
    slot.internal_notes = body.internal_notes
    slot.follow_up_date = body.follow_up_date
    slot.status = "completed"
    await session.commit()
    return MeetingSlotSummary(
        id=slot.id,
        staff_id=slot.staff_id,
        slot_date=slot.slot_date,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        status=slot.status,
        student_id=slot.student_id,
        agreed_actions=slot.agreed_actions,
        follow_up_date=slot.follow_up_date,
    )


async def _assert_complaint_access(
    session: AsyncSession, tenant: TenantContext, complaint: PrivateComplaint
) -> None:
    if complaint.submitted_by_user_id == tenant.user_id:
        return
    if complaint.assigned_to_user_id == tenant.user_id:
        return
    if tenant.context_type == "staff" and await has_permission(session, tenant, "setup.manage"):
        return
    raise HTTPException(
        status_code=403,
        detail="Confidential complaint access denied: only submitter, assigned handler, or principal may access",
    )


@router.post("/complaints", response_model=PrivateComplaintSummary)
async def submit_private_complaint(
    body: PrivateComplaintCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PrivateComplaintSummary:
    session, tenant = tenant_db
    ref = f"CMP-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    comp = PrivateComplaint(
        school_id=tenant.school_id,
        reference_number=ref,
        submitted_by_user_id=tenant.user_id,
        student_id=body.student_id,
        subject=body.subject,
        assigned_to_user_id=body.assigned_to_user_id,
        is_confidential=True,
        status="open",
    )
    session.add(comp)
    await session.flush()
    msg = ComplaintMessage(
        school_id=tenant.school_id,
        complaint_id=comp.id,
        author_user_id=tenant.user_id,
        body=body.message,
        is_internal_note=False,
    )
    session.add(msg)
    await session.commit()
    return PrivateComplaintSummary(
        id=comp.id,
        reference_number=comp.reference_number,
        subject=comp.subject,
        status=comp.status,
        assigned_to_user_id=comp.assigned_to_user_id,
        created_at=comp.created_at,
        messages=[
            ComplaintMessageSummary(
                id=msg.id,
                author_user_id=msg.author_user_id,
                body=msg.body,
                is_internal_note=msg.is_internal_note,
                created_at=msg.created_at,
            )
        ],
    )


@router.get("/complaints/{complaint_id}", response_model=PrivateComplaintSummary)
async def get_private_complaint(
    complaint_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PrivateComplaintSummary:
    session, tenant = tenant_db
    comp = await session.scalar(
        select(PrivateComplaint).where(
            PrivateComplaint.school_id == tenant.school_id, PrivateComplaint.id == complaint_id
        )
    )
    if comp is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    await _assert_complaint_access(session, tenant, comp)
    msgs = list(
        await session.scalars(
            select(ComplaintMessage)
            .where(ComplaintMessage.school_id == tenant.school_id, ComplaintMessage.complaint_id == comp.id)
            .order_by(ComplaintMessage.created_at.asc())
        )
    )
    is_staff_handler = tenant.context_type == "staff" and comp.submitted_by_user_id != tenant.user_id
    visible_msgs = [
        ComplaintMessageSummary(
            id=m.id,
            author_user_id=m.author_user_id,
            body=m.body,
            is_internal_note=m.is_internal_note,
            created_at=m.created_at,
        )
        for m in msgs
        if not m.is_internal_note or is_staff_handler
    ]
    return PrivateComplaintSummary(
        id=comp.id,
        reference_number=comp.reference_number,
        subject=comp.subject,
        status=comp.status,
        assigned_to_user_id=comp.assigned_to_user_id,
        created_at=comp.created_at,
        messages=visible_msgs,
    )


@router.post("/complaints/{complaint_id}/messages", response_model=ComplaintMessageSummary)
async def post_complaint_message(
    complaint_id: uuid.UUID,
    body: ComplaintMessageInput,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ComplaintMessageSummary:
    session, tenant = tenant_db
    comp = await session.scalar(
        select(PrivateComplaint).where(
            PrivateComplaint.school_id == tenant.school_id, PrivateComplaint.id == complaint_id
        )
    )
    if comp is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    await _assert_complaint_access(session, tenant, comp)
    if body.is_internal_note and tenant.context_type != "staff":
        raise HTTPException(status_code=403, detail="Only authorized staff may add internal notes")
    msg = ComplaintMessage(
        school_id=tenant.school_id,
        complaint_id=comp.id,
        author_user_id=tenant.user_id,
        body=body.body,
        is_internal_note=body.is_internal_note,
    )
    session.add(msg)
    await session.commit()
    return ComplaintMessageSummary(
        id=msg.id,
        author_user_id=msg.author_user_id,
        body=msg.body,
        is_internal_note=msg.is_internal_note,
        created_at=msg.created_at,
    )
