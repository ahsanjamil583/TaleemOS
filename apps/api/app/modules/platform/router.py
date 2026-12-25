import secrets
import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import VALID_MODULE_KEYS, get_school_entitlements
from app.core.policy import DEFAULT_ROLE_PERMISSIONS, has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db, set_transaction_school_context
from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.auth.models import UserSession
from app.modules.auth.router import require_verified_session
from app.modules.platform.models import (
    Plan,
    PlatformInvoice,
    SchoolModule,
    Subscription,
    UsageMetric,
)
from app.modules.platform.schemas import (
    DeadLetterEventSummary,
    ModuleToggleRequest,
    ModuleToggleResponse,
    PlanSummary,
    PlatformInvoiceSummary,
    PlatformSchoolCreateRequest,
    PlatformSchoolSummary,
    PlatformSubscriptionUpdateRequest,
    PlatformUsageSchoolRow,
    SchoolSubscriptionResponse,
    UsageMetricSummary,
)
from app.modules.tenancy.models import (
    Campus,
    Membership,
    Role,
    RoleGrant,
    RolePermission,
    School,
    User,
)
from app.workers.models import OutboxEvent

platform_router = APIRouter(prefix="/platform", tags=["platform"])
school_subscription_router = APIRouter(prefix="/schools/{school_id}", tags=["subscription"])


async def require_platform_operator(
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> User:
    _, user = verified
    if not user.is_platform_operator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform operator access required",
        )
    return user


@platform_router.get("/plans", response_model=list[PlanSummary], operation_id="listPlatformPlans")
async def list_platform_plans(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlanSummary]:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        plans = (await db.scalars(select(Plan).order_by(Plan.monthly_price_paisa.asc()))).all()
        return [
            PlanSummary(
                id=p.id,
                code=p.code,
                name=p.name,
                monthly_price_paisa=p.monthly_price_paisa,
                max_students=p.max_students,
                max_campuses=p.max_campuses,
                included_modules=list(p.included_modules or []),
                is_active=p.is_active,
            )
            for p in plans
        ]


@platform_router.get(
    "/schools",
    response_model=list[PlatformSchoolSummary],
    operation_id="listPlatformSchools",
)
async def list_platform_schools(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlatformSchoolSummary]:
    """Return school status and subscription metadata only (no pupil or staff browsing)."""
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        rows = (
            await db.execute(
                select(School, Subscription, Plan)
                .outerjoin(Subscription, Subscription.school_id == School.id)
                .outerjoin(Plan, Plan.id == Subscription.plan_id)
                .order_by(School.created_at.desc())
            )
        ).all()
        return [
            PlatformSchoolSummary(
                school_id=school.id,
                slug=school.slug,
                name=school.name,
                status=school.status,
                subscription_id=sub.id if sub else None,
                plan_code=plan.code if plan else None,
                subscription_status=sub.status if sub else None,
                trial_ends_on=sub.trial_ends_on if sub else None,
                current_period_end=sub.current_period_end if sub else None,
            )
            for school, sub, plan in rows
        ]


@platform_router.post(
    "/schools",
    response_model=PlatformSchoolSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createPlatformSchool",
)
async def create_platform_school(
    body: PlatformSchoolCreateRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    """Manually provision a school, default campus/roles, owner account, and subscription."""
    session_factory = request.app.state.db_session_factory
    adapter = LocalTestIdentityAdapter()
    today = date.today()

    async with session_factory() as db:
        async with db.begin():
            existing_slug = await db.scalar(select(School.id).where(School.slug == body.slug))
            if existing_slug is not None:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="School slug exists")

            plan = await db.scalar(
                select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True))
            )
            if plan is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")

            school = School(
                slug=body.slug,
                name=body.name.strip(),
                status="active",
                timezone="Asia/Karachi",
                locale=body.locale,
            )
            db.add(school)
            await db.flush()

            campus = Campus(
                school_id=school.id,
                code="MAIN",
                name="Main Campus",
                is_default=True,
                status="active",
            )
            db.add(campus)

            owner_role_id: uuid.UUID | None = None
            for role_code, perms in DEFAULT_ROLE_PERMISSIONS.items():
                role = Role(
                    school_id=school.id,
                    code=role_code,
                    name=role_code.title(),
                    is_system=True,
                )
                db.add(role)
                await db.flush()
                if role_code == "owner":
                    owner_role_id = role.id
                for pkey in perms:
                    db.add(
                        RolePermission(school_id=school.id, role_id=role.id, permission_key=pkey)
                    )

            owner_email = body.owner_email.strip().lower()
            owner_user = await db.scalar(select(User).where(User.email == owner_email))
            if owner_user is not None and not body.reuse_existing_user:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Owner email already exists; set reuse_existing_user=true to attach existing account",
                )
            if owner_user is None:
                owner_user = User(
                    email=owner_email,
                    full_name=body.owner_name.strip(),
                    account_state="active",
                    password_hash=adapter.hash_password(body.owner_password),
                )
                db.add(owner_user)
                await db.flush()

            membership = Membership(
                school_id=school.id,
                user_id=owner_user.id,
                context_type="staff",
                status="active",
            )
            db.add(membership)
            await db.flush()
            assert owner_role_id is not None
            db.add(
                RoleGrant(
                    school_id=school.id,
                    membership_id=membership.id,
                    role_id=owner_role_id,
                    campus_id=None,
                )
            )

            trial_end = today + timedelta(days=14) if body.subscription_status == "trial" else None
            period_end = today + timedelta(days=30) if body.subscription_status == "active" else None
            sub = Subscription(
                school_id=school.id,
                plan_id=plan.id,
                status=body.subscription_status,
                trial_ends_on=trial_end,
                current_period_end=period_end,
            )
            db.add(sub)
            await db.flush()

            if body.subscription_status == "active":
                inv_num = f"SAAS-{today.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"
                db.add(
                    PlatformInvoice(
                        subscription_id=sub.id,
                        school_id=school.id,
                        invoice_number=inv_num,
                        amount_paisa=plan.monthly_price_paisa,
                        currency="PKR",
                        status="issued",
                        period_start=today,
                        period_end=today + timedelta(days=30),
                    )
                )

            await set_transaction_school_context(db, school.id, use_runtime_role=False)
            await record_audit_event(
                db,
                school_id=school.id,
                actor_user_id=operator.id,
                actor_context="platform_operator",
                action="school.provisioned",
                target_type="school",
                target_id=str(school.id),
                metadata={
                    "plan_code": plan.code,
                    "status": sub.status,
                },
            )

            return PlatformSchoolSummary(
                school_id=school.id,
                slug=school.slug,
                name=school.name,
                status=school.status,
                subscription_id=sub.id,
                plan_code=plan.code,
                subscription_status=sub.status,
                trial_ends_on=sub.trial_ends_on,
                current_period_end=sub.current_period_end,
            )


@platform_router.patch(
    "/subscriptions/{subscription_id}",
    response_model=PlatformSchoolSummary,
    operation_id="updatePlatformSubscription",
)
async def update_platform_subscription(
    subscription_id: uuid.UUID,
    body: PlatformSubscriptionUpdateRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    session_factory = request.app.state.db_session_factory
    today = date.today()

    async with session_factory() as db:
        async with db.begin():
            sub = await db.scalar(select(Subscription).where(Subscription.id == subscription_id))
            if sub is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found"
                )

            if body.plan_code is not None:
                new_plan = await db.scalar(
                    select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True))
                )
                if new_plan is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found")
                sub.plan_id = new_plan.id

            if body.status is not None:
                sub.status = body.status
            if body.trial_ends_on is not None:
                sub.trial_ends_on = body.trial_ends_on
            if body.current_period_end is not None:
                sub.current_period_end = body.current_period_end

            school = await db.scalar(select(School).where(School.id == sub.school_id))
            plan = await db.scalar(select(Plan).where(Plan.id == sub.plan_id))
            assert school is not None and plan is not None

            if body.status == "suspended":
                school.status = "suspended"
            elif body.status in {"active", "trial"}:
                school.status = "active"

            if body.issue_invoice:
                inv_num = f"SAAS-{today.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"
                db.add(
                    PlatformInvoice(
                        subscription_id=sub.id,
                        school_id=school.id,
                        invoice_number=inv_num,
                        amount_paisa=plan.monthly_price_paisa,
                        currency="PKR",
                        status="issued",
                        period_start=today,
                        period_end=sub.current_period_end or (today + timedelta(days=30)),
                    )
                )

            await set_transaction_school_context(db, school.id, use_runtime_role=False)
            await record_audit_event(
                db,
                school_id=school.id,
                actor_user_id=operator.id,
                actor_context="platform_operator",
                action="subscription.updated",
                target_type="subscription",
                target_id=str(sub.id),
                metadata={
                    "plan_code": plan.code,
                    "status": sub.status,
                    "issue_invoice": body.issue_invoice,
                },
            )

            return PlatformSchoolSummary(
                school_id=school.id,
                slug=school.slug,
                name=school.name,
                status=school.status,
                subscription_id=sub.id,
                plan_code=plan.code,
                subscription_status=sub.status,
                trial_ends_on=sub.trial_ends_on,
                current_period_end=sub.current_period_end,
            )


@platform_router.get(
    "/usage",
    response_model=list[PlatformUsageSchoolRow],
    operation_id="getPlatformUsage",
)
async def get_platform_usage(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlatformUsageSchoolRow]:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        school_rows = (
            await db.execute(
                select(School, Subscription, Plan)
                .outerjoin(Subscription, Subscription.school_id == School.id)
                .outerjoin(Plan, Plan.id == Subscription.plan_id)
                .order_by(School.name.asc())
            )
        ).all()

        metric_rows = (
            await db.execute(
                select(UsageMetric.school_id, UsageMetric.metric_key, UsageMetric.metric_value)
            )
        ).all()
        metrics_by_school: dict[uuid.UUID, dict[str, int]] = {}
        for sid, mkey, mval in metric_rows:
            metrics_by_school.setdefault(sid, {})[mkey] = int(mval)

        invoice_totals = (
            await db.execute(
                select(
                    PlatformInvoice.school_id,
                    func.coalesce(func.sum(PlatformInvoice.amount_paisa), 0),
                )
                .where(PlatformInvoice.status != "void")
                .group_by(PlatformInvoice.school_id)
            )
        ).all()
        invoiced_by_school = {sid: int(total) for sid, total in invoice_totals}

        return [
            PlatformUsageSchoolRow(
                school_id=school.id,
                school_slug=school.slug,
                school_name=school.name,
                plan_code=plan.code if plan else None,
                subscription_status=sub.status if sub else None,
                storage_bytes=metrics_by_school.get(school.id, {}).get("storage_bytes", 0),
                messages_sent=metrics_by_school.get(school.id, {}).get("messages_sent", 0),
                saas_invoiced_paisa=invoiced_by_school.get(school.id, 0),
            )
            for school, sub, plan in school_rows
        ]


@school_subscription_router.get(
    "/subscription",
    response_model=SchoolSubscriptionResponse,
    operation_id="getSchoolSubscription",
)
async def get_school_subscription(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SchoolSubscriptionResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "roles.read")
        or await has_permission(session, tenant, "roles.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: roles.read",
        )

    entitlements = await get_school_entitlements(session, tenant.school_id)
    sub = await session.scalar(
        select(Subscription).where(Subscription.school_id == tenant.school_id)
    )
    plan = (
        await session.scalar(select(Plan).where(Plan.id == sub.plan_id)) if sub is not None else None
    )
    invoices = (
        await session.scalars(
            select(PlatformInvoice)
            .where(PlatformInvoice.school_id == tenant.school_id)
            .order_by(PlatformInvoice.created_at.desc())
        )
    ).all()
    metrics = (
        await session.scalars(
            select(UsageMetric)
            .where(UsageMetric.school_id == tenant.school_id)
            .order_by(UsageMetric.metric_key.asc())
        )
    ).all()

    return SchoolSubscriptionResponse(
        school_id=tenant.school_id,
        plan_code=entitlements.plan_code,
        plan_name=plan.name if plan else "Unassigned",
        subscription_status=entitlements.subscription_status,
        trial_ends_on=sub.trial_ends_on if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        max_students=entitlements.max_students,
        max_campuses=entitlements.max_campuses,
        plan_modules=sorted(entitlements.plan_modules),
        enabled_modules=sorted(entitlements.enabled_modules),
        invoices=[
            PlatformInvoiceSummary(
                id=inv.id,
                invoice_number=inv.invoice_number,
                amount_paisa=inv.amount_paisa,
                currency=inv.currency,
                status=inv.status,
                period_start=inv.period_start,
                period_end=inv.period_end,
                created_at=inv.created_at,
            )
            for inv in invoices
        ],
        usage_metrics=[
            UsageMetricSummary(
                metric_key=m.metric_key,
                metric_value=m.metric_value,
                recorded_at=m.recorded_at,
            )
            for m in metrics
        ],
    )


@school_subscription_router.put(
    "/modules/{module_key}",
    response_model=ModuleToggleResponse,
    operation_id="setSchoolModuleEnabled",
)
async def set_school_module_enabled(
    module_key: str,
    body: ModuleToggleRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("roles.manage")),
) -> ModuleToggleResponse:
    session, tenant = tenant_db
    if module_key not in VALID_MODULE_KEYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown module key: {module_key}",
        )
    if module_key == "core" and not body.enabled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Core module cannot be disabled",
        )

    entitlements = await get_school_entitlements(session, tenant.school_id)
    if body.enabled and module_key not in entitlements.plan_modules:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Module '{module_key}' is not included in the school's current plan",
        )

    row = await session.scalar(
        select(SchoolModule).where(
            SchoolModule.school_id == tenant.school_id,
            SchoolModule.module_key == module_key,
        )
    )
    if row is None:
        row = SchoolModule(
            school_id=tenant.school_id,
            module_key=module_key,
            enabled=body.enabled,
        )
        session.add(row)
    else:
        row.enabled = body.enabled
    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="module.toggled",
        target_type="school_module",
        target_id=module_key,
        metadata={"module_key": module_key, "enabled": row.enabled},
    )

    updated = await get_school_entitlements(session, tenant.school_id)
    return ModuleToggleResponse(
        module_key=module_key,
        enabled=row.enabled,
        effective_enabled=module_key in updated.enabled_modules,
    )


@platform_router.get(
    "/outbox/dead-letter",
    response_model=list[DeadLetterEventSummary],
    operation_id="listPlatformDeadLetterEvents",
)
async def list_platform_dead_letter_events(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[DeadLetterEventSummary]:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        rows = (
            await db.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.status == "dead_letter")
                .order_by(OutboxEvent.created_at.desc())
                .limit(100)
            )
        ).all()
        return [DeadLetterEventSummary.model_validate(r) for r in rows]


@platform_router.post(
    "/outbox/{event_id}/requeue",
    response_model=DeadLetterEventSummary,
    operation_id="requeueDeadLetterEvent",
)
async def requeue_dead_letter_event(
    event_id: uuid.UUID,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> DeadLetterEventSummary:
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        async with db.begin():
            event = await db.scalar(select(OutboxEvent).where(OutboxEvent.id == event_id))
            if event is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Outbox event not found"
                )
            if event.status != "dead_letter":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Only dead_letter events can be requeued (current: {event.status})",
                )
            event.status = "pending"
            event.attempts = 0
            event.next_attempt_at = datetime.now(timezone.utc)
            event.claimed_by = None
            event.claimed_at = None
            event.last_error = None

            await set_transaction_school_context(db, event.school_id, use_runtime_role=False)
            await record_audit_event(
                db,
                school_id=event.school_id,
                actor_user_id=operator.id,
                actor_context="platform_operator",
                action="outbox.requeued",
                target_type="outbox_event",
                target_id=str(event.id),
                metadata={"event_type": event.event_type},
            )
            return DeadLetterEventSummary.model_validate(event)
