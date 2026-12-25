import uuid
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.platform.models import Plan, SchoolModule, Subscription

MODULE_CATALOG: tuple[str, ...] = (
    "core",
    "rbac",
    "attendance",
    "billing",
    "exams",
    "library",
    "transport",
)

VALID_MODULE_KEYS: frozenset[str] = frozenset(MODULE_CATALOG)


@dataclass(frozen=True)
class SchoolEntitlements:
    subscription_status: str
    plan_code: str
    plan_modules: frozenset[str]
    enabled_modules: frozenset[str]
    max_students: int
    max_campuses: int


async def get_school_entitlements(
    session: AsyncSession,
    school_id: uuid.UUID,
) -> SchoolEntitlements:
    """Resolve effective enabled modules: plan entitlements narrowed by school toggles."""
    row = (
        await session.execute(
            select(Subscription, Plan)
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(Subscription.school_id == school_id)
        )
    ).first()

    if row is None:
        return SchoolEntitlements(
            subscription_status="unassigned",
            plan_code="none",
            plan_modules=frozenset({"core"}),
            enabled_modules=frozenset({"core"}),
            max_students=0,
            max_campuses=1,
        )

    subscription, plan = row
    plan_modules = set(plan.included_modules or []) | {"core"}

    if subscription.status in {"suspended", "cancelled"}:
        # Suspended/cancelled plans retain core read/export only; optional modules are off.
        return SchoolEntitlements(
            subscription_status=subscription.status,
            plan_code=plan.code,
            plan_modules=frozenset(plan_modules),
            enabled_modules=frozenset({"core"}),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )

    toggle_rows = (
        await session.execute(
            select(SchoolModule.module_key, SchoolModule.enabled).where(
                SchoolModule.school_id == school_id
            )
        )
    ).all()
    disabled_by_school = {key for key, enabled in toggle_rows if not enabled and key != "core"}

    effective = plan_modules - disabled_by_school
    return SchoolEntitlements(
        subscription_status=subscription.status,
        plan_code=plan.code,
        plan_modules=frozenset(plan_modules),
        enabled_modules=frozenset(effective),
        max_students=plan.max_students,
        max_campuses=plan.max_campuses,
    )


def require_module(module_key: str) -> Callable:
    """FastAPI dependency rejecting requests when a module is disabled or unpaid."""

    async def _dependency(
        tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
    ) -> tuple[AsyncSession, TenantContext]:
        session, tenant = tenant_db
        entitlements = await get_school_entitlements(session, tenant.school_id)
        if module_key not in entitlements.enabled_modules:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Module '{module_key}' is disabled or not included in the school's plan",
            )
        return session, tenant

    return _dependency
