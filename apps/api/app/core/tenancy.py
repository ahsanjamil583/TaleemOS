import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, HTTPException, Path, Request, status
from sqlalchemy import case, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.tenancy.models import Membership, School

RUNTIME_ROLE_NAME = "taleemos_runtime"


@dataclass(frozen=True)
class TenantContext:
    """Verified server-side tenant and membership context for a single request."""

    school_id: uuid.UUID
    user_id: uuid.UUID
    membership_id: uuid.UUID
    context_type: Literal["staff", "guardian"]


async def set_transaction_school_context(
    session: AsyncSession,
    school_id: uuid.UUID,
    *,
    use_runtime_role: bool = True,
) -> None:
    """Bind transaction-local PostgreSQL RLS context and restricted runtime role.

    Uses SET LOCAL so pooled connections never retain tenant state after commit/rollback.
    """
    if use_runtime_role:
        await session.execute(text(f"SET LOCAL ROLE {RUNTIME_ROLE_NAME}"))
    await session.execute(
        text("SELECT set_config('app.current_school_id', :school_id, true)"),
        {"school_id": str(school_id)},
    )


async def clear_transaction_school_context(session: AsyncSession) -> None:
    """Explicitly clear the transaction-local school context (fails closed)."""
    await session.execute(text("SELECT set_config('app.current_school_id', '', true)"))


async def resolve_school_membership(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    school_id: uuid.UUID,
    context_type: Literal["staff", "guardian"] | None = None,
    use_runtime_role: bool = True,
) -> TenantContext:
    """Verify active school + active membership server-side under RLS.

    Raises 404 if school is missing/inactive, 403 if membership is missing/inactive.
    """
    school_active = await session.scalar(
        select(School.id).where(School.id == school_id, School.status.in_(("active", "suspended")))
    )
    if school_active is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="School not found")

    await set_transaction_school_context(
        session, school_id, use_runtime_role=use_runtime_role
    )

    stmt = (
        select(Membership)
        .where(
            Membership.school_id == school_id,
            Membership.user_id == user_id,
            Membership.status == "active",
        )
        .order_by(
            case((Membership.context_type == "staff", 0), else_=1),
            Membership.created_at.asc(),
        )
    )
    if context_type is not None:
        stmt = stmt.where(Membership.context_type == context_type)

    membership = await session.scalar(stmt)
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active school membership required",
        )

    return TenantContext(
        school_id=school_id,
        user_id=user_id,
        membership_id=membership.id,
        context_type=membership.context_type,  # type: ignore[arg-type]
    )


async def get_authenticated_user_id(request: Request) -> uuid.UUID:
    """Resolve the signed-in user ID from the verified server session cookie."""
    from app.modules.auth.router import require_verified_session

    active, user = await require_verified_session(request)
    request.state.active_school_id = active.active_school_id
    request.state.active_context_type = active.active_context_type
    return user.id


async def get_tenant_db(
    request: Request,
    school_id: uuid.UUID = Path(..., description="Candidate school identifier"),
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> AsyncIterator[tuple[AsyncSession, TenantContext]]:
    """FastAPI dependency yielding a transaction-scoped, RLS-enforced AsyncSession."""
    session_factory = request.app.state.db_session_factory
    enforce_runtime_role = request.app.state.settings.enforce_runtime_role

    async with session_factory() as session:
        async with session.begin():
            tenant = await resolve_school_membership(
                session,
                user_id=user_id,
                school_id=school_id,
                context_type=(request.state.active_context_type
                              if request.state.active_school_id == school_id else None),
                use_runtime_role=enforce_runtime_role,
            )
            yield session, tenant
