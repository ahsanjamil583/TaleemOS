import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.platform.models import Plan, PlatformSetting, SchoolModule, Subscription

MODULE_CATALOG: tuple[str, ...] = (
    "core",
    "rbac",
    "attendance",
    "billing",
    "exams",
    "library",
    "transport",
)

CORE_REQUIRED_MODULES: frozenset[str] = frozenset({"core"})
VALID_MODULE_KEYS: frozenset[str] = frozenset(MODULE_CATALOG)

# Machine-readable restriction reason codes (priority-ordered).
REASON_SUBSCRIPTION_UNASSIGNED = "SUBSCRIPTION_UNASSIGNED"
REASON_SUBSCRIPTION_CANCELLED = "SUBSCRIPTION_CANCELLED"
REASON_SUBSCRIPTION_SUSPENDED = "SUBSCRIPTION_SUSPENDED"
REASON_TRIAL_EXPIRED = "TRIAL_EXPIRED"
REASON_SUBSCRIPTION_EXPIRED = "SUBSCRIPTION_EXPIRED"
REASON_PLAN_MODULE_NOT_INCLUDED = "PLAN_MODULE_NOT_INCLUDED"
REASON_SCHOOL_MODULE_DISABLED = "SCHOOL_MODULE_DISABLED"
REASON_ROLE_PERMISSION_DENIED = "ROLE_PERMISSION_DENIED"


@dataclass(frozen=True)
class SchoolEntitlements:
    subscription_status: str
    plan_code: str
    plan_modules: frozenset[str]
    enabled_modules: frozenset[str]
    max_students: int
    max_campuses: int
    disabled_by_school: frozenset[str] = frozenset()
    trial_ends_on: date | None = None
    current_period_end: date | None = None
    grace_period_ends_on: date | None = None
    grace_period_days: int = 0
    expiry_enforced: bool = False


async def get_expiry_policy(session: AsyncSession) -> dict:
    """Read configurable expiry enforcement policy. Defaults to non-blocking."""
    row = await session.scalar(
        select(PlatformSetting).where(PlatformSetting.key == "expiry_policy")
    )
    if row is None or not isinstance(row.value_json, dict):
        return {"enforce_expiry": False, "grace_period_days": 0}
    return {
        "enforce_expiry": bool(row.value_json.get("enforce_expiry", False)),
        "grace_period_days": max(0, int(row.value_json.get("grace_period_days", 0))),
    }


def compute_effective_grace_end(
    subscription: Subscription,
    grace_period_days: int,
) -> date | None:
    """Return the effective grace-period end date using per-subscription override or global policy."""
    if subscription.grace_period_ends_on is not None:
        return subscription.grace_period_ends_on
    if grace_period_days <= 0:
        return None
    base: date | None = None
    if subscription.status == "trial":
        base = subscription.trial_ends_on
    elif subscription.status == "active":
        base = subscription.current_period_end
    if base is None:
        return None
    return base + timedelta(days=grace_period_days)


def _is_expired(
    subscription: Subscription,
    today: date,
    grace_period_days: int = 0,
) -> bool:
    effective_grace = compute_effective_grace_end(subscription, grace_period_days)
    if effective_grace is not None and today <= effective_grace:
        return False
    if subscription.status == "trial" and subscription.trial_ends_on is not None:
        return today > subscription.trial_ends_on
    if subscription.status == "active" and subscription.current_period_end is not None:
        return today > subscription.current_period_end
    return subscription.status == "expired"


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
    policy = await get_expiry_policy(session)
    enforce_expiry = policy["enforce_expiry"]
    grace_days = policy["grace_period_days"]
    effective_grace = compute_effective_grace_end(subscription, grace_days)
    today = date.today()

    if subscription.status in {"suspended", "cancelled"}:
        return SchoolEntitlements(
            subscription_status=subscription.status,
            plan_code=plan.code,
            plan_modules=frozenset(plan_modules),
            enabled_modules=frozenset({"core"}),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
            trial_ends_on=subscription.trial_ends_on,
            current_period_end=subscription.current_period_end,
            grace_period_ends_on=effective_grace,
            grace_period_days=grace_days,
            expiry_enforced=enforce_expiry,
        )

    if enforce_expiry and _is_expired(subscription, today, grace_period_days=grace_days):
        return SchoolEntitlements(
            subscription_status=subscription.status,
            plan_code=plan.code,
            plan_modules=frozenset(plan_modules),
            enabled_modules=frozenset({"core"}),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
            trial_ends_on=subscription.trial_ends_on,
            current_period_end=subscription.current_period_end,
            grace_period_ends_on=effective_grace,
            grace_period_days=grace_days,
            expiry_enforced=True,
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
        disabled_by_school=frozenset(disabled_by_school),
        trial_ends_on=subscription.trial_ends_on,
        current_period_end=subscription.current_period_end,
        grace_period_ends_on=effective_grace,
        grace_period_days=grace_days,
        expiry_enforced=enforce_expiry,
    )


def resolve_module_restriction(
    entitlements: SchoolEntitlements,
    module_key: str,
    *,
    today: date | None = None,
) -> tuple[str, str] | None:
    """Return (reason_code, message) if module_key is restricted, else None.

    Priority order:
    1. Unassigned subscription
    2. Cancelled / Suspended subscription
    3. Trial expired / Subscription expired (only when expiry enforcement is enabled)
    4. Module not included in current plan
    5. Module disabled by school
    """
    if module_key == "core":
        return None
    if entitlements.subscription_status == "unassigned":
        return (
            REASON_SUBSCRIPTION_UNASSIGNED,
            "No active subscription is assigned to this school.",
        )
    if entitlements.subscription_status == "cancelled":
        return (
            REASON_SUBSCRIPTION_CANCELLED,
            "Your school's subscription has been cancelled.",
        )
    if entitlements.subscription_status == "suspended":
        return (
            REASON_SUBSCRIPTION_SUSPENDED,
            "Your school's subscription is currently suspended.",
        )
    check_date = today or date.today()
    if entitlements.expiry_enforced:
        grace_end = entitlements.grace_period_ends_on
        if grace_end is None and entitlements.grace_period_days > 0:
            base = (
                entitlements.trial_ends_on
                if entitlements.subscription_status == "trial"
                else entitlements.current_period_end
            )
            if base is not None:
                grace_end = base + timedelta(days=entitlements.grace_period_days)
        grace_active = grace_end is not None and check_date <= grace_end
        if not grace_active:
            if (
                entitlements.subscription_status == "trial"
                and entitlements.trial_ends_on is not None
                and check_date > entitlements.trial_ends_on
            ):
                return (
                    REASON_TRIAL_EXPIRED,
                    "Your school's trial has ended. Please contact TaleemOS or review your subscription.",
                )
            if (
                entitlements.subscription_status == "expired"
                or (
                    entitlements.subscription_status == "active"
                    and entitlements.current_period_end is not None
                    and check_date > entitlements.current_period_end
                )
            ):
                return (
                    REASON_SUBSCRIPTION_EXPIRED,
                    "Your school's subscription period has expired.",
                )
    if module_key not in entitlements.plan_modules:
        return (
            REASON_PLAN_MODULE_NOT_INCLUDED,
            f"Module '{module_key}' is not included in your current plan.",
        )
    if module_key in entitlements.disabled_by_school:
        return (
            REASON_SCHOOL_MODULE_DISABLED,
            f"Module '{module_key}' is included in your subscription but has been disabled by your school.",
        )
    return None


def require_module(module_key: str) -> Callable:
    """FastAPI dependency rejecting requests with structured restriction codes."""

    async def _dependency(
        tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
    ) -> tuple[AsyncSession, TenantContext]:
        session, tenant = tenant_db
        entitlements = await get_school_entitlements(session, tenant.school_id)
        if module_key not in entitlements.enabled_modules:
            restriction = resolve_module_restriction(entitlements, module_key)
            if restriction is not None:
                code, message = restriction
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail={"code": code, "module_key": module_key, "message": message},
                )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": REASON_PLAN_MODULE_NOT_INCLUDED,
                    "module_key": module_key,
                    "message": f"Module '{module_key}' is disabled or not included in the school's plan",
                },
            )
        return session, tenant

    return _dependency
