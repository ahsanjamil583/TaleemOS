import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import ContactVerification, UserSession
from app.modules.auth.schemas import (
    ContextSwitchRequest,
    MeResponse,
    MfaVerifyRequest,
    SchoolMembershipSummary,
    SessionCreateRequest,
    SessionResponse,
    SessionSummary,
    VerificationChallengeResponse,
    VerificationConfirmInput,
    VerificationRequestInput,
)
from app.modules.auth.service import (
    SESSION_COOKIE_NAME,
    check_db_throttle,
    clear_db_attempts,
    clear_session_cookies,
    create_user_session,
    create_verification_challenge,
    get_client_ip,
    get_identity_adapter,
    hash_token,
    is_user_privileged,
    load_valid_session,
    record_db_attempt,
    rotate_session_after_mfa,
    set_session_cookies,
    verify_csrf_token,
)
from app.modules.tenancy.models import Membership, Role, RoleGrant, School, User

router = APIRouter(tags=["auth"])


async def _require_session(
    request: Request,
    *,
    require_mfa: bool = True,
) -> tuple[AsyncSession, UserSession, User]:
    session_factory = request.app.state.db_session_factory
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    async with session_factory() as db:
        async with db.begin():
            loaded = await load_valid_session(db, raw_token)
            if loaded is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid or expired session",
                )
            session_row, user = loaded
            verify_csrf_token(request, session_row)

            if require_mfa:
                privileged = await is_user_privileged(db, user)
                if privileged and session_row.mfa_verified_at is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="MFA verification required for privileged account",
                    )
            return db, session_row, user


async def require_verified_session(
    request: Request,
) -> tuple[UserSession, User]:
    """Dependency returning verified (session_row, user) for auth endpoints."""
    session_factory = request.app.state.db_session_factory
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    async with session_factory() as db:
        loaded = await load_valid_session(db, raw_token)
        if loaded is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session",
            )
        session_row, user = loaded
        verify_csrf_token(request, session_row)
        privileged = await is_user_privileged(db, user)
        if (privileged or user.mfa_enabled) and session_row.mfa_verified_at is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="MFA verification required for privileged account",
            )
        return session_row, user


@router.post("/sessions", response_model=SessionResponse, operation_id="createSession")
async def create_session(
    body: SessionCreateRequest,
    request: Request,
    response: Response,
) -> SessionResponse:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    adapter = get_identity_adapter(settings)
    identifier = body.identifier.strip().lower()
    client_ip = get_client_ip(request)
    login_bucket = f"login:{identifier}:{client_ip}"
    ip_bucket = f"login_ip:{client_ip}"

    async with session_factory() as db:
        await check_db_throttle(db, login_bucket, max_attempts=5)
        await check_db_throttle(db, ip_bucket, max_attempts=20)
        user = await db.scalar(
            select(User).where(
                or_(User.email == identifier, User.phone == identifier),
                User.account_state == "active",
            )
        )
        if user is None or not user.password_hash or not adapter.verify_password(
            body.password, user.password_hash
        ):
            await record_db_attempt(db, login_bucket)
            await record_db_attempt(db, ip_bucket)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
            )

        await clear_db_attempts(db, login_bucket)
        privileged = await is_user_privileged(db, user)
        mfa_required = privileged or user.mfa_enabled

        mfa_verified = not mfa_required
        if mfa_required and body.mfa_code is not None:
            if not adapter.verify_mfa_code(user.mfa_secret, body.mfa_code):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid MFA code",
                )
            mfa_verified = True

        session_row, raw_token = await create_user_session(
            db, user=user, settings=settings, mfa_verified=mfa_verified
        )
        await db.commit()
        set_session_cookies(
            response,
            raw_token=raw_token,
            csrf_token=session_row.csrf_token,
            settings=settings,
        )
        return SessionResponse(
            session_id=session_row.id,
            mfa_required=mfa_required,
            mfa_verified=mfa_verified,
            active_school_id=session_row.active_school_id,
            active_context_type=session_row.active_context_type,  # type: ignore[arg-type]
            expires_at=session_row.expires_at,
        )


@router.post("/sessions/mfa", response_model=SessionResponse, operation_id="verifySessionMfa")
async def verify_session_mfa(
    body: MfaVerifyRequest,
    request: Request,
    response: Response,
) -> SessionResponse:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    adapter = get_identity_adapter(settings)
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    async with session_factory() as db:
        loaded = await load_valid_session(db, raw_token)
        if loaded is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session",
            )
        session_row, user = loaded
        verify_csrf_token(request, session_row)

        mfa_bucket = f"mfa:{session_row.id}"
        try:
            await check_db_throttle(
                db,
                mfa_bucket,
                max_attempts=3,
                detail="Too many failed MFA attempts; session invalidated.",
            )
        except HTTPException:
            session_row.revoked_at = datetime.now(timezone.utc)
            await db.commit()
            raise

        if not adapter.verify_mfa_code(user.mfa_secret, body.code):
            await record_db_attempt(db, mfa_bucket)
            from app.modules.auth.service import count_recent_attempts
            attempts = await count_recent_attempts(db, mfa_bucket)
            if attempts >= 3:
                session_row.revoked_at = datetime.now(timezone.utc)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid MFA code",
            )

        await clear_db_attempts(db, mfa_bucket)
        new_raw_token = await rotate_session_after_mfa(
            db, session_row=session_row, settings=settings
        )
        await db.commit()
        set_session_cookies(
            response,
            raw_token=new_raw_token,
            csrf_token=session_row.csrf_token,
            settings=settings,
        )
        return SessionResponse(
            session_id=session_row.id,
            mfa_required=True,
            mfa_verified=True,
            active_school_id=session_row.active_school_id,
            active_context_type=session_row.active_context_type,  # type: ignore[arg-type]
            expires_at=session_row.expires_at,
        )


@router.delete(
    "/sessions/current",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="logoutCurrentSession",
)
async def logout_current_session(request: Request, response: Response) -> Response:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    if raw_token:
        async with session_factory() as db:
            async with db.begin():
                loaded = await load_valid_session(db, raw_token)
                if loaded is not None:
                    session_row, _ = loaded
                    verify_csrf_token(request, session_row)
                    session_row.revoked_at = datetime.now(timezone.utc)

    clear_session_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/sessions", response_model=list[SessionSummary], operation_id="listMySessions")
async def list_my_sessions(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> list[SessionSummary]:
    current_session, user = verified
    session_factory = request.app.state.db_session_factory

    async with session_factory() as db:
        rows = await db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .order_by(UserSession.created_at.desc())
            .limit(20)
        )
        return [
            SessionSummary(
                id=row.id,
                active_school_id=row.active_school_id,
                active_context_type=row.active_context_type,  # type: ignore[arg-type]
                mfa_verified=row.mfa_verified_at is not None,
                expires_at=row.expires_at,
                revoked_at=row.revoked_at,
                created_at=row.created_at,
                is_current=row.id == current_session.id,
            )
            for row in rows
        ]


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="revokeSessionById",
)
async def revoke_session_by_id(
    session_id: uuid.UUID,
    request: Request,
    response: Response,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    current_session, user = verified
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory

    async with session_factory() as db:
        async with db.begin():
            target = await db.scalar(
                select(UserSession).where(
                    UserSession.id == session_id,
                    UserSession.user_id == user.id,
                )
            )
            if target is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
            if target.revoked_at is None:
                target.revoked_at = datetime.now(timezone.utc)

    if session_id == current_session.id:
        clear_session_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/sessions/revoke-all",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="revokeAllSessions",
)
async def revoke_all_sessions(
    request: Request,
    response: Response,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    _, user = verified
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    now = datetime.now(timezone.utc)

    async with session_factory() as db:
        async with db.begin():
            await db.execute(
                update(UserSession)
                .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )

    clear_session_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/sessions/context", response_model=SessionResponse, operation_id="switchSchoolContext")
async def switch_school_context(
    body: ContextSwitchRequest,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> SessionResponse:
    current_session, user = verified
    session_factory = request.app.state.db_session_factory

    async with session_factory() as db:
        async with db.begin():
            membership = await db.scalar(
                select(Membership)
                .join(School, School.id == Membership.school_id)
                .where(
                    Membership.user_id == user.id,
                    Membership.school_id == body.school_id,
                    Membership.context_type == body.context_type,
                    Membership.status == "active",
                    School.status == "active",
                )
            )
            if membership is None:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="No active membership for selected school context",
                )
            session_row = await db.scalar(
                select(UserSession).where(UserSession.id == current_session.id)
            )
            assert session_row is not None
            session_row.active_school_id = body.school_id
            session_row.active_context_type = body.context_type
            session_row.last_seen_at = datetime.now(timezone.utc)
            privileged = await is_user_privileged(db, user)

            return SessionResponse(
                session_id=session_row.id,
                mfa_required=privileged or user.mfa_enabled,
                mfa_verified=session_row.mfa_verified_at is not None,
                active_school_id=session_row.active_school_id,
                active_context_type=session_row.active_context_type,  # type: ignore[arg-type]
                expires_at=session_row.expires_at,
            )


@router.get("/me", response_model=MeResponse, operation_id="getMe")
async def get_me(
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> MeResponse:
    current_session, user = verified
    session_factory = request.app.state.db_session_factory

    async with session_factory() as db:
        rows = await db.execute(
            select(Membership, School)
            .join(School, School.id == Membership.school_id)
            .where(
                Membership.user_id == user.id,
                Membership.status == "active",
                School.status == "active",
            )
            .order_by(School.name.asc())
        )
        membership_pairs = rows.all()
        membership_ids = [m.id for m, _ in membership_pairs]

        roles_by_membership: dict[uuid.UUID, list[str]] = {mid: [] for mid in membership_ids}
        if membership_ids:
            grant_rows = await db.execute(
                select(RoleGrant.membership_id, Role.code)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(RoleGrant.membership_id.in_(membership_ids))
            )
            for mid, role_code in grant_rows.all():
                if role_code not in roles_by_membership[mid]:
                    roles_by_membership[mid].append(role_code)

        privileged = await is_user_privileged(db, user)

        return MeResponse(
            user_id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            email_verified=user.email_verified_at is not None,
            phone_verified=user.phone_verified_at is not None,
            mfa_required=privileged or user.mfa_enabled,
            mfa_verified=current_session.mfa_verified_at is not None,
            active_school_id=current_session.active_school_id,
            active_context_type=current_session.active_context_type,  # type: ignore[arg-type]
            memberships=[
                SchoolMembershipSummary(
                    school_id=school.id,
                    school_slug=school.slug,
                    school_name=school.name,
                    locale=school.locale,
                    context_type=membership.context_type,  # type: ignore[arg-type]
                    roles=sorted(roles_by_membership.get(membership.id, [])),
                )
                for membership, school in membership_pairs
            ],
        )


@router.post(
    "/verifications/request",
    response_model=VerificationChallengeResponse,
    operation_id="requestContactVerification",
)
async def request_contact_verification(
    body: VerificationRequestInput,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> VerificationChallengeResponse:
    _, user = verified
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory

    async with session_factory() as db:
        async with db.begin():
            challenge, raw_code = await create_verification_challenge(
                db, user=user, channel=body.channel
            )
            dev_code = raw_code if settings.allow_dev_verification_codes else None
            return VerificationChallengeResponse(
                channel=body.channel,
                target=challenge.target,
                expires_at=challenge.expires_at,
                dev_code=dev_code,
            )


@router.post(
    "/verifications/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="confirmContactVerification",
)
async def confirm_contact_verification(
    body: VerificationConfirmInput,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    _, user = verified
    session_factory = request.app.state.db_session_factory
    now = datetime.now(timezone.utc)
    code_digest = hash_token(body.code.strip())

    async with session_factory() as db:
        verify_bucket = f"verify:{user.id}:{body.channel}"
        await check_db_throttle(db, verify_bucket, max_attempts=5)
        challenge = await db.scalar(
            select(ContactVerification)
            .where(
                ContactVerification.user_id == user.id,
                ContactVerification.channel == body.channel,
                ContactVerification.consumed_at.is_(None),
                ContactVerification.expires_at > now,
            )
            .order_by(ContactVerification.created_at.desc())
            .limit(1)
        )
        if challenge is None or challenge.code_hash != code_digest:
            await record_db_attempt(db, verify_bucket)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or expired verification code",
            )
        await clear_db_attempts(db, verify_bucket)
        challenge.consumed_at = now
        db_user = await db.scalar(select(User).where(User.id == user.id))
        assert db_user is not None
        if body.channel == "email":
            db_user.email_verified_at = now
        else:
            db_user.phone_verified_at = now
        await db.commit()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
