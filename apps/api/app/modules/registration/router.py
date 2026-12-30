"""Hybrid school registration: owner self-service application + operator review.

Method A (operator provisions a school by hand) stays in `platform/router.py`.
Both methods converge on `platform.provisioning.provision_school`, so a tenant
created by either route is identical, and on `registration.activation` for the
owner's first password.

Public endpoints here are unauthenticated by necessity - the applicant has no
account yet - so each one is throttled and every applicant-held secret (tracking
token, activation token, verification code) is stored only as a SHA-256 hash and
compared with `hmac.compare_digest`.
"""

from __future__ import annotations

import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import set_transaction_school_context
from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.auth.service import (
    check_db_throttle,
    get_client_ip,
    record_db_attempt,
)
from app.modules.auth.otp import (
    CODE_TTL,
    PURPOSE_SCHOOL_REGISTRATION,
    RESEND_COOLDOWN,
    consume_code,
    issue_code,
    mark_delivery_failed,
)
from app.modules.platform.models import Plan
from app.modules.platform.provisioning import provision_school
from app.modules.platform.router import require_platform_operator
from app.modules.registration.activation import (
    deliver_owner_activation,
    hash_secret,
    issue_owner_activation,
)
from app.modules.registration.delivery import send_message, verification_mode
from app.modules.registration.models import OwnerActivation, SchoolRegistrationRequest
from app.modules.registration.schemas import (
    ActivationRequest,
    ActivationResponse,
    RegistrationApproveRequest,
    RegistrationApproveResponse,
    RegistrationChannelOption,
    RegistrationOptions,
    RegistrationPublicPlan,
    RegistrationRequestSummary,
    RegistrationSendCodeResponse,
    RegistrationRespondRequest,
    RegistrationReviewRequest,
    RegistrationStatus,
    RegistrationStatusResponse,
    RegistrationSubmitRequest,
    RegistrationSubmitResponse,
    RegistrationTrackingRequest,
    RegistrationVerifyRequest,
)
from app.modules.tenancy.accounts import refuse_operator_contact
from app.modules.tenancy.models import Membership, School, User

public_router = APIRouter(prefix="/registration", tags=["registration"])
operator_router = APIRouter(prefix="/platform/registration-requests", tags=["registration-admin"])


def _verified_contact(row: SchoolRegistrationRequest) -> str:
    """The address the applicant proved they control."""
    return (row.owner_phone or "") if row.contact_channel == "phone" else row.owner_email


def _summary(
    row: SchoolRegistrationRequest, *, existing_account: bool = False
) -> RegistrationRequestSummary:
    return RegistrationRequestSummary(
        id=row.id,
        school_name=row.school_name,
        requested_slug=row.requested_slug,
        city=row.city,
        estimated_students=row.estimated_students,
        owner_full_name=row.owner_full_name,
        owner_email=row.owner_email,
        owner_phone=row.owner_phone,
        plan_code=row.plan_code,
        locale=row.locale,
        status=row.status,  # type: ignore[arg-type]
        contact_channel=row.contact_channel,  # type: ignore[arg-type]
        contact_verified_at=row.contact_verified_at,
        existing_account=existing_account,
        review_note=row.review_note,
        applicant_response=row.applicant_response,
        applicant_responded_at=row.applicant_responded_at,
        reviewed_at=row.reviewed_at,
        provisioned_school_id=row.provisioned_school_id,
        activated_at=row.activated_at,
        created_at=row.created_at,
    )


def _status_response(
    row: SchoolRegistrationRequest, *, activation_pending: bool = False
) -> RegistrationStatusResponse:
    email_verified_at = row.contact_verified_at if row.contact_channel == "email" else None
    return RegistrationStatusResponse(
        tracking_ref=row.tracking_ref,
        status=row.status,  # type: ignore[arg-type]
        school_name=row.school_name,
        requested_slug=row.requested_slug,
        plan_code=row.plan_code,
        owner_full_name=row.owner_full_name,
        owner_email=row.owner_email,
        contact_channel=row.contact_channel,  # type: ignore[arg-type]
        review_note=row.review_note,
        applicant_response=row.applicant_response,
        contact_verified=row.contact_verified_at is not None,
        email_verified=email_verified_at is not None,
        email_verified_at=email_verified_at,
        submitted_at=row.created_at,
        reviewed_at=row.reviewed_at,
        activation_pending=activation_pending,
    )


async def _load_by_tracking(
    db: AsyncSession, request: Request, body: RegistrationTrackingRequest, *, lock: bool = False
) -> SchoolRegistrationRequest:
    """Authorise an applicant by reference + token, counting failed guesses."""
    bucket = f"registration_tracking_ip:{get_client_ip(request)}"
    await check_db_throttle(
        db, bucket, max_attempts=20, detail="Too many failed lookups. Try again later."
    )
    stmt = select(SchoolRegistrationRequest).where(
        SchoolRegistrationRequest.tracking_ref == body.tracking_ref.strip().upper()
    )
    row = await db.scalar(stmt.with_for_update() if lock else stmt)
    # Compare whether or not the row exists, so an unknown reference and a
    # wrong token are indistinguishable from outside.
    expected = row.tracking_token_hash if row is not None else hash_secret("absent")
    matches = hmac.compare_digest(expected, hash_secret(body.tracking_token.strip()))
    if row is None or not matches:
        await record_db_attempt(db, bucket)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registration found for that reference and token",
        )
    return row


async def _notify_applicant(request: Request, row: SchoolRegistrationRequest) -> None:
    """Best-effort status notice. The status page stays the source of truth."""
    await send_message(
        request.app.state.settings,
        channel=row.contact_channel,
        destination=_verified_contact(row),
        event_type="registration.status_changed",
        data={
            "school_name": row.school_name,
            "tracking_ref": row.tracking_ref,
            "status": row.status,
            "note": row.review_note,
        },
    )


# --------------------------------------------------------------- public ----


@public_router.get(
    "/options", response_model=RegistrationOptions, operation_id="getRegistrationOptions"
)
async def get_registration_options(request: Request) -> RegistrationOptions:
    """Plans and verification channels an applicant can use. Public by design."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        rows = (
            await db.scalars(
                select(Plan).where(Plan.is_active.is_(True)).order_by(Plan.monthly_price_paisa)
            )
        ).all()
    channels = []
    for channel in ("email", "phone"):
        mode = verification_mode(settings, channel)
        if mode != "unavailable":
            channels.append(RegistrationChannelOption(channel=channel, mode=mode))
    return RegistrationOptions(
        plans=[
            RegistrationPublicPlan(
                code=p.code,
                name=p.name,
                monthly_price_paisa=p.monthly_price_paisa,
                currency="PKR",
            )
            for p in rows
        ],
        channels=channels,
    )


@public_router.post(
    "/requests",
    response_model=RegistrationSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="submitSchoolRegistration",
)
async def submit_school_registration(
    body: RegistrationSubmitRequest,
    request: Request,
) -> RegistrationSubmitResponse:
    """An owner applies. Creates nothing but the application itself."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    ip_bucket = f"registration_submit_ip:{get_client_ip(request)}"

    # Refuse up front rather than accept an application nobody can verify.
    if verification_mode(settings, body.contact_channel) == "unavailable":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Verification by {body.contact_channel} is not available right now",
        )

    async with session_factory() as db:
        await check_db_throttle(
            db,
            ip_bucket,
            max_attempts=5,
            detail="Too many registration attempts from this network; try again later.",
        )
        await record_db_attempt(db, ip_bucket)
        await db.commit()

        slug = body.requested_slug.strip().lower()
        plan = await db.scalar(
            select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True))
        )
        if plan is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

        # Only a live tenant blocks an address. Pending applications do not, so
        # nobody can reserve an address by applying; the operator settles ties.
        if await db.scalar(select(School.id).where(School.slug == slug)) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="That school address is already taken",
            )

        tracking_token = secrets.token_urlsafe(32)
        row = SchoolRegistrationRequest(
            school_name=body.school_name.strip(),
            requested_slug=slug,
            city=(body.city or "").strip() or None,
            locale=body.locale,
            estimated_students=body.estimated_students,
            owner_full_name=body.owner_full_name.strip(),
            owner_email=body.owner_email,
            owner_phone=body.owner_phone,
            plan_code=plan.code,
            status="pending_verification",
            contact_channel=body.contact_channel,
            tracking_ref=f"REG-{secrets.token_hex(4).upper()}",
            tracking_token_hash=hash_secret(tracking_token),
        )
        db.add(row)
        await db.commit()

    return RegistrationSubmitResponse(
        request_id=row.id,
        tracking_ref=row.tracking_ref,
        tracking_token=tracking_token,
        status="pending_verification",
        contact_channel=body.contact_channel,
    )


@public_router.post(
    "/requests/send-code",
    response_model=RegistrationSendCodeResponse,
    operation_id="sendSchoolRegistrationCode",
)
async def send_school_registration_code(
    body: RegistrationTrackingRequest, request: Request
) -> RegistrationSendCodeResponse:
    """Send a verification code, replacing any earlier one."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await _load_by_tracking(db, request, body, lock=True)
        if row.status != "pending_verification":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This application is already verified",
            )
        if verification_mode(settings, row.contact_channel) == "unavailable":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Verification by {row.contact_channel} is not available right now",
            )
        # issue_code limits each destination; this limits one network mailing many.
        ip_bucket = f"registration_code_ip:{get_client_ip(request)}"
        await check_db_throttle(
            db,
            ip_bucket,
            max_attempts=20,
            window_seconds=3600,
            detail="Too many codes requested from this network. Please try again later.",
        )
        await record_db_attempt(db, ip_bucket)
        challenge, code = await issue_code(
            db,
            settings,
            purpose=PURPOSE_SCHOOL_REGISTRATION,
            channel=row.contact_channel,
            destination=_verified_contact(row),
        )
        await db.commit()

    # Sent after the commit, so no lock is held while the mail server answers.
    outcome = await send_message(
        settings,
        channel=row.contact_channel,
        destination=challenge.destination,
        event_type="registration.verification_code",
        data={
            "school_name": row.school_name,
            "code": code,
            "expires_in_minutes": int(CODE_TTL.total_seconds() // 60),
        },
    )
    if outcome not in ("sent", "development"):
        async with session_factory() as db:
            await mark_delivery_failed(db, challenge.id)
            await db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="We could not send your code. Check the address and try again.",
        )
    return RegistrationSendCodeResponse(
        contact_channel=row.contact_channel,  # type: ignore[arg-type]
        delivery=outcome,  # type: ignore[arg-type]
        expires_in_seconds=int(CODE_TTL.total_seconds()),
        resend_after_seconds=int(RESEND_COOLDOWN.total_seconds()),
        dev_verification_code=(
            code if outcome == "development" and row.contact_channel == "phone" else None
        ),
    )


@public_router.post(
    "/requests/verify",
    response_model=RegistrationStatusResponse,
    operation_id="verifySchoolRegistrationContact",
)
async def verify_school_registration_contact(
    body: RegistrationVerifyRequest,
    request: Request,
) -> RegistrationStatusResponse:
    """Prove control of the contact before an operator sees the application."""
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await _load_by_tracking(db, request, body, lock=True)
        if row.status != "pending_verification":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This application is already verified",
            )

        await consume_code(
            db,
            request.app.state.settings,
            purpose=PURPOSE_SCHOOL_REGISTRATION,
            channel=row.contact_channel,
            destination=_verified_contact(row),
            code=body.code,
        )

        # A platform admin's address cannot own a school. Asked after the code,
        # like the check below, so a stranger learns nothing.
        await refuse_operator_contact(db, row.contact_channel, _verified_contact(row))

        # Checked only now: before the contact is proven, the answer would tell
        # a stranger who has applied, or let them block someone else.
        same_contact = (
            SchoolRegistrationRequest.owner_phone == row.owner_phone
            if row.contact_channel == "phone"
            else SchoolRegistrationRequest.owner_email == row.owner_email
        )
        open_duplicate = await db.scalar(
            select(SchoolRegistrationRequest.id)
            .where(
                same_contact,
                SchoolRegistrationRequest.contact_channel == row.contact_channel,
                SchoolRegistrationRequest.id != row.id,
                SchoolRegistrationRequest.status.in_(("pending_review", "info_requested")),
            )
            .limit(1)
        )
        if open_duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="You already have an application under review",
            )

        # Saved together with the spent code: both happen or neither does.
        row.contact_verified_at = datetime.now(timezone.utc)
        row.status = "pending_review"
        await db.commit()
        return _status_response(row)


@public_router.post(
    "/requests/status",
    response_model=RegistrationStatusResponse,
    operation_id="getSchoolRegistrationStatus",
)
async def get_school_registration_status(
    body: RegistrationTrackingRequest, request: Request
) -> RegistrationStatusResponse:
    """The applicant follows their own application."""
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await _load_by_tracking(db, request, body)
        pending = False
        if row.status == "approved" and row.owner_user_id is not None:
            owner = await db.get(User, row.owner_user_id)
            pending = owner is not None and owner.account_state == "invited"
        return _status_response(row, activation_pending=pending)


@public_router.post(
    "/requests/respond",
    response_model=RegistrationStatusResponse,
    operation_id="respondToRegistrationInfoRequest",
)
async def respond_to_registration_info_request(
    body: RegistrationRespondRequest, request: Request
) -> RegistrationStatusResponse:
    """Answer an operator's question and return the application to the queue."""
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await _load_by_tracking(db, request, body, lock=True)
        if row.status != "info_requested":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No information is being requested for this application",
            )
        row.applicant_response = body.message.strip()
        row.applicant_responded_at = datetime.now(timezone.utc)
        row.status = "pending_review"
        await db.commit()
        return _status_response(row)


@public_router.post(
    "/activate", response_model=ActivationResponse, operation_id="activateSchoolOwnerAccount"
)
async def activate_school_owner_account(
    body: ActivationRequest,
    request: Request,
) -> ActivationResponse:
    """The owner sets their own first password.

    It is chosen here and nowhere else, which keeps it out of any Platform
    Operator's hands. Serves both registration methods.
    """
    session_factory = request.app.state.db_session_factory
    adapter = LocalTestIdentityAdapter()
    bucket = f"registration_activate_ip:{get_client_ip(request)}"

    async with session_factory() as db:
        await check_db_throttle(db, bucket, max_attempts=10, detail="Too many activation attempts.")
        now = datetime.now(timezone.utc)
        # Locked, so two submissions of one link cannot both set a password.
        activation = await db.scalar(
            select(OwnerActivation)
            .where(
                OwnerActivation.token_hash == hash_secret(body.token.strip()),
                OwnerActivation.consumed_at.is_(None),
                OwnerActivation.expires_at > now,
            )
            .with_for_update()
        )
        owner = await db.get(User, activation.user_id) if activation is not None else None
        # Only a never-activated account: this must not become a password reset.
        if activation is None or owner is None or owner.account_state != "invited":
            await record_db_attempt(db, bucket)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Activation link is invalid, already used, or expired",
            )

        school = await db.scalar(
            select(School)
            .join(Membership, Membership.school_id == School.id)
            .where(Membership.user_id == owner.id, Membership.status == "active")
            .order_by(Membership.created_at.asc())
            .limit(1)
        )
        if school is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Provisioned school is no longer available",
            )

        owner.password_hash = adapter.hash_password(body.password)
        owner.account_state = "active"
        # The link reached this contact, so exactly this contact is proven.
        if activation.channel == "email":
            owner.email_verified_at = now
        else:
            owner.phone_verified_at = now
        activation.consumed_at = now

        applications = await db.scalars(
            select(SchoolRegistrationRequest).where(
                SchoolRegistrationRequest.owner_user_id == owner.id,
                SchoolRegistrationRequest.activated_at.is_(None),
            )
        )
        for application in applications:
            application.activated_at = now

        await set_transaction_school_context(db, school.id, use_runtime_role=False)
        await record_audit_event(
            db,
            school_id=school.id,
            actor_user_id=owner.id,
            actor_context="school_owner",
            action="school.owner_activated",
            target_type="user",
            target_id=str(owner.id),
        )
        await db.commit()

        return ActivationResponse(
            activated=True,
            login_identifier=owner.email or owner.phone or "",
            school_slug=school.slug,
        )


# ------------------------------------------------------------- operator ----


@operator_router.get(
    "", response_model=list[RegistrationRequestSummary], operation_id="listRegistrationRequests"
)
async def list_registration_requests(
    request: Request,
    status_filter: RegistrationStatus | None = None,
    _: User = Depends(require_platform_operator),
) -> list[RegistrationRequestSummary]:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        stmt = select(SchoolRegistrationRequest).order_by(
            SchoolRegistrationRequest.created_at.desc()
        )
        if status_filter:
            stmt = stmt.where(SchoolRegistrationRequest.status == status_filter)
        rows = (await db.scalars(stmt.limit(200))).all()

        # Only for open, verified applications: that is where it changes the decision.
        contacts = {
            _verified_contact(r)
            for r in rows
            if r.status in ("pending_review", "info_requested")
        }
        known: set[str] = set()
        if contacts:
            for email, phone in await db.execute(
                select(User.email, User.phone).where(
                    or_(User.email.in_(contacts), User.phone.in_(contacts))
                )
            ):
                known.update(c for c in (email, phone) if c)
        return [
            _summary(
                r,
                existing_account=(
                    r.status in ("pending_review", "info_requested")
                    and _verified_contact(r) in known
                ),
            )
            for r in rows
        ]


@operator_router.post(
    "/{request_id}/approve",
    response_model=RegistrationApproveResponse,
    operation_id="approveRegistrationRequest",
)
async def approve_registration_request(
    request_id: uuid.UUID,
    body: RegistrationApproveRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> RegistrationApproveResponse:
    """Provision the tenant, at most once per application."""
    session_factory = request.app.state.db_session_factory
    activation: tuple[OwnerActivation, str] | None = None

    try:
        async with session_factory() as db:
            async with db.begin():
                row = await db.get(SchoolRegistrationRequest, request_id, with_for_update=True)
                if row is None:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND, detail="Request not found"
                    )

                # Duplicate-provisioning guard: concurrent approvals queue on the
                # row lock, and the loser sees the winner's school here.
                if row.provisioned_school_id is not None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="This request has already provisioned a school",
                    )
                if row.status not in ("pending_review", "info_requested"):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=f"Cannot approve a request in state '{row.status}'",
                    )
                if row.contact_verified_at is None:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Applicant has not verified their contact address",
                    )

                # Only the proven contact becomes a sign-in identity. The other
                # one is unproven and might belong to somebody else.
                by_phone = row.contact_channel == "phone"
                result = await provision_school(
                    db,
                    slug=(body.slug or row.requested_slug),
                    name=row.school_name,
                    locale=row.locale,
                    owner_email=None if by_phone else row.owner_email,
                    owner_phone=row.owner_phone if by_phone else None,
                    owner_name=row.owner_full_name,
                    # No password: the owner sets it through the activation link.
                    owner_password_hash=None,
                    plan_code=(body.plan_code or row.plan_code),
                    subscription_status=body.subscription_status,
                    actor_user_id=operator.id,
                    actor_context="platform_operator",
                    reuse_existing_user=body.reuse_existing_user,
                    owner_account_state="invited",
                    audit_action="school.registration_approved",
                    audit_metadata={"tracking_ref": row.tracking_ref, "route": "self_registration"},
                )
                owner = result.owner_user
                if owner.account_state not in ("active", "invited"):
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="The existing account for this contact cannot be made a school owner",
                    )
                # An account that can already sign in keeps its own password.
                if owner.account_state == "invited":
                    activation = await issue_owner_activation(
                        db, owner=owner, issued_by_user_id=operator.id
                    )

                row.status = "approved"
                row.provisioned_school_id = result.school.id
                row.owner_user_id = owner.id
                row.reviewed_by_user_id = operator.id
                row.reviewed_at = datetime.now(timezone.utc)
                row.review_note = body.note

                response = RegistrationApproveResponse(
                    request_id=row.id,
                    school_id=result.school.id,
                    slug=result.school.slug,
                    subscription_status=result.subscription.status,
                )
    except IntegrityError as exc:
        # Two different applications for one address or contact, approved at once.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That school address or owner account was just taken",
        ) from exc

    # Sent only once the school is committed.
    if activation is not None:
        response.owner_activation = await deliver_owner_activation(
            request.app.state.settings,
            activation=activation[0],
            raw_token=activation[1],
            school_name=row.school_name,
        )
    else:
        await _notify_applicant(request, row)
    return response


@operator_router.post(
    "/{request_id}/reject",
    response_model=RegistrationRequestSummary,
    operation_id="rejectRegistrationRequest",
)
async def reject_registration_request(
    request_id: uuid.UUID,
    body: RegistrationReviewRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> RegistrationRequestSummary:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await db.get(SchoolRegistrationRequest, request_id, with_for_update=True)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
        if row.provisioned_school_id is not None or row.status in ("approved", "rejected"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot reject a request in state '{row.status}'",
            )
        row.status = "rejected"
        row.review_note = body.note.strip()
        row.reviewed_by_user_id = operator.id
        row.reviewed_at = datetime.now(timezone.utc)
        await db.commit()
    await _notify_applicant(request, row)
    return _summary(row)


@operator_router.post(
    "/{request_id}/request-info",
    response_model=RegistrationRequestSummary,
    operation_id="requestRegistrationInfo",
)
async def request_registration_info(
    request_id: uuid.UUID,
    body: RegistrationReviewRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> RegistrationRequestSummary:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        row = await db.get(SchoolRegistrationRequest, request_id, with_for_update=True)
        if row is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
        if row.status not in ("pending_review", "info_requested"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot request information for a request in state '{row.status}'",
            )
        row.status = "info_requested"
        row.review_note = body.note.strip()
        row.reviewed_by_user_id = operator.id
        row.reviewed_at = datetime.now(timezone.utc)
        await db.commit()
    await _notify_applicant(request, row)
    return _summary(row)
