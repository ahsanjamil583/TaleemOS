import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.outbox import enqueue_outbox_event
from app.core.policy import campuses_in_scope, has_permission, require_permission
from app.core.tenancy import (
    TenantContext,
    get_authenticated_user_id,
    get_tenant_db,
    set_transaction_school_context,
)
from app.modules.auth.service import (
    check_db_throttle,
    get_client_ip,
    get_identity_adapter,
    hash_token,
    record_db_attempt,
)
from app.modules.files.models import AuditEvent
from app.modules.guardians.models import Guardian, GuardianInvitation, StudentGuardianLink
from app.modules.guardians.schemas import (
    FamilyChildDetailResponse,
    FamilyChildSummary,
    GuardianCreateRequest,
    GuardianEmailUpdateRequest,
    GuardianInvitationAcceptRequest,
    GuardianInvitationAcceptResponse,
    GuardianInvitationCreatedResponse,
    GuardianInvitationCreateRequest,
    GuardianInvitationPreview,
    GuardianInvitationRedeemRequest,
    GuardianInvitationRedeemResponse,
    GuardianInvitationSendResponse,
    GuardianSummary,
    LinkRevokeRequest,
    StudentGuardianLinkCreateRequest,
    StudentGuardianLinkSummary,
    StudentGuardianLinkUpdateRequest,
)
from app.modules.imports.parser import mask_phone, normalize_phone
from app.modules.rbac.schemas import SchoolBrandingSummary
from app.modules.registration.delivery import send_message
from app.modules.setup.models import ClassLevel, SchoolSetting, Section
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.accounts import refuse_operator, refuse_operator_contact
from app.modules.tenancy.models import Membership, School, User

router = APIRouter(tags=["guardians"])


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(email: str | None, *, required: bool = False) -> str | None:
    if email is None:
        if required:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Email address is required",
            )
        return None
    cleaned = email.strip().lower()
    if not cleaned:
        if required:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Email address is required",
            )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a valid email address",
        )
    if not _EMAIL_RE.match(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Enter a valid email address",
        )
    return cleaned


def _has_eligible_link(links: list[StudentGuardianLinkSummary], now: datetime) -> bool:
    return any(
        lnk.verification_status in ("pending", "verified")
        and lnk.revoked_at is None
        and (lnk.expires_at is None or lnk.expires_at > now)
        for lnk in links
    )


def _compute_invitation_status(
    guardian: Guardian,
    links: list[StudentGuardianLinkSummary],
    latest_inv: GuardianInvitation | None,
    delivery_outcome: str | None,
    now: datetime,
) -> str:
    if guardian.user_id is not None:
        return "active"
    if not guardian.email:
        return "no_email"
    if not _has_eligible_link(links, now):
        return "no_student"
    if latest_inv is None:
        return "not_sent"
    if latest_inv.revoked_at is not None:
        return "revoked"
    if latest_inv.expires_at <= now:
        return "expired"
    if delivery_outcome == "sent":
        return "sent"
    if delivery_outcome in ("failed", "unavailable", "development"):
        return "failed"
    return "not_sent"


async def _assert_guardian_campus_scope(
    session: AsyncSession,
    tenant: TenantContext,
    guardian_id: uuid.UUID,
) -> None:
    allowed_campuses = await campuses_in_scope(session, tenant, "guardians.verify")
    if allowed_campuses is None:
        return
    student_campuses = set(
        await session.scalars(
            select(Section.campus_id)
            .join(Enrolment, Enrolment.section_id == Section.id)
            .join(StudentGuardianLink, StudentGuardianLink.student_id == Enrolment.student_id)
            .where(
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.guardian_id == guardian_id,
                StudentGuardianLink.revoked_at.is_(None),
                Enrolment.school_id == tenant.school_id,
                Enrolment.status == "active",
                Section.school_id == tenant.school_id,
            )
        )
    )
    if student_campuses and not (student_campuses & allowed_campuses):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have guardians.verify access for this guardian's campus",
        )


def _is_link_currently_active(link: StudentGuardianLink, now: datetime) -> bool:
    if link.verification_status != "verified" or link.revoked_at is not None:
        return False
    if link.expires_at is not None and link.expires_at <= now:
        return False
    return True


async def _build_guardian_summary(
    session: AsyncSession, guardian: Guardian
) -> GuardianSummary:
    link_rows = (
        await session.execute(
            select(StudentGuardianLink, Student)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == guardian.school_id,
                StudentGuardianLink.guardian_id == guardian.id,
                Student.school_id == guardian.school_id,
            )
            .order_by(Student.full_name.asc())
        )
    ).all()

    links = [
        StudentGuardianLinkSummary(
            id=link.id,
            school_id=link.school_id,
            student_id=link.student_id,
            student_name=student.full_name,
            admission_no=student.admission_no,
            guardian_id=link.guardian_id,
            relationship_type=link.relationship_type,
            can_view_attendance=link.can_view_attendance,
            can_view_academics=link.can_view_academics,
            can_view_fees=link.can_view_fees,
            can_receive_alerts=link.can_receive_alerts,
            pickup_authorized=link.pickup_authorized,
            is_billing_contact=link.is_billing_contact,
            custody_notes=link.custody_notes,
            verification_status=link.verification_status,
            verified_at=link.verified_at,
            expires_at=link.expires_at,
            revoked_at=link.revoked_at,
            revocation_reason=link.revocation_reason,
        )
        for link, student in link_rows
    ]
    latest_inv = await session.scalar(
        select(GuardianInvitation)
        .where(
            GuardianInvitation.school_id == guardian.school_id,
            GuardianInvitation.guardian_id == guardian.id,
        )
        .order_by(GuardianInvitation.created_at.desc())
        .limit(1)
    )
    delivery_outcome: str | None = None
    if latest_inv is not None:
        ev = await session.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.school_id == guardian.school_id,
                AuditEvent.action == "guardian_invitation.delivery",
                AuditEvent.target_id == str(latest_inv.id),
            )
            .order_by(AuditEvent.occurred_at.desc())
            .limit(1)
        )
        if ev and isinstance(ev.metadata_json, dict):
            delivery_outcome = ev.metadata_json.get("delivery_outcome")

    now = datetime.now(timezone.utc)
    inv_status = _compute_invitation_status(guardian, links, latest_inv, delivery_outcome, now)
    return GuardianSummary(
        id=guardian.id,
        school_id=guardian.school_id,
        user_id=guardian.user_id,
        full_name=guardian.full_name,
        masked_phone=mask_phone(guardian.phone),
        email=guardian.email,
        contact_verified_at=guardian.contact_verified_at,
        preferred_language=guardian.preferred_language,
        status=guardian.status,
        invitation_status=inv_status,  # type: ignore[arg-type]
        last_invited_at=latest_inv.created_at if latest_inv else None,
        invitation_expires_at=latest_inv.expires_at if latest_inv else None,
        invitation_id=latest_inv.id if latest_inv else None,
        links=links,
    )


@router.get(
    "/schools/{school_id}/guardians",
    response_model=list[GuardianSummary],
    operation_id="listGuardians",
)
async def list_guardians(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[GuardianSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "guardians.verify")
        or await has_permission(session, tenant, "students.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: guardians.verify"
        )

    guardians = (
        await session.scalars(
            select(Guardian)
            .where(Guardian.school_id == tenant.school_id)
            .order_by(Guardian.full_name.asc())
        )
    ).all()
    if not guardians:
        return []
    guardian_ids = [g.id for g in guardians]
    link_rows = (
        await session.execute(
            select(StudentGuardianLink, Student)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.guardian_id.in_(guardian_ids),
                Student.school_id == tenant.school_id,
            )
            .order_by(Student.full_name.asc())
        )
    ).all()
    links_by_guardian: dict[uuid.UUID, list[StudentGuardianLinkSummary]] = {gid: [] for gid in guardian_ids}
    for link, student in link_rows:
        links_by_guardian[link.guardian_id].append(
            StudentGuardianLinkSummary(
                id=link.id,
                school_id=link.school_id,
                student_id=link.student_id,
                student_name=student.full_name,
                admission_no=student.admission_no,
                guardian_id=link.guardian_id,
                relationship_type=link.relationship_type,
                can_view_attendance=link.can_view_attendance,
                can_view_academics=link.can_view_academics,
                can_view_fees=link.can_view_fees,
                can_receive_alerts=link.can_receive_alerts,
                pickup_authorized=link.pickup_authorized,
                is_billing_contact=link.is_billing_contact,
                custody_notes=link.custody_notes,
                verification_status=link.verification_status,
                verified_at=link.verified_at,
                expires_at=link.expires_at,
                revoked_at=link.revoked_at,
                revocation_reason=link.revocation_reason,
            )
        )
    inv_rows = list(
        await session.scalars(
            select(GuardianInvitation)
            .where(
                GuardianInvitation.school_id == tenant.school_id,
                GuardianInvitation.guardian_id.in_(guardian_ids),
            )
            .order_by(GuardianInvitation.created_at.desc())
        )
    )
    latest_inv_by_guardian: dict[uuid.UUID, GuardianInvitation] = {}
    for inv in inv_rows:
        if inv.guardian_id not in latest_inv_by_guardian:
            latest_inv_by_guardian[inv.guardian_id] = inv

    inv_ids = [str(inv.id) for inv in latest_inv_by_guardian.values()]
    delivery_by_inv: dict[str, str] = {}
    if inv_ids:
        ev_rows = list(
            await session.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.school_id == tenant.school_id,
                    AuditEvent.action == "guardian_invitation.delivery",
                    AuditEvent.target_id.in_(inv_ids),
                )
                .order_by(AuditEvent.occurred_at.desc())
            )
        )
        for ev in ev_rows:
            if ev.target_id not in delivery_by_inv and isinstance(ev.metadata_json, dict):
                outcome = ev.metadata_json.get("delivery_outcome")
                if isinstance(outcome, str):
                    delivery_by_inv[ev.target_id] = outcome

    now = datetime.now(timezone.utc)
    summaries: list[GuardianSummary] = []
    for g in guardians:
        g_links = links_by_guardian.get(g.id, [])
        latest_inv = latest_inv_by_guardian.get(g.id)
        outcome = delivery_by_inv.get(str(latest_inv.id)) if latest_inv else None
        inv_status = _compute_invitation_status(g, g_links, latest_inv, outcome, now)
        summaries.append(
            GuardianSummary(
                id=g.id,
                school_id=g.school_id,
                user_id=g.user_id,
                full_name=g.full_name,
                masked_phone=mask_phone(g.phone),
                email=g.email,
                contact_verified_at=g.contact_verified_at,
                preferred_language=g.preferred_language,
                status=g.status,
                invitation_status=inv_status,  # type: ignore[arg-type]
                last_invited_at=latest_inv.created_at if latest_inv else None,
                invitation_expires_at=latest_inv.expires_at if latest_inv else None,
                invitation_id=latest_inv.id if latest_inv else None,
                links=g_links,
            )
        )
    return summaries


@router.post(
    "/schools/{school_id}/guardians",
    response_model=GuardianSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createGuardian",
)
async def create_guardian(
    body: GuardianCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> GuardianSummary:
    session, tenant = tenant_db
    normalized_phone, phone_err = normalize_phone(body.phone)
    if phone_err:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=phone_err)
    if not normalized_phone:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Phone number is required",
        )
    normalized_email = _normalize_email(body.email, required=True)

    guardian = Guardian(
        school_id=tenant.school_id,
        full_name=body.full_name.strip(),
        phone=normalized_phone,
        email=normalized_email,
        preferred_language=body.preferred_language,
        status="active",
    )
    session.add(guardian)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian.created",
        target_type="guardian",
        target_id=str(guardian.id),
        metadata={"full_name": guardian.full_name},
    )
    return await _build_guardian_summary(session, guardian)


@router.patch(
    "/schools/{school_id}/guardians/{guardian_id}/email",
    response_model=GuardianSummary,
    operation_id="updateGuardianEmail",
)
async def update_guardian_email(
    guardian_id: uuid.UUID,
    body: GuardianEmailUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> GuardianSummary:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")
    await _assert_guardian_campus_scope(session, tenant, guardian.id)
    if guardian.user_id is not None and guardian.email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Guardian account is already active; sign-in email cannot be changed here",
        )

    normalized_email = _normalize_email(body.email, required=True)
    assert normalized_email is not None
    await refuse_operator_contact(session, "email", normalized_email)

    now = datetime.now(timezone.utc)
    if guardian.email != normalized_email:
        guardian.email = normalized_email
        await session.execute(
            update(GuardianInvitation)
            .where(
                GuardianInvitation.school_id == tenant.school_id,
                GuardianInvitation.guardian_id == guardian.id,
                GuardianInvitation.redeemed_at.is_(None),
                GuardianInvitation.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await session.flush()
        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="guardian.email_updated",
            target_type="guardian",
            target_id=str(guardian.id),
            metadata={"email": normalized_email},
        )
    return await _build_guardian_summary(session, guardian)


@router.post(
    "/schools/{school_id}/guardians/{guardian_id}/links",
    response_model=StudentGuardianLinkSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createGuardianLink",
)
async def create_guardian_link(
    guardian_id: uuid.UUID,
    body: StudentGuardianLinkCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> StudentGuardianLinkSummary:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")

    student = await session.scalar(
        select(Student).where(
            Student.school_id == tenant.school_id, Student.id == body.student_id
        )
    )
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    existing = await session.scalar(
        select(StudentGuardianLink).where(
            StudentGuardianLink.school_id == tenant.school_id,
            StudentGuardianLink.guardian_id == guardian.id,
            StudentGuardianLink.student_id == student.id,
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Guardian-student link already exists",
        )

    link = StudentGuardianLink(
        school_id=tenant.school_id,
        student_id=student.id,
        guardian_id=guardian.id,
        relationship_type=body.relationship_type.strip(),
        can_view_attendance=body.can_view_attendance,
        can_view_academics=body.can_view_academics,
        can_view_fees=body.can_view_fees,
        can_receive_alerts=body.can_receive_alerts,
        pickup_authorized=body.pickup_authorized,
        is_billing_contact=body.is_billing_contact,
        custody_notes=body.custody_notes.strip() if body.custody_notes else None,
        verification_status="pending",
        expires_at=body.expires_at,
    )
    session.add(link)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_link.created",
        target_type="student_guardian_link",
        target_id=str(link.id),
        metadata={
            "student_id": str(student.id),
            "guardian_id": str(guardian.id),
            "pickup_authorized": link.pickup_authorized,
        },
    )
    return StudentGuardianLinkSummary(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        student_name=student.full_name,
        admission_no=student.admission_no,
        guardian_id=link.guardian_id,
        relationship_type=link.relationship_type,
        can_view_attendance=link.can_view_attendance,
        can_view_academics=link.can_view_academics,
        can_view_fees=link.can_view_fees,
        can_receive_alerts=link.can_receive_alerts,
        pickup_authorized=link.pickup_authorized,
        is_billing_contact=link.is_billing_contact,
        custody_notes=link.custody_notes,
        verification_status=link.verification_status,
        verified_at=link.verified_at,
        expires_at=link.expires_at,
        revoked_at=link.revoked_at,
        revocation_reason=link.revocation_reason,
    )


@router.patch(
    "/schools/{school_id}/guardian-links/{link_id}",
    response_model=StudentGuardianLinkSummary,
    operation_id="updateGuardianLink",
)
async def update_guardian_link(
    link_id: uuid.UUID,
    body: StudentGuardianLinkUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> StudentGuardianLinkSummary:
    session, tenant = tenant_db
    row = (
        await session.execute(
            select(StudentGuardianLink, Student)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.id == link_id,
                Student.school_id == tenant.school_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian link not found")
    link, student = row

    for field in (
        "relationship_type",
        "can_view_attendance",
        "can_view_academics",
        "can_view_fees",
        "can_receive_alerts",
        "pickup_authorized",
        "is_billing_contact",
        "custody_notes",
        "expires_at",
    ):
        val = getattr(body, field)
        if val is not None:
            setattr(link, field, val.strip() if isinstance(val, str) else val)

    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_link.updated",
        target_type="student_guardian_link",
        target_id=str(link.id),
    )
    return StudentGuardianLinkSummary(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        student_name=student.full_name,
        admission_no=student.admission_no,
        guardian_id=link.guardian_id,
        relationship_type=link.relationship_type,
        can_view_attendance=link.can_view_attendance,
        can_view_academics=link.can_view_academics,
        can_view_fees=link.can_view_fees,
        can_receive_alerts=link.can_receive_alerts,
        pickup_authorized=link.pickup_authorized,
        is_billing_contact=link.is_billing_contact,
        custody_notes=link.custody_notes,
        verification_status=link.verification_status,
        verified_at=link.verified_at,
        expires_at=link.expires_at,
        revoked_at=link.revoked_at,
        revocation_reason=link.revocation_reason,
    )


@router.post(
    "/schools/{school_id}/guardian-links/{link_id}/verify",
    response_model=StudentGuardianLinkSummary,
    operation_id="verifyGuardianLink",
)
async def verify_guardian_link(
    link_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> StudentGuardianLinkSummary:
    session, tenant = tenant_db
    row = (
        await session.execute(
            select(StudentGuardianLink, Student)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.id == link_id,
                Student.school_id == tenant.school_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian link not found")
    link, student = row

    link.verification_status = "verified"
    link.verified_by_user_id = tenant.user_id
    link.verified_at = datetime.now(timezone.utc)
    link.revoked_at = None
    link.revoked_by_user_id = None
    link.revocation_reason = None
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_link.verified",
        target_type="student_guardian_link",
        target_id=str(link.id),
        metadata={"student_id": str(student.id), "guardian_id": str(link.guardian_id)},
    )
    return StudentGuardianLinkSummary(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        student_name=student.full_name,
        admission_no=student.admission_no,
        guardian_id=link.guardian_id,
        relationship_type=link.relationship_type,
        can_view_attendance=link.can_view_attendance,
        can_view_academics=link.can_view_academics,
        can_view_fees=link.can_view_fees,
        can_receive_alerts=link.can_receive_alerts,
        pickup_authorized=link.pickup_authorized,
        is_billing_contact=link.is_billing_contact,
        custody_notes=link.custody_notes,
        verification_status=link.verification_status,
        verified_at=link.verified_at,
        expires_at=link.expires_at,
        revoked_at=link.revoked_at,
        revocation_reason=link.revocation_reason,
    )


@router.post(
    "/schools/{school_id}/guardian-links/{link_id}/revoke",
    response_model=StudentGuardianLinkSummary,
    operation_id="revokeGuardianLink",
)
async def revoke_guardian_link(
    link_id: uuid.UUID,
    body: LinkRevokeRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> StudentGuardianLinkSummary:
    session, tenant = tenant_db
    row = (
        await session.execute(
            select(StudentGuardianLink, Student)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.id == link_id,
                Student.school_id == tenant.school_id,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian link not found")
    link, student = row

    link.verification_status = "revoked"
    link.revoked_by_user_id = tenant.user_id
    link.revoked_at = datetime.now(timezone.utc)
    link.revocation_reason = body.reason.strip()
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_link.revoked",
        target_type="student_guardian_link",
        target_id=str(link.id),
        reason=link.revocation_reason,
        metadata={"student_id": str(student.id), "guardian_id": str(link.guardian_id)},
    )
    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="guardian_link.revoked",
        aggregate_type="student_guardian_link",
        aggregate_id=str(link.id),
        payload={"student_id": str(student.id), "guardian_id": str(link.guardian_id)},
    )
    return StudentGuardianLinkSummary(
        id=link.id,
        school_id=link.school_id,
        student_id=link.student_id,
        student_name=student.full_name,
        admission_no=student.admission_no,
        guardian_id=link.guardian_id,
        relationship_type=link.relationship_type,
        can_view_attendance=link.can_view_attendance,
        can_view_academics=link.can_view_academics,
        can_view_fees=link.can_view_fees,
        can_receive_alerts=link.can_receive_alerts,
        pickup_authorized=link.pickup_authorized,
        is_billing_contact=link.is_billing_contact,
        custody_notes=link.custody_notes,
        verification_status=link.verification_status,
        verified_at=link.verified_at,
        expires_at=link.expires_at,
        revoked_at=link.revoked_at,
        revocation_reason=link.revocation_reason,
    )


@router.post(
    "/schools/{school_id}/guardians/{guardian_id}/invitations",
    response_model=GuardianInvitationCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createGuardianInvitation",
)
async def create_guardian_invitation(
    guardian_id: uuid.UUID,
    body: GuardianInvitationCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> GuardianInvitationCreatedResponse:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")

    target_contact = guardian.email or guardian.phone
    if not target_contact:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Add an email or phone number to this guardian first",
        )
    await refuse_operator_contact(
        session, "email" if guardian.email else "phone", target_contact
    )

    now = datetime.now(timezone.utc)
    # Only the newest link works, so a lost or leaked one can be replaced.
    await session.execute(
        update(GuardianInvitation)
        .where(
            GuardianInvitation.school_id == tenant.school_id,
            GuardianInvitation.guardian_id == guardian.id,
            GuardianInvitation.redeemed_at.is_(None),
            GuardianInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    raw_token = f"tlm_ginv_{secrets.token_urlsafe(24)}"
    expires_at = now + timedelta(hours=body.expires_in_hours)

    invitation = GuardianInvitation(
        school_id=tenant.school_id,
        guardian_id=guardian.id,
        token_hash=hash_token(raw_token),
        channel="email" if guardian.email else "phone",
        target_contact=target_contact,
        expires_at=expires_at,
        created_by_user_id=tenant.user_id,
    )
    session.add(invitation)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_invitation.issued",
        target_type="guardian_invitation",
        target_id=str(invitation.id),
        metadata={"guardian_id": str(guardian.id), "channel": invitation.channel},
    )
    return GuardianInvitationCreatedResponse(
        invitation_id=invitation.id,
        school_id=tenant.school_id,
        guardian_id=guardian.id,
        channel=invitation.channel,
        target_contact=invitation.target_contact,
        expires_at=invitation.expires_at,
        invite_token=raw_token,
    )


@router.post(
    "/schools/{school_id}/guardians/{guardian_id}/invitations/send",
    response_model=GuardianInvitationSendResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="sendGuardianInvitation",
)
async def send_guardian_invitation(
    guardian_id: uuid.UUID,
    request: Request,
    body: GuardianInvitationCreateRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> GuardianInvitationSendResponse:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")
    await _assert_guardian_campus_scope(session, tenant, guardian.id)
    if guardian.user_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This guardian account is already activated",
        )
    if not guardian.email:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Add an email address to this guardian before sending an invitation",
        )

    settings = request.app.state.settings
    public_url = settings.public_app_url.strip().rstrip("/")
    is_local_url = "localhost" in public_url or "127.0.0.1" in public_url
    if is_local_url and settings.app_env.strip().lower() == "production":
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="PUBLIC_APP_URL must be configured to a public domain before sending guardian invitations.",
        )

    now = datetime.now(timezone.utc)
    eligible_link = await session.scalar(
        select(StudentGuardianLink.id).where(
            StudentGuardianLink.school_id == tenant.school_id,
            StudentGuardianLink.guardian_id == guardian.id,
            StudentGuardianLink.verification_status.in_(["pending", "verified"]),
            StudentGuardianLink.revoked_at.is_(None),
            or_(
                StudentGuardianLink.expires_at.is_(None),
                StudentGuardianLink.expires_at > now,
            ),
        )
    )
    if eligible_link is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Link this guardian to at least one active student before sending an invitation",
        )

    email = guardian.email.strip().lower()
    await refuse_operator_contact(session, "email", email)

    # Serialize concurrent send attempts for the same guardian in this school.
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"guardian_invite:{tenant.school_id}:{guardian.id}", 0)))
    )

    recent_inv = await session.scalar(
        select(GuardianInvitation)
        .where(
            GuardianInvitation.school_id == tenant.school_id,
            GuardianInvitation.guardian_id == guardian.id,
            GuardianInvitation.redeemed_at.is_(None),
            GuardianInvitation.revoked_at.is_(None),
            GuardianInvitation.created_at >= now - timedelta(seconds=30),
        )
        .order_by(GuardianInvitation.created_at.desc())
        .limit(1)
    )
    if recent_inv is not None:
        recent_ev = await session.scalar(
            select(AuditEvent)
            .where(
                AuditEvent.school_id == tenant.school_id,
                AuditEvent.action == "guardian_invitation.delivery",
                AuditEvent.target_id == str(recent_inv.id),
            )
            .order_by(AuditEvent.occurred_at.desc())
            .limit(1)
        )
        if (
            recent_ev is not None
            and isinstance(recent_ev.metadata_json, dict)
            and recent_ev.metadata_json.get("delivery_outcome") == "sent"
        ):
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="An invitation was just sent. Please wait a moment before resending.",
            )

    await session.execute(
        update(GuardianInvitation)
        .where(
            GuardianInvitation.school_id == tenant.school_id,
            GuardianInvitation.guardian_id == guardian.id,
            GuardianInvitation.redeemed_at.is_(None),
            GuardianInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )

    expires_in_hours = body.expires_in_hours if body else 72
    raw_token = f"tlm_ginv_{secrets.token_urlsafe(24)}"
    expires_at = now + timedelta(hours=expires_in_hours)

    invitation = GuardianInvitation(
        school_id=tenant.school_id,
        guardian_id=guardian.id,
        token_hash=hash_token(raw_token),
        channel="email",
        target_contact=email,
        expires_at=expires_at,
        created_by_user_id=tenant.user_id,
    )
    session.add(invitation)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_invitation.issued",
        target_type="guardian_invitation",
        target_id=str(invitation.id),
        metadata={"guardian_id": str(guardian.id), "channel": "email"},
    )
    school_name = await session.scalar(select(School.name).where(School.id == tenant.school_id))
    await session.commit()

    invite_url = f"{public_url}/parent-invite#token={raw_token}"
    outcome = await send_message(
        settings,
        channel="email",
        destination=email,
        event_type="guardian.invitation",
        data={
            "school_name": school_name or "Your School",
            "full_name": guardian.full_name,
            "invite_url": invite_url,
            "expires_at": invitation.expires_at.isoformat(),
        },
    )

    # Record delivery outcome in a fresh transaction with school RLS context.
    async with request.app.state.db_session_factory() as delivery_db:
        async with delivery_db.begin():
            await set_transaction_school_context(delivery_db, tenant.school_id)
            await record_audit_event(
                delivery_db,
                school_id=tenant.school_id,
                actor_user_id=tenant.user_id,
                actor_context=tenant.context_type,
                action="guardian_invitation.delivery",
                target_type="guardian_invitation",
                target_id=str(invitation.id),
                metadata={"guardian_id": str(guardian.id), "delivery_outcome": outcome},
            )

    url_warning = (
        "PUBLIC_APP_URL is currently set to localhost; external devices will not be able to open the activation link until a public URL is configured in .env."
        if is_local_url
        else None
    )

    if outcome == "sent":
        msg = f"Invitation sent successfully to {email}."
    elif outcome == "development":
        msg = f"Invitation generated for {email}, but SMTP is disabled in development mode (no email was delivered)."
    else:
        msg = "Unable to send the invitation. Please check the guardian's email address and SMTP configuration, then retry."

    return GuardianInvitationSendResponse(
        invitation_id=invitation.id,
        school_id=tenant.school_id,
        guardian_id=guardian.id,
        target_email=email,
        expires_at=invitation.expires_at,
        email_sent=outcome == "sent",
        delivery_status=outcome,  # type: ignore[arg-type]
        message=msg,
        public_url_warning=url_warning,
    )


@router.post(
    "/schools/{school_id}/guardians/{guardian_id}/invitations/revoke",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="revokeGuardianInvitation",
)
async def revoke_guardian_invitation(
    guardian_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("guardians.verify")
    ),
) -> None:
    session, tenant = tenant_db
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id, Guardian.id == guardian_id
        )
    )
    if guardian is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Guardian not found")
    await _assert_guardian_campus_scope(session, tenant, guardian.id)
    now = datetime.now(timezone.utc)
    await session.execute(
        update(GuardianInvitation)
        .where(
            GuardianInvitation.school_id == tenant.school_id,
            GuardianInvitation.guardian_id == guardian.id,
            GuardianInvitation.redeemed_at.is_(None),
            GuardianInvitation.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="guardian_invitation.revoked",
        target_type="guardian",
        target_id=str(guardian.id),
        metadata={"guardian_id": str(guardian.id)},
    )


async def _link_guardian_account(
    session: AsyncSession,
    invite: GuardianInvitation,
    guardian: Guardian,
    user: User,
    now: datetime,
) -> Membership:
    """Give the account its guardian membership and use up the invitation."""
    refuse_operator(user)
    membership = await session.scalar(
        select(Membership).where(
            Membership.school_id == invite.school_id,
            Membership.user_id == user.id,
            Membership.context_type == "guardian",
        )
    )
    if membership is None:
        membership = Membership(
            school_id=invite.school_id,
            user_id=user.id,
            context_type="guardian",
            status="active",
        )
        session.add(membership)
        await session.flush()
    elif membership.status != "active":
        membership.status = "active"

    guardian.user_id = user.id
    guardian.membership_id = membership.id
    guardian.contact_verified_at = now
    if invite.channel == "phone" and not guardian.phone:
        guardian.phone = invite.target_contact
    if invite.channel == "email" and not guardian.email:
        guardian.email = invite.target_contact

    invite.redeemed_at = now
    invite.redeemed_by_user_id = user.id
    await session.flush()

    await record_audit_event(
        session,
        school_id=invite.school_id,
        actor_user_id=user.id,
        actor_context="guardian",
        action="guardian_invitation.redeemed",
        target_type="guardian_invitation",
        target_id=str(invite.id),
        metadata={"guardian_id": str(guardian.id)},
    )
    return membership


async def _load_open_invitation(
    session: AsyncSession, request: Request, token: str
) -> tuple[GuardianInvitation, Guardian, School, User | None]:
    """The invitation behind a parent's link, counting wrong guesses."""
    bucket = f"guardian_invite_ip:{get_client_ip(request)}"
    await check_db_throttle(session, bucket, max_attempts=20)
    # Locked, so one link cannot be used twice at the same moment.
    invite = await session.scalar(
        select(GuardianInvitation)
        .where(
            GuardianInvitation.token_hash == hash_token(token.strip()),
            GuardianInvitation.redeemed_at.is_(None),
            GuardianInvitation.revoked_at.is_(None),
            GuardianInvitation.expires_at > datetime.now(timezone.utc),
        )
        .with_for_update()
    )
    if invite is None:
        await record_db_attempt(session, bucket)
        await session.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This invite is wrong, already used or expired. Ask the school for a new one",
        )

    await set_transaction_school_context(session, invite.school_id, use_runtime_role=False)
    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == invite.school_id,
            Guardian.id == invite.guardian_id,
            Guardian.status == "active",
        )
    )
    school = await session.scalar(
        select(School).where(School.id == invite.school_id, School.status == "active")
    )
    if guardian is None or school is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This invite cannot be used now. Ask the school for help",
        )

    contact = User.email if invite.channel == "email" else User.phone
    user = await session.scalar(select(User).where(contact == invite.target_contact))
    # Setting a first password here would hand over an account made for someone's
    # other role, and operator accounts must stay separate from school roles.
    if user is not None and (
        user.is_platform_operator or user.account_state != "active" or not user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This contact belongs to an account that cannot accept a parent invite. "
                "Ask the school to use another email or phone number"
            ),
        )
    return invite, guardian, school, user


@router.post(
    "/guardian-invitations/preview",
    response_model=GuardianInvitationPreview,
    operation_id="previewGuardianInvitation",
)
async def preview_guardian_invitation(
    body: GuardianInvitationRedeemRequest, request: Request
) -> GuardianInvitationPreview:
    """Tell the holder of a valid link who it is for. Changes nothing."""
    async with request.app.state.db_session_factory() as session:
        invite, guardian, school, user = await _load_open_invitation(session, request, body.token)
        return GuardianInvitationPreview(
            school_name=school.name,
            guardian_name=guardian.full_name,
            login_identifier=invite.target_contact,
            has_account=user is not None,
        )


@router.post(
    "/guardian-invitations/accept",
    response_model=GuardianInvitationAcceptResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="acceptGuardianInvitation",
)
async def accept_guardian_invitation(
    body: GuardianInvitationAcceptRequest, request: Request
) -> GuardianInvitationAcceptResponse:
    """Create the parent's account, or join the one they have, and link their children.

    Opens no session: the parent then signs in through the normal sign-in.
    """
    adapter = get_identity_adapter(request.app.state.settings)
    now = datetime.now(timezone.utc)
    async with request.app.state.db_session_factory() as session:
        invite, guardian, school, user = await _load_open_invitation(session, request, body.token)
        created = user is None
        if user is None:
            # Left unverified: the school may have passed the link on by any route.
            user = User(
                full_name=guardian.full_name,
                account_state="active",
                password_hash=adapter.hash_password(body.password),
                **{invite.channel: invite.target_contact},
            )
            session.add(user)
            try:
                await session.flush()
            except IntegrityError as exc:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account was just created for this contact. Open the invite again",
                ) from exc
        else:
            bucket = f"guardian_invite_user:{user.id}"
            await check_db_throttle(session, bucket)
            if not adapter.verify_password(body.password, user.password_hash or ""):
                await record_db_attempt(session, bucket)
                await session.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="That is not the current password of this account",
                )

        await _link_guardian_account(session, invite, guardian, user, now)
        await session.commit()
        return GuardianInvitationAcceptResponse(
            school_id=school.id,
            school_name=school.name,
            login_identifier=invite.target_contact,
            account_created=created,
        )


@router.post(
    "/guardian-invitations/redeem",
    response_model=GuardianInvitationRedeemResponse,
    operation_id="redeemGuardianInvitation",
)
async def redeem_guardian_invitation(
    body: GuardianInvitationRedeemRequest,
    request: Request,
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> GuardianInvitationRedeemResponse:
    session_factory = request.app.state.db_session_factory
    enforce_runtime_role = request.app.state.settings.enforce_runtime_role
    token_hashed = hash_token(body.token.strip())
    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        async with session.begin():
            invite = await session.scalar(
                select(GuardianInvitation).where(GuardianInvitation.token_hash == token_hashed)
            )
            if invite is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Guardian invitation not found"
                )

            await set_transaction_school_context(
                session, invite.school_id, use_runtime_role=enforce_runtime_role
            )

            if invite.redeemed_at is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Guardian invitation already redeemed",
                )
            if invite.revoked_at is not None or invite.expires_at <= now:
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="Guardian invitation expired or revoked",
                )

            guardian = await session.scalar(
                select(Guardian).where(
                    Guardian.school_id == invite.school_id,
                    Guardian.id == invite.guardian_id,
                )
            )
            if guardian is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Guardian profile not found"
                )

            user = await session.scalar(select(User).where(User.id == user_id))
            if user is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

            school = await session.scalar(select(School).where(School.id == invite.school_id))
            assert school is not None

            membership = await _link_guardian_account(session, invite, guardian, user, now)

            return GuardianInvitationRedeemResponse(
                school_id=invite.school_id,
                school_name=school.name,
                guardian_id=guardian.id,
                membership_id=membership.id,
                redeemed_at=now,
            )


@router.get(
    "/family/children",
    response_model=list[FamilyChildSummary],
    operation_id="listFamilyChildren",
)
async def list_family_children(
    request: Request,
    response: Response,
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> list[FamilyChildSummary]:
    """Return only explicitly verified, non-expired, non-revoked children for this user."""
    session_factory = request.app.state.db_session_factory
    enforce_runtime_role = request.app.state.settings.enforce_runtime_role
    now = datetime.now(timezone.utc)
    results: list[FamilyChildSummary] = []
    has_pending = False

    async with session_factory() as session:
        async with session.begin():
            memberships = (
                await session.scalars(
                    select(Membership).where(
                        Membership.user_id == user_id,
                        Membership.context_type == "guardian",
                        Membership.status == "active",
                    )
                )
            ).all()

            for membership in memberships:
                await set_transaction_school_context(
                    session, membership.school_id, use_runtime_role=enforce_runtime_role
                )
                school = await session.scalar(
                    select(School).where(School.id == membership.school_id)
                )
                if school is None:
                    continue

                branding_setting = await session.scalar(
                    select(SchoolSetting).where(
                        SchoolSetting.school_id == school.id,
                        SchoolSetting.key == "branding_policy",
                    )
                )
                branding = (
                    SchoolBrandingSummary.model_validate(branding_setting.value)
                    if branding_setting is not None
                    else SchoolBrandingSummary()
                )

                rows = (
                    await session.execute(
                        select(StudentGuardianLink, Student, Guardian)
                        .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
                        .join(Student, Student.id == StudentGuardianLink.student_id)
                        .where(
                            Guardian.school_id == membership.school_id,
                            Guardian.user_id == user_id,
                            StudentGuardianLink.school_id == membership.school_id,
                            Student.school_id == membership.school_id,
                        )
                        .order_by(Student.full_name.asc())
                    )
                ).all()

                for link, student, _ in rows:
                    if (
                        link.verification_status == "pending"
                        and link.revoked_at is None
                        and (link.expires_at is None or link.expires_at > now)
                    ):
                        has_pending = True
                    if not _is_link_currently_active(link, now):
                        continue
                    results.append(
                        FamilyChildSummary(
                            link_id=link.id,
                            school_id=school.id,
                            school_name=school.name,
                            school_locale=school.locale,
                            branding=branding,
                            student_id=student.id,
                            admission_no=student.admission_no,
                            full_name=student.full_name,
                            relationship_type=link.relationship_type,
                            can_view_attendance=link.can_view_attendance,
                            can_view_academics=link.can_view_academics,
                            can_view_fees=link.can_view_fees,
                            can_receive_alerts=link.can_receive_alerts,
                            pickup_authorized=link.pickup_authorized,
                            is_billing_contact=link.is_billing_contact,
                            expires_at=link.expires_at,
                        )
                    )
    # Keep the verified-only list contract without disclosing pending child details.
    response.headers["X-Family-Verification-Pending"] = "true" if has_pending else "false"
    return results


@router.get(
    "/schools/{school_id}/family/children/{student_id}",
    response_model=FamilyChildDetailResponse,
    operation_id="getFamilyChildDetail",
)
async def get_family_child_detail(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FamilyChildDetailResponse:
    session, tenant = tenant_db
    now = datetime.now(timezone.utc)
    school = await session.scalar(select(School).where(School.id == tenant.school_id))
    assert school is not None

    row = (
        await session.execute(
            select(StudentGuardianLink, Student, Guardian)
            .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
            .join(Student, Student.id == StudentGuardianLink.student_id)
            .where(
                Guardian.school_id == tenant.school_id,
                Guardian.user_id == tenant.user_id,
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.student_id == student_id,
                Student.school_id == tenant.school_id,
            )
        )
    ).first()
    if row is None or not _is_link_currently_active(row[0], now):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified guardian link required for this student",
        )

    link, student, _ = row
    branding_setting = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school.id,
            SchoolSetting.key == "branding_policy",
        )
    )
    branding = (
        SchoolBrandingSummary.model_validate(branding_setting.value)
        if branding_setting is not None
        else SchoolBrandingSummary()
    )
    enrolment_row = (
        await session.execute(
            select(Enrolment, Section, ClassLevel)
            .join(Section, Section.id == Enrolment.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                Enrolment.school_id == tenant.school_id,
                Enrolment.student_id == student.id,
                Enrolment.status == "active",
                Enrolment.starts_on <= school_day(tenant.school_id),
                Enrolment.ends_on.is_(None) | (Enrolment.ends_on >= school_day(tenant.school_id)), 
                Section.school_id == tenant.school_id,
                ClassLevel.school_id == tenant.school_id,
            )
        )
    ).first()
    current_section_name = (
        f"{enrolment_row[2].name} - {enrolment_row[1].name}" if enrolment_row else None
    )
    current_roll_no = enrolment_row[0].roll_no if enrolment_row else None

    return FamilyChildDetailResponse(
        link_id=link.id,
        school_id=school.id,
        school_name=school.name,
        school_locale=school.locale,
        branding=branding,
        student_id=student.id,
        admission_no=student.admission_no,
        full_name=student.full_name,
        relationship_type=link.relationship_type,
        can_view_attendance=link.can_view_attendance,
        can_view_academics=link.can_view_academics,
        can_view_fees=link.can_view_fees,
        can_receive_alerts=link.can_receive_alerts,
        pickup_authorized=link.pickup_authorized,
        is_billing_contact=link.is_billing_contact,
        expires_at=link.expires_at,
        date_of_birth=student.date_of_birth.isoformat() if student.date_of_birth else None,
        gender=student.gender,
        status=student.current_status,
        current_section_name=current_section_name,
        current_roll_no=current_roll_no,
    )
