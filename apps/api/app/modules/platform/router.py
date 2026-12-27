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
from app.modules.platform.provisioning import provision_school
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
    PlatformSchoolCreateResponse,
    PlatformSchoolSummary,
    PlatformSubscriptionUpdateRequest,
    PlatformUsageSchoolRow,
    SchoolSubscriptionResponse,
    UsageMetricSummary,
)
from app.modules.registration.activation import (
    deliver_owner_activation,
    find_school_owner,
    issue_owner_activation,
)
from app.modules.registration.models import OwnerActivation
from app.modules.registration.schemas import OwnerActivationResult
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
    """Platform access needs both the operator flag and an admin-surface session.

    Requiring the audience as well as the flag means a session minted at the
    ordinary school login can never reach platform endpoints, so an operator's
    school-side session is not a path into the admin console.
    """
    session_row, user = verified
    if not user.is_platform_operator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform operator access required",
        )
    if session_row.audience != "platform":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sign in through the platform administrator page to use this area",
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
        pending_owner_schools = set(
            await db.scalars(
                select(Membership.school_id)
                .join(User, User.id == Membership.user_id)
                .join(RoleGrant, RoleGrant.membership_id == Membership.id)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(User.account_state == "invited", Role.code == "owner")
            )
        )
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
                owner_activation_pending=school.id in pending_owner_schools,
            )
            for school, sub, plan in rows
        ]


@platform_router.post(
    "/schools",
    response_model=PlatformSchoolCreateResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createPlatformSchool",
)
async def create_platform_school(
    body: PlatformSchoolCreateRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolCreateResponse:
    """Method A: manually provision a school, its owner account and subscription.

    Shares `provision_school` with the self-registration approval path so both
    routes produce an identical tenant.
    """
    session_factory = request.app.state.db_session_factory
    adapter = LocalTestIdentityAdapter()

    activation: tuple[OwnerActivation, str] | None = None
    async with session_factory() as db:
        async with db.begin():
            result = await provision_school(
                db,
                slug=body.slug,
                name=body.name,
                locale=body.locale,
                owner_email=body.owner_email,
                owner_name=body.owner_name,
                owner_password_hash=(
                    adapter.hash_password(body.owner_password) if body.owner_password else None
                ),
                owner_account_state="active" if body.owner_password else "invited",
                plan_code=body.plan_code,
                subscription_status=body.subscription_status,
                actor_user_id=operator.id,
                actor_context="platform_operator",
                reuse_existing_user=body.reuse_existing_user,
                audit_metadata={"route": "manual"},
            )
            if result.owner_user.account_state == "invited":
                activation = await issue_owner_activation(
                    db, owner=result.owner_user, issued_by_user_id=operator.id
                )
            response = PlatformSchoolCreateResponse(
                school_id=result.school.id,
                slug=result.school.slug,
                name=result.school.name,
                status=result.school.status,
                subscription_id=result.subscription.id,
                plan_code=result.plan.code,
                subscription_status=result.subscription.status,
                trial_ends_on=result.subscription.trial_ends_on,
                current_period_end=result.subscription.current_period_end,
            )

    # Sent only once the school is committed.
    if activation is not None:
        response.owner_activation = await deliver_owner_activation(
            request.app.state.settings,
            activation=activation[0],
            raw_token=activation[1],
            school_name=response.name,
        )
    return response


@platform_router.post(
    "/schools/{school_id}/owner-activation",
    response_model=OwnerActivationResult,
    operation_id="reissueOwnerActivation",
)
async def reissue_owner_activation(
    school_id: uuid.UUID,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> OwnerActivationResult:
    """Replace a lost or expired activation link. Never applies to an active account."""
    session_factory = request.app.state.db_session_factory
    async with session_factory() as db:
        async with db.begin():
            school = await db.get(School, school_id)
            owner = await find_school_owner(db, school_id) if school is not None else None
            if school is None or owner is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="School owner not found"
                )
            if owner.account_state != "invited":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="This owner has already activated their account",
                )
            activation, raw_token = await issue_owner_activation(
                db, owner=owner, issued_by_user_id=operator.id
            )
            await set_transaction_school_context(db, school.id, use_runtime_role=False)
            await record_audit_event(
                db,
                school_id=school.id,
                actor_user_id=operator.id,
                actor_context="platform_operator",
                action="school.owner_activation_reissued",
                target_type="user",
                target_id=str(owner.id),
            )
    return await deliver_owner_activation(
        request.app.state.settings,
        activation=activation,
        raw_token=raw_token,
        school_name=school.name,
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
