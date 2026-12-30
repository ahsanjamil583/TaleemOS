"""Six-digit one-time codes that prove control of an email address or phone.

A code is stored only as an HMAC-SHA256 keyed with a server secret, because a
plain hash of six digits can be reversed by trying all million values. The MAC
covers the purpose, channel, destination and challenge id, so a code cannot be
replayed for another address, another purpose or another challenge.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.auth.models import OtpChallenge
from app.modules.auth.service import check_db_throttle, record_db_attempt

CODE_TTL = timedelta(minutes=10)
RESEND_COOLDOWN = timedelta(seconds=30)
MAX_FAILED_ATTEMPTS = 5

# Hourly ceilings per destination, across every challenge and client address.
MAX_SENDS_PER_HOUR = 6
MAX_FAILURES_PER_HOUR = 20

PURPOSE_SCHOOL_REGISTRATION = "school_registration"
PURPOSE_PASSWORD_RESET = "password_reset"


def normalize_destination(channel: str, destination: str) -> str:
    cleaned = destination.strip()
    return cleaned.lower() if channel == "email" else cleaned


def _code_mac(settings: Settings, challenge: OtpChallenge, code: str) -> str:
    if settings.otp_hmac_secret is None:
        raise RuntimeError("OTP_HMAC_SECRET is not configured")
    message = "\x1f".join(
        (challenge.purpose, challenge.channel, challenge.destination, str(challenge.id), code)
    )
    key = settings.otp_hmac_secret.get_secret_value().encode("utf-8")
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).hexdigest()


def _bucket(kind: str, purpose: str, destination: str) -> str:
    # Hashed because addresses can be longer than the throttle key column.
    digest = hashlib.sha256(destination.encode("utf-8")).hexdigest()[:32]
    return f"otp_{kind}:{purpose}:{digest}"


async def issue_code(
    db: AsyncSession, settings: Settings, *, purpose: str, channel: str, destination: str
) -> tuple[OtpChallenge, str]:
    """Create a challenge and cancel the previous one. The caller commits, then sends."""
    destination = normalize_destination(channel, destination)
    # Serialises requests for one destination, so two at once cannot both pass
    # the cooldown. Released when the transaction ends.
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"{purpose}:{destination}", 0)))
    )
    now = datetime.now(timezone.utc)
    last_sent = await db.scalar(
        select(func.max(OtpChallenge.created_at)).where(
            OtpChallenge.purpose == purpose,
            OtpChallenge.channel == channel,
            OtpChallenge.destination == destination,
            # A message that never left should not make the person wait.
            OtpChallenge.status != "delivery_failed",
        )
    )
    if last_sent is not None and last_sent + RESEND_COOLDOWN > now:
        wait = max(1, math.ceil((last_sent + RESEND_COOLDOWN - now).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {wait} seconds before requesting another code.",
            headers={"Retry-After": str(wait)},
        )

    bucket = _bucket("send", purpose, destination)
    await check_db_throttle(
        db,
        bucket,
        max_attempts=MAX_SENDS_PER_HOUR,
        window_seconds=3600,
        detail="Too many codes requested. Please try again in an hour.",
    )
    await record_db_attempt(db, bucket)

    await db.execute(
        update(OtpChallenge)
        .where(
            OtpChallenge.purpose == purpose,
            OtpChallenge.channel == channel,
            OtpChallenge.destination == destination,
            OtpChallenge.status == "pending",
        )
        .values(status="superseded")
    )
    code = f"{secrets.randbelow(1_000_000):06d}"
    challenge = OtpChallenge(
        id=uuid.uuid4(),
        purpose=purpose,
        channel=channel,
        destination=destination,
        status="pending",
        failed_attempts=0,
        created_at=now,
        expires_at=now + CODE_TTL,
    )
    challenge.code_mac = _code_mac(settings, challenge, code)
    db.add(challenge)
    await db.flush()
    return challenge, code


async def mark_delivery_failed(db: AsyncSession, challenge_id: uuid.UUID) -> None:
    await db.execute(
        update(OtpChallenge)
        .where(OtpChallenge.id == challenge_id, OtpChallenge.status == "pending")
        .values(status="delivery_failed")
    )


async def consume_code(
    db: AsyncSession, settings: Settings, *, purpose: str, channel: str, destination: str, code: str
) -> None:
    """Spend a valid code, or raise.

    On success nothing is committed: the caller records what was verified in the
    same transaction, so the code is spent if and only if that is saved. The
    row lock makes a concurrent request wait and then find no pending code.
    """
    destination = normalize_destination(channel, destination)
    failures = _bucket("fail", purpose, destination)
    await check_db_throttle(
        db,
        failures,
        max_attempts=MAX_FAILURES_PER_HOUR,
        window_seconds=3600,
        detail="Too many incorrect codes. Please try again in an hour.",
    )
    challenge = await db.scalar(
        select(OtpChallenge)
        .where(
            OtpChallenge.purpose == purpose,
            OtpChallenge.channel == channel,
            OtpChallenge.destination == destination,
            OtpChallenge.status == "pending",
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if challenge is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This code is no longer valid. Please request a new one.",
        )
    now = datetime.now(timezone.utc)
    if challenge.expires_at <= now:
        challenge.status = "expired"
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This code has expired. Please request a new one.",
        )
    if not hmac.compare_digest(challenge.code_mac, _code_mac(settings, challenge, code.strip())):
        challenge.failed_attempts += 1
        left = MAX_FAILED_ATTEMPTS - challenge.failed_attempts
        if left <= 0:
            challenge.status = "locked"
        await record_db_attempt(db, failures)
        await db.commit()
        if left <= 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many incorrect attempts. Please request a new code.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"That code is incorrect. {left} {'attempt' if left == 1 else 'attempts'} left.",
        )
    challenge.status = "consumed"
    challenge.consumed_at = now
