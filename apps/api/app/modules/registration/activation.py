"""Owner account activation, shared by both ways of registering a school.

An owner provisioned without a password is left in the ``invited`` state, which
cannot sign in. A single-use, expiring token sent to the owner is the only way
to set the first password, so no operator ever chooses or sees one.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.registration.delivery import send_message
from app.modules.registration.models import OwnerActivation
from app.modules.registration.schemas import OwnerActivationResult
from app.modules.tenancy.models import Membership, Role, RoleGrant, User

ACTIVATION_TTL_HOURS = 72


def hash_secret(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def issue_owner_activation(
    db: AsyncSession, *, owner: User, issued_by_user_id: uuid.UUID
) -> tuple[OwnerActivation, str]:
    """Create a token and cancel any earlier unused one. The caller commits."""
    now = datetime.now(timezone.utc)
    await db.execute(
        update(OwnerActivation)
        .where(OwnerActivation.user_id == owner.id, OwnerActivation.consumed_at.is_(None))
        .values(consumed_at=now)
    )
    raw_token = secrets.token_urlsafe(32)
    channel = "email" if owner.email else "phone"
    row = OwnerActivation(
        user_id=owner.id,
        channel=channel,
        destination=(owner.email or owner.phone or ""),
        token_hash=hash_secret(raw_token),
        expires_at=now + timedelta(hours=ACTIVATION_TTL_HOURS),
        issued_by_user_id=issued_by_user_id,
    )
    db.add(row)
    await db.flush()
    return row, raw_token


async def deliver_owner_activation(
    settings: Settings, *, activation: OwnerActivation, raw_token: str, school_name: str
) -> OwnerActivationResult:
    """Send the link. It is returned to the caller in development mode only."""
    # The token sits in the fragment so it never reaches a server log.
    url = f"{settings.public_app_url.rstrip('/')}/activate#token={raw_token}"
    outcome = await send_message(
        settings,
        channel=activation.channel,
        destination=activation.destination,
        event_type="registration.owner_activation",
        data={
            "school_name": school_name,
            "activation_url": url,
            "expires_at": activation.expires_at.isoformat(),
        },
    )
    return OwnerActivationResult(
        delivery=outcome,
        channel=activation.channel,  # type: ignore[arg-type]
        destination=activation.destination,
        expires_at=activation.expires_at,
        dev_activation_url=url if outcome == "development" else None,
    )


async def find_school_owner(db: AsyncSession, school_id: uuid.UUID) -> User | None:
    """The longest-standing active owner of a school."""
    return await db.scalar(
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .join(RoleGrant, RoleGrant.membership_id == Membership.id)
        .join(Role, Role.id == RoleGrant.role_id)
        .where(
            Membership.school_id == school_id,
            Membership.status == "active",
            Role.code == "owner",
        )
        .order_by(Membership.created_at.asc())
        .limit(1)
    )
