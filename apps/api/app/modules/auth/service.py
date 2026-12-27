import hashlib
import hmac
import secrets
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, Response, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.auth.models import AuthThrottleAttempt, ContactVerification, UserSession
from app.modules.imports.parser import normalize_phone
from app.modules.tenancy.models import Membership, Role, RoleGrant, School, User

SESSION_COOKIE_NAME = "taleemos_session"
CSRF_COOKIE_NAME = "taleemos_csrf"
PRIVILEGED_ROLE_CODES = frozenset({"owner", "principal"})

_FAILED_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
_MAX_ATTEMPTS = 5
_WINDOW_SECONDS = 300


def hash_token(raw_value: str) -> str:
    return hashlib.sha256(raw_value.encode("utf-8")).hexdigest()


def get_identity_adapter(settings: Settings) -> LocalTestIdentityAdapter:
    return LocalTestIdentityAdapter(
        allow_test_mfa_fallback=settings.allow_test_mfa_fallback,
        app_secret_key=settings.app_secret_key,
    )


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


async def count_recent_attempts(
    db: AsyncSession,
    bucket_key: str,
    *,
    window_seconds: int = _WINDOW_SECONDS,
) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=window_seconds)
    await db.execute(
        delete(AuthThrottleAttempt).where(
            AuthThrottleAttempt.bucket_key == bucket_key,
            AuthThrottleAttempt.created_at < cutoff,
        )
    )
    cnt = await db.scalar(
        select(func.count())
        .select_from(AuthThrottleAttempt)
        .where(
            AuthThrottleAttempt.bucket_key == bucket_key,
            AuthThrottleAttempt.created_at >= cutoff,
        )
    )
    return int(cnt or 0)


async def check_db_throttle(
    db: AsyncSession,
    bucket_key: str,
    *,
    max_attempts: int = _MAX_ATTEMPTS,
    window_seconds: int = _WINDOW_SECONDS,
    detail: str = "Too many failed attempts. Try again later.",
) -> None:
    if await count_recent_attempts(db, bucket_key, window_seconds=window_seconds) >= max_attempts:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=detail,
        )


async def record_db_attempt(db: AsyncSession, bucket_key: str) -> None:
    db.add(AuthThrottleAttempt(bucket_key=bucket_key[:255]))
    await db.flush()


async def clear_db_attempts(db: AsyncSession, bucket_key: str) -> None:
    await db.execute(
        delete(AuthThrottleAttempt).where(AuthThrottleAttempt.bucket_key == bucket_key)
    )


def check_login_throttle(identifier: str) -> None:
    key = identifier.strip().lower()
    now = time.monotonic()
    bucket = _FAILED_ATTEMPTS[key]
    while bucket and now - bucket[0] > _WINDOW_SECONDS:
        bucket.popleft()
    if len(bucket) >= _MAX_ATTEMPTS:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts. Try again later.",
        )


def record_failed_login(identifier: str) -> None:
    _FAILED_ATTEMPTS[identifier.strip().lower()].append(time.monotonic())


def clear_failed_logins(identifier: str) -> None:
    _FAILED_ATTEMPTS.pop(identifier.strip().lower(), None)


async def find_active_user(db: AsyncSession, identifier: str) -> User | None:
    """Resolve a sign-in identifier to an active account.

    Phones are stored without spaces or dashes, so a phone typed with them is
    retried in that form. The exact match always wins.
    """
    cleaned = identifier.strip().lower()
    user = await db.scalar(
        select(User).where(
            or_(User.email == cleaned, User.phone == cleaned),
            User.account_state == "active",
        )
    )
    if user is None and "@" not in cleaned:
        phone, error = normalize_phone(cleaned)
        if phone and not error and phone != cleaned:
            user = await db.scalar(
                select(User).where(User.phone == phone, User.account_state == "active")
            )
    return user


async def is_user_privileged(db: AsyncSession, user: User) -> bool:
    if user.is_platform_operator:
        return True

    stmt = (
        select(Role.code)
        .join(RoleGrant, RoleGrant.role_id == Role.id)
        .join(Membership, Membership.id == RoleGrant.membership_id)
        .where(
            Membership.user_id == user.id,
            Membership.status == "active",
            Role.code.in_(PRIVILEGED_ROLE_CODES),
        )
        .limit(1)
    )
    return (await db.scalar(stmt)) is not None


def set_session_cookies(
    response: Response,
    *,
    raw_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.session_ttl_minutes * 60
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        samesite="lax",
    )


def verify_csrf_token(request: Request, session_row: UserSession) -> None:
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    header_token = request.headers.get("X-CSRF-Token", "")
    if not header_token or not hmac.compare_digest(header_token, session_row.csrf_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )


async def load_valid_session(
    db: AsyncSession,
    raw_token: str | None,
) -> tuple[UserSession, User] | None:
    if not raw_token:
        return None
    token_digest = hash_token(raw_token)
    now = datetime.now(timezone.utc)
    row = await db.scalar(
        select(UserSession).where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    )
    if row is None:
        return None
    user = await db.scalar(
        select(User).where(User.id == row.user_id, User.account_state == "active")
    )
    if user is None:
        return None
    return row, user


async def create_user_session(
    db: AsyncSession,
    *,
    user: User,
    settings: Settings,
    mfa_verified: bool,
    audience: str = "school",
) -> tuple[UserSession, str]:
    raw_token = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.session_ttl_minutes)

    first_membership = await db.scalar(
        select(Membership)
        .join(School, School.id == Membership.school_id)
        .where(
            Membership.user_id == user.id,
            Membership.status == "active",
            School.status == "active",
        )
        .order_by(Membership.created_at.asc())
        .limit(1)
    )

    session_row = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        csrf_token=csrf_token,
        active_school_id=first_membership.school_id if first_membership else None,
        active_context_type=first_membership.context_type if first_membership else None,
        audience=audience,
        mfa_verified_at=now if mfa_verified else None,
        expires_at=expires_at,
        last_seen_at=now,
    )
    db.add(session_row)
    await db.flush()
    return session_row, raw_token


async def rotate_session_after_mfa(
    db: AsyncSession,
    *,
    session_row: UserSession,
    settings: Settings,
) -> str:
    raw_token = secrets.token_urlsafe(32)
    new_csrf = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    session_row.token_hash = hash_token(raw_token)
    session_row.csrf_token = new_csrf
    session_row.mfa_verified_at = now
    session_row.last_seen_at = now
    session_row.expires_at = now + timedelta(minutes=settings.session_ttl_minutes)
    await db.flush()
    return raw_token


async def create_verification_challenge(
    db: AsyncSession,
    *,
    user: User,
    channel: str,
) -> tuple[ContactVerification, str]:
    target = user.email if channel == "email" else user.phone
    if not target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No {channel} configured on this account",
        )
    raw_code = f"{secrets.randbelow(900000) + 100000}"
    now = datetime.now(timezone.utc)
    challenge = ContactVerification(
        user_id=user.id,
        channel=channel,
        target=target,
        code_hash=hash_token(raw_code),
        expires_at=now + timedelta(minutes=15),
    )
    db.add(challenge)
    await db.flush()
    return challenge, raw_code
