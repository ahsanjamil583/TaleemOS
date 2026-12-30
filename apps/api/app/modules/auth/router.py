import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.modules.auth.models import (
    ContactVerification,
    MfaRecoveryCode,
    PasswordResetToken,
    UserSession,
)
from app.modules.auth.otp import (
    CODE_TTL,
    PURPOSE_PASSWORD_RESET,
    RESEND_COOLDOWN,
    consume_code,
    issue_code,
)
from app.modules.auth.schemas import (
    ContextSwitchRequest,
    MeResponse,
    MfaConfirmRequest,
    MfaEnrollResponse,
    MfaVerifyRequest,
    PasswordChangeRequest,
    PasswordResetConfirmRequest,
    PasswordResetRequest,
    PasswordResetResponse,
    PasswordResetVerifyRequest,
    PasswordResetVerifyResponse,
    SchoolMembershipSummary,
    SessionCreateRequest,
    SessionResponse,
    SessionSummary,
    VerificationChallengeResponse,
    VerificationConfirmInput,
    VerificationRequestInput,
)
from app.modules.auth.totp import (
    build_otpauth_uri,
    encrypt_mfa_secret,
    generate_recovery_codes,
    generate_totp_secret,
)
from app.modules.auth.service import (
    SESSION_COOKIE_NAME,
    check_db_throttle,
    clear_db_attempts,
    clear_session_cookies,
    create_user_session,
    create_verification_challenge,
    find_active_user,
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
from app.modules.registration.delivery import send_message, verification_mode
from app.modules.tenancy.models import Membership, Role, RoleGrant, School, User

router = APIRouter(tags=["auth"])

RESET_TOKEN_TTL = timedelta(minutes=10)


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

            if require_mfa and request.app.state.settings.mfa_active:
                privileged = await is_user_privileged(db, user)
                if privileged and session_row.mfa_verified_at is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="MFA verification required for privileged account",
                    )
            return db, session_row, user


def _mfa_user_bucket(user: User) -> str:
    """MFA guesses are counted per account, so signing in again cannot reset them."""
    return f"mfa_user:{user.id}"


async def _check_mfa_user_throttle(db: AsyncSession, user: User) -> None:
    await check_db_throttle(
        db,
        _mfa_user_bucket(user),
        max_attempts=10,
        detail="Too many failed MFA attempts for this account. Try again later.",
    )


def _refuse_second_factor_takeover(user: User, session_row: UserSession) -> None:
    """A password alone must not be able to replace an enrolled authenticator."""
    if user.mfa_enabled and session_row.mfa_verified_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account already has an authenticator. Enter its code or a recovery code.",
        )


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
        if (
            request.app.state.settings.mfa_active
            and (privileged or user.mfa_enabled)
            and session_row.mfa_verified_at is None
        ):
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
        user = await find_active_user(db, identifier)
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

        # The admin login surface is authorised here, in the backend. A
        # non-operator reaching /admin/login is refused outright rather than
        # being handed a session and filtered later.
        if body.audience == "platform" and not user.is_platform_operator:
            await record_db_attempt(db, login_bucket)
            await record_db_attempt(db, ip_bucket)
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This sign-in page is for platform operators only",
            )

        privileged = await is_user_privileged(db, user)
        # MFA is mandatory on the platform surface regardless of user flags.
        needs_mfa = privileged or user.mfa_enabled or body.audience == "platform"
        mfa_required = settings.mfa_active and needs_mfa

        # With MFA switched off the session is let in but never marked verified,
        # so switching it back on applies to sessions that are already open.
        mfa_verified = not needs_mfa
        if mfa_required and body.mfa_code is not None:
            await _check_mfa_user_throttle(db, user)
            if not await _verify_mfa_or_recovery(db, adapter, user, body.mfa_code):
                await record_db_attempt(db, _mfa_user_bucket(user))
                await db.commit()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid MFA code",
                )
            mfa_verified = True

        session_row, raw_token = await create_user_session(
            db,
            user=user,
            settings=settings,
            mfa_verified=mfa_verified,
            audience=body.audience,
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
            audience=session_row.audience,  # type: ignore[arg-type]
            mfa_required=mfa_required,
            mfa_verified=mfa_verified,
            mfa_enrollment_required=(
                mfa_required
                and not mfa_verified
                and not user.mfa_enabled
                # The opt-in development code only works while no secret exists.
                and not (settings.allow_test_mfa_fallback and not user.mfa_secret)
            ),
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

        await _check_mfa_user_throttle(db, user)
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

        if not await _verify_mfa_or_recovery(db, adapter, user, body.code):
            await record_db_attempt(db, mfa_bucket)
            await record_db_attempt(db, _mfa_user_bucket(user))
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
        await clear_db_attempts(db, _mfa_user_bucket(user))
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
            audience=session_row.audience,  # type: ignore[arg-type]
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
                audience=session_row.audience,  # type: ignore[arg-type]
                mfa_required=request.app.state.settings.mfa_active
                and (privileged or user.mfa_enabled),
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

        roles_by_membership: dict[uuid.UUID, dict[str, str]] = {mid: {} for mid in membership_ids}
        if membership_ids:
            today = date.today()
            grant_rows = await db.execute(
                select(RoleGrant.membership_id, Role.code, Role.name)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(
                    RoleGrant.membership_id.in_(membership_ids),
                    or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
                    or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
                )
            )
            for mid, role_code, role_name in grant_rows.all():
                roles_by_membership[mid][role_code] = role_name

        privileged = await is_user_privileged(db, user)

        return MeResponse(
            user_id=user.id,
            email=user.email,
            phone=user.phone,
            full_name=user.full_name,
            email_verified=user.email_verified_at is not None,
            phone_verified=user.phone_verified_at is not None,
            mfa_required=request.app.state.settings.mfa_active
                and (privileged or user.mfa_enabled),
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
                    roles=sorted(roles_by_membership[membership.id]),
                    role_names=sorted(roles_by_membership[membership.id].values()),
                )
                for membership, school in membership_pairs
            ],
            audience=current_session.audience,  # type: ignore[arg-type]
            is_platform_operator=user.is_platform_operator,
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


async def _verify_mfa_or_recovery(
    db: AsyncSession,
    adapter,
    user: User,
    code: str,
) -> bool:
    ok, step = adapter.verify_mfa_with_step(
        user.mfa_secret, code, last_used_step=user.last_totp_step
    )
    if ok:
        if step is not None:
            user.last_totp_step = step
        return True
    code_digest = hash_token(code.strip().upper())
    rec = await db.scalar(
        select(MfaRecoveryCode).where(
            MfaRecoveryCode.user_id == user.id,
            MfaRecoveryCode.code_hash == code_digest,
            MfaRecoveryCode.used_at.is_(None),
        )
    )
    if rec is not None:
        rec.used_at = datetime.now(timezone.utc)
        return True
    return False


@router.post("/sessions/mfa/enroll", response_model=MfaEnrollResponse, operation_id="enrollSessionMfa")
async def enroll_session_mfa(request: Request) -> MfaEnrollResponse:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)

    async with session_factory() as db:
        loaded = await load_valid_session(db, raw_token)
        if loaded is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
        session_row, user = loaded
        verify_csrf_token(request, session_row)
        _refuse_second_factor_takeover(user, session_row)

        plain_secret = generate_totp_secret()
        encrypted = encrypt_mfa_secret(plain_secret, settings.app_secret_key)
        recovery_codes = generate_recovery_codes(8)

        db_user = await db.scalar(select(User).where(User.id == user.id))
        assert db_user is not None
        db_user.mfa_secret = encrypted
        db_user.last_totp_step = None

        await db.execute(delete(MfaRecoveryCode).where(MfaRecoveryCode.user_id == user.id))
        for code in recovery_codes:
            db.add(MfaRecoveryCode(user_id=user.id, code_hash=hash_token(code)))
        await db.commit()

        account_name = user.email or user.phone or str(user.id)
        return MfaEnrollResponse(
            secret=plain_secret,
            otpauth_uri=build_otpauth_uri(secret=plain_secret, account_name=account_name),
            recovery_codes=recovery_codes,
        )


@router.post("/sessions/mfa/confirm", response_model=SessionResponse, operation_id="confirmSessionMfa")
async def confirm_session_mfa(
    body: MfaConfirmRequest,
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
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session")
        session_row, user = loaded
        verify_csrf_token(request, session_row)
        _refuse_second_factor_takeover(user, session_row)
        await _check_mfa_user_throttle(db, user)

        if not user.mfa_secret:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MFA enrollment not initiated")
        ok, step = adapter.verify_mfa_with_step(user.mfa_secret, body.code)
        if not ok:
            await record_db_attempt(db, _mfa_user_bucket(user))
            await db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid TOTP code")

        db_user = await db.scalar(select(User).where(User.id == user.id))
        assert db_user is not None
        db_user.mfa_enabled = True
        if step is not None:
            db_user.last_totp_step = step
        new_raw_token = await rotate_session_after_mfa(db, session_row=session_row, settings=settings)
        await db.commit()
        set_session_cookies(
            response, raw_token=new_raw_token, csrf_token=session_row.csrf_token, settings=settings
        )
        return SessionResponse(
            session_id=session_row.id,
            audience=session_row.audience,  # type: ignore[arg-type]
            mfa_required=True,
            mfa_verified=True,
            active_school_id=session_row.active_school_id,
            active_context_type=session_row.active_context_type,  # type: ignore[arg-type]
            expires_at=session_row.expires_at,
        )


@router.post("/auth/password/change", status_code=status.HTTP_204_NO_CONTENT, operation_id="changePassword")
async def change_password(
    body: PasswordChangeRequest,
    request: Request,
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> Response:
    session_row, user = verified
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    adapter = get_identity_adapter(settings)
    now = datetime.now(timezone.utc)

    if not user.password_hash or not adapter.verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")

    async with session_factory() as db:
        db_user = await db.scalar(select(User).where(User.id == user.id))
        assert db_user is not None
        db_user.password_hash = adapter.hash_password(body.new_password)
        await db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.id != session_row.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _find_resettable_user(db: AsyncSession, email: str) -> User | None:
    """The account that may reset its password by email, if there is one.

    Platform operators are left out on purpose: one stolen mailbox must not open
    every school. They use scripts/set_admin.py on the server.
    """
    return await db.scalar(
        select(User).where(
            User.email == email,
            User.account_state == "active",
            User.is_platform_operator.is_(False),
        )
    )


async def _send_reset_code(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings, email: str, code: str
) -> None:
    """Runs after the answer has gone out, so its timing cannot reveal an account."""
    async with session_factory() as db:
        user = await _find_resettable_user(db, email)
    if user is not None:
        await send_message(
            settings,
            channel="email",
            destination=email,
            event_type="auth.password_reset_code",
            data={"code": code, "expires_in_minutes": int(CODE_TTL.total_seconds() // 60)},
        )


@router.post(
    "/auth/password/reset-request",
    response_model=PasswordResetResponse,
    operation_id="requestPasswordReset",
)
async def request_password_reset(
    body: PasswordResetRequest, request: Request, background: BackgroundTasks
) -> PasswordResetResponse:
    """Email a reset code. Every address gets the same answer and the same limits."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    email = body.email.strip().lower()

    if verification_mode(settings, "email") != "external":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset by email is not available right now. Contact your school office.",
        )
    async with session_factory() as db:
        bucket = f"pw_reset:{get_client_ip(request)}"
        await check_db_throttle(
            db, bucket, max_attempts=10, detail="Too many requests. Try again in a few minutes."
        )
        await record_db_attempt(db, bucket)
        # Made even when no account exists: otherwise the resend wait and the
        # hourly limit would tell a stranger which addresses are registered.
        _, code = await issue_code(
            db, settings, purpose=PURPOSE_PASSWORD_RESET, channel="email", destination=email
        )
        await db.commit()

    background.add_task(_send_reset_code, session_factory, settings, email, code)
    return PasswordResetResponse(
        expires_in_seconds=int(CODE_TTL.total_seconds()),
        resend_after_seconds=int(RESEND_COOLDOWN.total_seconds()),
    )


@router.post(
    "/auth/password/reset-verify",
    response_model=PasswordResetVerifyResponse,
    operation_id="verifyPasswordResetCode",
)
async def verify_password_reset_code(
    body: PasswordResetVerifyRequest, request: Request
) -> PasswordResetVerifyResponse:
    """Swap a correct code for a short-lived permission to choose a password."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    email = body.email.strip().lower()
    if settings.otp_hmac_secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset by email is not available right now. Contact your school office.",
        )

    async with session_factory() as db:
        # consume_code limits guesses per address; this limits one network
        # trying many addresses.
        bucket = f"pw_reset_verify:{get_client_ip(request)}"
        await check_db_throttle(
            db, bucket, max_attempts=30, detail="Too many attempts. Try again in a few minutes."
        )
        await record_db_attempt(db, bucket)
        await db.commit()

        await consume_code(
            db,
            settings,
            purpose=PURPOSE_PASSWORD_RESET,
            channel="email",
            destination=email,
            code=body.code,
        )
        user = await _find_resettable_user(db, email)
        if user is None:
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This code is no longer valid. Please request a new one.",
            )
        now = datetime.now(timezone.utc)
        await _cancel_reset_tokens(db, user.id, now)
        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + RESET_TOKEN_TTL,
            )
        )
        await db.commit()
    return PasswordResetVerifyResponse(
        reset_token=raw_token, expires_in_seconds=int(RESET_TOKEN_TTL.total_seconds())
    )


async def _cancel_reset_tokens(db: AsyncSession, user_id: uuid.UUID, now: datetime) -> None:
    await db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user_id, PasswordResetToken.consumed_at.is_(None))
        .values(consumed_at=now)
    )


@router.post(
    "/auth/password/reset-confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    operation_id="confirmPasswordReset",
)
async def confirm_password_reset(
    body: PasswordResetConfirmRequest, request: Request, background: BackgroundTasks
) -> None:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    adapter = get_identity_adapter(settings)
    now = datetime.now(timezone.utc)

    async with session_factory() as db:
        # Locked, so two requests with one token cannot both use it.
        reset_row = await db.scalar(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.token_hash == hash_token(body.token.strip()),
                PasswordResetToken.consumed_at.is_(None),
                PasswordResetToken.expires_at > now,
            )
            .with_for_update()
        )
        user = await db.get(User, reset_row.user_id) if reset_row is not None else None
        # Checked again: the account may have changed since the code was entered.
        if user is None or user.account_state != "active" or user.is_platform_operator:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This password reset has expired. Please start again.",
            )
        user.password_hash = adapter.hash_password(body.new_password)
        await _cancel_reset_tokens(db, user.id, now)
        await db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        email = user.email
        # Wrong tries with the forgotten password must not block the new one.
        await clear_db_attempts(db, f"login:{email}:{get_client_ip(request)}")
        await db.commit()

    if email:
        background.add_task(
            send_message,
            settings,
            channel="email",
            destination=email,
            event_type="auth.password_changed",
            data={},
        )
