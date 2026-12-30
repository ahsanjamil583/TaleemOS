"""Keeps platform admin accounts and school accounts apart."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tenancy.models import User

# Does not say why, so a school cannot learn who the platform admins are.
RESERVED_CONTACT = (
    "This email or phone number cannot be used for a school account. Use a different one."
)


def refuse_operator(user: User | None) -> None:
    """Call before giving any existing account a place in a school."""
    if user is not None and user.is_platform_operator:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=RESERVED_CONTACT)


async def refuse_operator_contact(db: AsyncSession, channel: str, contact: str) -> None:
    """The same check for an address, before an invitation or application uses it."""
    column = User.phone if channel == "phone" else User.email
    cleaned = contact.strip() if channel == "phone" else contact.strip().lower()
    refuse_operator(
        await db.scalar(select(User).where(column == cleaned, User.is_platform_operator.is_(True)))
    )
