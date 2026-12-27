import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.models import ApprovalRequest
from app.modules.approvals.service import active_policy, ask_approval, withdraw_request
from app.modules.attendance.leave import request_student_leave
from app.modules.attendance.schemas import StudentLeaveSummary
from app.modules.communications import calendar, circulars, meetings, trips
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
for part in (calendar, circulars, trips, meetings):
    router.include_router(part.router)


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
    leave = await request_student_leave(
        session, tenant, student_id, body.starts_on, body.ends_on, body.reason
    )
    return StudentLeaveSummary.model_validate(leave)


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
