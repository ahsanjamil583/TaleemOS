"""Plans & Pricing CRUD with immutable PlanVersion snapshots and impact preview."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import CORE_REQUIRED_MODULES, VALID_MODULE_KEYS
from app.core.tenancy import set_transaction_school_context
from app.modules.platform.models import Plan, PlanVersion, Subscription
from app.modules.platform.schemas import (
    PlanCreateRequest,
    PlanImpactPreview,
    PlanSummary,
    PlanUpdateRequest,
    PlanVersionSummary,
)


def plan_to_summary(plan: Plan) -> PlanSummary:
    return PlanSummary(
        id=plan.id,
        code=plan.code,
        name=plan.name,
        description=plan.description,
        monthly_price_paisa=plan.monthly_price_paisa,
        annual_price_paisa=plan.annual_price_paisa,
        max_students=plan.max_students,
        max_campuses=plan.max_campuses,
        trial_days=plan.trial_days,
        display_order=plan.display_order,
        version=plan.version,
        included_modules=sorted(set(plan.included_modules or [])),
        is_active=plan.is_active,
    )


def _validate_modules(modules: list[str]) -> list[str]:
    clean = sorted({m.strip().lower() for m in modules if m.strip()})
    unknown = set(clean) - VALID_MODULE_KEYS
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown module key(s): {', '.join(sorted(unknown))}",
        )
    return sorted(set(clean) | CORE_REQUIRED_MODULES)


async def list_plans(db: AsyncSession, *, include_inactive: bool = True) -> list[PlanSummary]:
    stmt = select(Plan)
    if not include_inactive:
        stmt = stmt.where(Plan.is_active.is_(True))
    stmt = stmt.order_by(Plan.display_order.asc(), Plan.monthly_price_paisa.asc(), Plan.name.asc())
    plans = (await db.scalars(stmt)).all()
    return [plan_to_summary(p) for p in plans]


async def create_plan(
    db: AsyncSession,
    *,
    body: PlanCreateRequest,
    operator_user_id: uuid.UUID,
) -> PlanSummary:
    existing = await db.scalar(select(Plan.id).where(Plan.code == body.code.strip().lower()))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Plan code '{body.code}' already exists",
        )
    modules = _validate_modules(body.included_modules)
    plan = Plan(
        code=body.code.strip().lower(),
        name=body.name.strip(),
        description=body.description.strip() if body.description else None,
        monthly_price_paisa=body.monthly_price_paisa,
        annual_price_paisa=body.annual_price_paisa,
        max_students=body.max_students,
        max_campuses=body.max_campuses,
        trial_days=body.trial_days,
        display_order=body.display_order,
        version=1,
        included_modules=modules,
        is_active=True,
    )
    db.add(plan)
    await db.flush()
    db.add(
        PlanVersion(
            plan_id=plan.id,
            version=1,
            name=plan.name,
            monthly_price_paisa=plan.monthly_price_paisa,
            annual_price_paisa=plan.annual_price_paisa,
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
            trial_days=plan.trial_days,
            included_modules=list(plan.included_modules),
            changed_by_user_id=operator_user_id,
            change_reason="Initial plan creation",
        )
    )
    await db.flush()
    return plan_to_summary(plan)


async def preview_plan_update_impact(
    db: AsyncSession,
    *,
    plan_id: uuid.UUID,
    body: PlanUpdateRequest,
) -> PlanImpactPreview:
    plan = await db.get(Plan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
    affected = int(
        await db.scalar(
            select(func.count(Subscription.id)).where(Subscription.plan_id == plan.id)
        )
        or 0
    )
    old_modules = set(plan.included_modules or []) | CORE_REQUIRED_MODULES
    new_modules = (
        set(_validate_modules(body.included_modules))
        if body.included_modules is not None
        else old_modules
    )
    new_price = body.monthly_price_paisa if body.monthly_price_paisa is not None else plan.monthly_price_paisa
    new_students = body.max_students if body.max_students is not None else plan.max_students
    new_campuses = body.max_campuses if body.max_campuses is not None else plan.max_campuses
    return PlanImpactPreview(
        plan_id=plan.id,
        plan_code=plan.code,
        affected_schools=affected,
        added_modules=sorted(new_modules - old_modules),
        removed_modules=sorted(old_modules - new_modules),
        monthly_price_diff_paisa=new_price - plan.monthly_price_paisa,
        student_limit_diff=new_students - plan.max_students,
        campus_limit_diff=new_campuses - plan.max_campuses,
    )


async def update_plan(
    db: AsyncSession,
    *,
    plan_id: uuid.UUID,
    body: PlanUpdateRequest,
    operator_user_id: uuid.UUID,
) -> PlanSummary:
    plan = await db.scalar(select(Plan).where(Plan.id == plan_id).with_for_update())
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

    old_modules = set(plan.included_modules or [])
    if body.included_modules is not None:
        new_modules = _validate_modules(body.included_modules)
        plan.included_modules = new_modules

    if body.name is not None:
        plan.name = body.name.strip()
    if body.description is not None:
        plan.description = body.description.strip() or None
    if body.monthly_price_paisa is not None:
        plan.monthly_price_paisa = body.monthly_price_paisa
    if body.annual_price_paisa is not None:
        plan.annual_price_paisa = body.annual_price_paisa
    if body.max_students is not None:
        plan.max_students = body.max_students
    if body.max_campuses is not None:
        plan.max_campuses = body.max_campuses
    if body.trial_days is not None:
        plan.trial_days = body.trial_days
    if body.display_order is not None:
        plan.display_order = body.display_order
    if body.is_active is not None:
        plan.is_active = body.is_active

    plan.version = (plan.version or 1) + 1
    await db.flush()

    db.add(
        PlanVersion(
            plan_id=plan.id,
            version=plan.version,
            name=plan.name,
            monthly_price_paisa=plan.monthly_price_paisa,
            annual_price_paisa=plan.annual_price_paisa,
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
            trial_days=plan.trial_days,
            included_modules=list(plan.included_modules),
            changed_by_user_id=operator_user_id,
            change_reason=body.reason.strip(),
        )
    )

    # Record an audit event on one affected school only? No — keep audit per affected school
    # only if strictly needed; for now, PlanVersion holds the immutable platform audit trail.
    affected_schools = (
        await db.scalars(select(Subscription.school_id).where(Subscription.plan_id == plan.id))
    ).all()
    if affected_schools:
        for sid in affected_schools:
            await set_transaction_school_context(db, sid, use_runtime_role=False)
            await record_audit_event(
                db,
                school_id=sid,
                actor_user_id=operator_user_id,
                actor_context="platform_operator",
                action="plan.updated",
                target_type="plan",
                target_id=str(plan.id),
                metadata={
                    "plan_code": plan.code,
                    "version": plan.version,
                    "reason": body.reason.strip(),
                    "modules_changed": sorted(set(plan.included_modules or []) ^ old_modules),
                },
            )
    await db.flush()
    return plan_to_summary(plan)


async def list_plan_versions(db: AsyncSession, plan_id: uuid.UUID) -> list[PlanVersionSummary]:
    rows = (
        await db.scalars(
            select(PlanVersion)
            .where(PlanVersion.plan_id == plan_id)
            .order_by(PlanVersion.version.desc())
        )
    ).all()
    return [
        PlanVersionSummary(
            id=r.id,
            plan_id=r.plan_id,
            version=r.version,
            name=r.name,
            monthly_price_paisa=r.monthly_price_paisa,
            annual_price_paisa=r.annual_price_paisa,
            max_students=r.max_students,
            max_campuses=r.max_campuses,
            trial_days=r.trial_days,
            included_modules=list(r.included_modules or []),
            change_reason=r.change_reason,
            created_at=r.created_at,
        )
        for r in rows
    ]
