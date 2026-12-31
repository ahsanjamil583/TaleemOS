import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import VALID_MODULE_KEYS, get_expiry_policy, get_school_entitlements
from app.core.policy import has_permission, require_permission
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
from app.modules.platform.plans_service import (
    create_plan,
    list_plan_versions,
    list_plans,
    plan_to_summary,
    preview_plan_update_impact,
    update_plan,
)
from app.modules.platform.provisioning import provision_school
from app.modules.platform.requests_service import (
    admin_transition_request,
    cancel_owner_request,
    create_change_request,
    list_change_requests,
    submit_owner_info_response,
)
from app.modules.platform.schemas import (
    ActivateSubscriptionRequest,
    CancelSubscriptionRequest,
    ChangePlanRequest,
    DeadLetterEventSummary,
    ExtendTrialRequest,
    ModuleToggleRequest,
    ModuleToggleResponse,
    PlanComparisonResponse,
    PlanCreateRequest,
    PlanImpactPreview,
    PlanSummary,
    PlanUpdateRequest,
    PlanVersionSummary,
    PlatformAnalyticsSummary,
    PlatformExpiryPolicySummary,
    PlatformExpiryPolicyUpdate,
    PlatformInvoiceSummary,
    PlatformPaymentCreateRequest,
    PlatformPaymentReverseRequest,
    PlatformPaymentSummary,
    PlatformSchoolCreateRequest,
    PlatformSchoolCreateResponse,
    PlatformSchoolSummary,
    PlatformSubscriptionsPage,
    PlatformSubscriptionUpdateRequest,
    PlatformUsageSchoolRow,
    RenewSubscriptionRequest,
    ResumeSubscriptionRequest,
    ScheduledChangeSummary,
    SchoolSubscriptionResponse,
    SubscriptionChangeHistoryPage,
    SubscriptionChangeRequestAdminAction,
    SubscriptionChangeRequestCreate,
    SubscriptionChangeRequestOwnerResponse,
    SubscriptionChangeRequestSummary,
    SuspendSubscriptionRequest,
    UsageMetricSummary,
)
from app.modules.platform.subscription_service import (
    activate_subscription,
    cancel_scheduled_change,
    cancel_subscription,
    change_subscription_plan,
    compare_plans_for_subscription,
    extend_trial,
    get_platform_analytics,
    get_school_usage_counts,
    invoice_to_summary,
    list_platform_invoices,
    list_platform_payments,
    list_scheduled_changes,
    list_subscription_history,
    list_subscriptions_dashboard,
    record_platform_payment,
    renew_subscription,
    resume_subscription,
    reverse_platform_payment,
    suspend_subscription,
    update_expiry_policy,
)
from app.modules.registration.activation import (
    deliver_owner_activation,
    find_school_owner,
    issue_owner_activation,
)
from app.modules.registration.models import OwnerActivation
from app.modules.registration.schemas import OwnerActivationResult
from app.modules.tenancy.models import Membership, Role, RoleGrant, School, User
from app.workers.models import OutboxEvent

platform_router = APIRouter(prefix="/platform", tags=["platform"])
school_subscription_router = APIRouter(prefix="/schools/{school_id}", tags=["subscription"])


async def require_platform_operator(
    verified: tuple[UserSession, User] = Depends(require_verified_session),
) -> User:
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


# =====================================================================
# Plans & Pricing (Phase 4, also used dynamically by Phase 1)
# =====================================================================


@platform_router.get("/plans", response_model=list[PlanSummary], operation_id="listPlatformPlans")
async def list_platform_plans(
    request: Request,
    include_inactive: bool = Query(default=True),
    _: User = Depends(require_platform_operator),
) -> list[PlanSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_plans(db, include_inactive=include_inactive)


@platform_router.post(
    "/plans",
    response_model=PlanSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createPlatformPlan",
)
async def create_platform_plan(
    body: PlanCreateRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlanSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await create_plan(db, body=body, operator_user_id=operator.id)


@platform_router.post(
    "/plans/{plan_id}/impact-preview",
    response_model=PlanImpactPreview,
    operation_id="previewPlatformPlanImpact",
)
async def preview_platform_plan_impact(
    plan_id: uuid.UUID,
    body: PlanUpdateRequest,
    request: Request,
    _: User = Depends(require_platform_operator),
) -> PlanImpactPreview:
    async with request.app.state.db_session_factory() as db:
        return await preview_plan_update_impact(db, plan_id=plan_id, body=body)


@platform_router.patch(
    "/plans/{plan_id}",
    response_model=PlanSummary,
    operation_id="updatePlatformPlan",
)
async def update_platform_plan(
    plan_id: uuid.UUID,
    body: PlanUpdateRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlanSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await update_plan(db, plan_id=plan_id, body=body, operator_user_id=operator.id)


@platform_router.get(
    "/plans/{plan_id}/versions",
    response_model=list[PlanVersionSummary],
    operation_id="listPlatformPlanVersions",
)
async def get_platform_plan_versions(
    plan_id: uuid.UUID,
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlanVersionSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_plan_versions(db, plan_id)


# =====================================================================
# Schools & Provisioning (Preserved)
# =====================================================================


@platform_router.get(
    "/schools",
    response_model=list[PlatformSchoolSummary],
    operation_id="listPlatformSchools",
)
async def list_platform_schools(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlatformSchoolSummary]:
    async with request.app.state.db_session_factory() as db:
        page = await list_subscriptions_dashboard(db, page=1, page_size=500)
        return page.items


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
                plan_id=result.plan.id,
                plan_code=result.plan.code,
                plan_name=result.plan.name,
                subscription_status=result.subscription.status,
                subscription_version=result.subscription.version or 1,
                billing_cycle=result.subscription.billing_cycle or "monthly",
                trial_ends_on=result.subscription.trial_ends_on,
                current_period_start=result.subscription.current_period_start,
                current_period_end=result.subscription.current_period_end,
                max_students=result.plan.max_students,
                max_campuses=result.plan.max_campuses,
            )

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


# =====================================================================
# School Subscriptions Dashboard & Lifecycle (Phase 1 & Phase 3)
# =====================================================================


@platform_router.get(
    "/subscriptions",
    response_model=PlatformSubscriptionsPage,
    operation_id="listPlatformSubscriptions",
)
async def list_platform_subscriptions_route(
    request: Request,
    q: str | None = Query(default=None),
    plan_code: str | None = Query(default=None),
    sub_status: str | None = Query(default=None, alias="status"),
    expiring_within_days: int | None = Query(default=None, ge=0, le=365),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _: User = Depends(require_platform_operator),
) -> PlatformSubscriptionsPage:
    async with request.app.state.db_session_factory() as db:
        return await list_subscriptions_dashboard(
            db,
            q=q,
            plan_code=plan_code,
            sub_status=sub_status,
            expiring_within_days=expiring_within_days,
            page=page,
            page_size=page_size,
        )


@platform_router.get(
    "/subscriptions/{subscription_id}/compare",
    response_model=PlanComparisonResponse,
    operation_id="comparePlatformSubscriptionPlan",
)
async def compare_platform_subscription_plan(
    subscription_id: uuid.UUID,
    target_plan_code: str = Query(..., min_length=2, max_length=64),
    request: Request = None,  # type: ignore[assignment]
    _: User = Depends(require_platform_operator),
) -> PlanComparisonResponse:
    async with request.app.state.db_session_factory() as db:
        return await compare_plans_for_subscription(
            db, subscription_id=subscription_id, target_plan_code=target_plan_code
        )


@platform_router.post(
    "/subscriptions/{subscription_id}/change-plan",
    response_model=PlatformSchoolSummary,
    operation_id="changePlatformSubscriptionPlan",
)
async def change_platform_subscription_plan(
    subscription_id: uuid.UUID,
    body: ChangePlanRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await change_subscription_plan(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
                idempotency_key=idempotency_key,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/extend-trial",
    response_model=PlatformSchoolSummary,
    operation_id="extendPlatformSubscriptionTrial",
)
async def extend_platform_subscription_trial(
    subscription_id: uuid.UUID,
    body: ExtendTrialRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await extend_trial(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
                idempotency_key=idempotency_key,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/activate",
    response_model=PlatformSchoolSummary,
    operation_id="activatePlatformSubscription",
)
async def activate_platform_subscription_route(
    subscription_id: uuid.UUID,
    body: ActivateSubscriptionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await activate_subscription(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
                idempotency_key=idempotency_key,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/renew",
    response_model=PlatformSchoolSummary,
    operation_id="renewPlatformSubscription",
)
async def renew_platform_subscription_route(
    subscription_id: uuid.UUID,
    body: RenewSubscriptionRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await renew_subscription(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
                idempotency_key=idempotency_key,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/suspend",
    response_model=PlatformSchoolSummary,
    operation_id="suspendPlatformSubscription",
)
async def suspend_platform_subscription_route(
    subscription_id: uuid.UUID,
    body: SuspendSubscriptionRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await suspend_subscription(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/resume",
    response_model=PlatformSchoolSummary,
    operation_id="resumePlatformSubscription",
)
async def resume_platform_subscription_route(
    subscription_id: uuid.UUID,
    body: ResumeSubscriptionRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await resume_subscription(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
            )


@platform_router.post(
    "/subscriptions/{subscription_id}/cancel",
    response_model=PlatformSchoolSummary,
    operation_id="cancelPlatformSubscription",
)
async def cancel_platform_subscription_route(
    subscription_id: uuid.UUID,
    body: CancelSubscriptionRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await cancel_subscription(
                db,
                subscription_id=subscription_id,
                body=body,
                operator_user_id=operator.id,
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
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformSchoolSummary:
    """Backward-compatible PATCH routed through the hardened lifecycle services."""
    reason = (body.reason or "Updated via legacy subscription endpoint").strip()
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            if body.status == "active":
                return await activate_subscription(
                    db,
                    subscription_id=subscription_id,
                    body=ActivateSubscriptionRequest(
                        plan_code=body.plan_code,
                        period_end=body.current_period_end,
                        generate_invoice=body.issue_invoice,
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                    idempotency_key=idempotency_key,
                )
            if body.status == "suspended":
                return await suspend_subscription(
                    db,
                    subscription_id=subscription_id,
                    body=SuspendSubscriptionRequest(
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                )
            if body.status == "cancelled":
                return await cancel_subscription(
                    db,
                    subscription_id=subscription_id,
                    body=CancelSubscriptionRequest(
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                )
            if body.plan_code is not None:
                return await change_subscription_plan(
                    db,
                    subscription_id=subscription_id,
                    body=ChangePlanRequest(
                        target_plan_code=body.plan_code,
                        keep_current_status=True,
                        billing_method="full_invoice" if body.issue_invoice else "no_invoice",
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                    idempotency_key=idempotency_key,
                )
            if body.trial_ends_on is not None:
                return await extend_trial(
                    db,
                    subscription_id=subscription_id,
                    body=ExtendTrialRequest(
                        new_trial_ends_on=body.trial_ends_on,
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                    idempotency_key=idempotency_key,
                )
            if body.status == "trial":
                return await resume_subscription(
                    db,
                    subscription_id=subscription_id,
                    body=ResumeSubscriptionRequest(
                        reason=reason,
                        expected_version=body.expected_version,
                    ),
                    operator_user_id=operator.id,
                )
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No valid subscription update fields provided",
            )


# =====================================================================
# History & Scheduled Changes
# =====================================================================


@platform_router.get(
    "/subscription-history",
    response_model=SubscriptionChangeHistoryPage,
    operation_id="listPlatformSubscriptionHistory",
)
async def list_platform_subscription_history(
    request: Request,
    school_id: uuid.UUID | None = Query(default=None),
    action_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    _: User = Depends(require_platform_operator),
) -> SubscriptionChangeHistoryPage:
    async with request.app.state.db_session_factory() as db:
        return await list_subscription_history(
            db, school_id=school_id, action_type=action_type, page=page, page_size=page_size
        )


@platform_router.get(
    "/scheduled-changes",
    response_model=list[ScheduledChangeSummary],
    operation_id="listPlatformScheduledChanges",
)
async def list_platform_scheduled_changes(
    request: Request,
    school_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    _: User = Depends(require_platform_operator),
) -> list[ScheduledChangeSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_scheduled_changes(db, school_id=school_id, status_filter=status_filter)


@platform_router.post(
    "/scheduled-changes/{change_id}/cancel",
    response_model=ScheduledChangeSummary,
    operation_id="cancelPlatformScheduledChange",
)
async def cancel_platform_scheduled_change(
    change_id: uuid.UUID,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> ScheduledChangeSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await cancel_scheduled_change(
                db, change_id=change_id, operator_user_id=operator.id
            )


# =====================================================================
# Upgrade / Downgrade Requests (Phase 2 — Platform Admin Review)
# =====================================================================


@platform_router.get(
    "/subscription-requests",
    response_model=list[SubscriptionChangeRequestSummary],
    operation_id="listPlatformSubscriptionRequests",
)
async def list_platform_subscription_requests(
    request: Request,
    school_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    _: User = Depends(require_platform_operator),
) -> list[SubscriptionChangeRequestSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_change_requests(db, school_id=school_id, status_filter=status_filter)


@platform_router.post(
    "/subscription-requests/{request_id}/{action}",
    response_model=SubscriptionChangeRequestSummary,
    operation_id="actionPlatformSubscriptionRequest",
)
async def action_platform_subscription_request(
    request_id: uuid.UUID,
    action: str,
    body: SubscriptionChangeRequestAdminAction,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> SubscriptionChangeRequestSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await admin_transition_request(
                db,
                request_id=request_id,
                action=action,
                body=body,
                operator_user_id=operator.id,
            )


# =====================================================================
# Platform Billing: Invoices & Payments (Phase 3 — Separate from School Finance)
# =====================================================================


@platform_router.get(
    "/invoices",
    response_model=list[PlatformInvoiceSummary],
    operation_id="listPlatformInvoices",
)
async def list_platform_invoices_route(
    request: Request,
    school_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    _: User = Depends(require_platform_operator),
) -> list[PlatformInvoiceSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_platform_invoices(db, school_id=school_id, status_filter=status_filter)


@platform_router.get(
    "/payments",
    response_model=list[PlatformPaymentSummary],
    operation_id="listPlatformPayments",
)
async def list_platform_payments_route(
    request: Request,
    school_id: uuid.UUID | None = Query(default=None),
    _: User = Depends(require_platform_operator),
) -> list[PlatformPaymentSummary]:
    async with request.app.state.db_session_factory() as db:
        return await list_platform_payments(db, school_id=school_id)


@platform_router.post(
    "/payments",
    response_model=PlatformPaymentSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="recordPlatformPayment",
)
async def record_platform_payment_route(
    body: PlatformPaymentCreateRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    operator: User = Depends(require_platform_operator),
) -> PlatformPaymentSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await record_platform_payment(
                db,
                body=body,
                operator_user_id=operator.id,
                idempotency_key=idempotency_key,
            )


@platform_router.post(
    "/payments/{payment_id}/reverse",
    response_model=PlatformPaymentSummary,
    operation_id="reversePlatformPayment",
)
async def reverse_platform_payment_route(
    payment_id: uuid.UUID,
    body: PlatformPaymentReverseRequest,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformPaymentSummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            return await reverse_platform_payment(
                db, payment_id=payment_id, body=body, operator_user_id=operator.id
            )


# =====================================================================
# Expiry Policy, Analytics & Usage (Phase 3 & Phase 4)
# =====================================================================


@platform_router.get(
    "/settings/expiry-policy",
    response_model=PlatformExpiryPolicySummary,
    operation_id="getPlatformExpiryPolicy",
)
async def get_platform_expiry_policy_route(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> PlatformExpiryPolicySummary:
    async with request.app.state.db_session_factory() as db:
        data = await get_expiry_policy(db)
        return PlatformExpiryPolicySummary(**data)


@platform_router.put(
    "/settings/expiry-policy",
    response_model=PlatformExpiryPolicySummary,
    operation_id="updatePlatformExpiryPolicy",
)
async def update_platform_expiry_policy_route(
    body: PlatformExpiryPolicyUpdate,
    request: Request,
    operator: User = Depends(require_platform_operator),
) -> PlatformExpiryPolicySummary:
    async with request.app.state.db_session_factory() as db:
        async with db.begin():
            data = await update_expiry_policy(
                db,
                enforce_expiry=body.enforce_expiry,
                grace_period_days=body.grace_period_days,
                operator_user_id=operator.id,
            )
            return PlatformExpiryPolicySummary(**data)


@platform_router.get(
    "/analytics",
    response_model=PlatformAnalyticsSummary,
    operation_id="getPlatformAnalytics",
)
async def get_platform_analytics_route(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> PlatformAnalyticsSummary:
    async with request.app.state.db_session_factory() as db:
        return await get_platform_analytics(db)


@platform_router.get(
    "/usage",
    response_model=list[PlatformUsageSchoolRow],
    operation_id="getPlatformUsage",
)
async def get_platform_usage(
    request: Request,
    _: User = Depends(require_platform_operator),
) -> list[PlatformUsageSchoolRow]:
    async with request.app.state.db_session_factory() as db:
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


# =====================================================================
# School Owner Subscription Endpoints (Phase 2)
# =====================================================================


async def _is_school_owner(session: AsyncSession, tenant: TenantContext) -> bool:
    if tenant.context_type != "staff":
        return False
    today = date.today()
    found = await session.scalar(
        select(Role.id)
        .join(RoleGrant, RoleGrant.role_id == Role.id)
        .where(
            RoleGrant.school_id == tenant.school_id,
            RoleGrant.membership_id == tenant.membership_id,
            Role.code == "owner",
        )
        .where((RoleGrant.starts_on.is_(None)) | (RoleGrant.starts_on <= today))
        .where((RoleGrant.ends_on.is_(None)) | (RoleGrant.ends_on >= today))
    )
    return found is not None


@school_subscription_router.get(
    "/subscription",
    response_model=SchoolSubscriptionResponse,
    operation_id="getSchoolSubscription",
)
async def get_school_subscription(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SchoolSubscriptionResponse:
    session, tenant = tenant_db
    is_owner = await _is_school_owner(session, tenant)
    if not (
        is_owner
        or await has_permission(session, tenant, "roles.read")
        or await has_permission(session, tenant, "roles.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Permission denied: roles.read",
        )

    entitlements = await get_school_entitlements(session, tenant.school_id)
    school = await session.get(School, tenant.school_id)
    sub = await session.scalar(
        select(Subscription).where(Subscription.school_id == tenant.school_id)
    )
    plan = (
        await session.scalar(select(Plan).where(Plan.id == sub.plan_id)) if sub is not None else None
    )
    students, campuses = await get_school_usage_counts(session, tenant.school_id)
    available_plans = await list_plans(session, include_inactive=False)
    invoices = (
        await session.scalars(
            select(PlatformInvoice)
            .where(PlatformInvoice.school_id == tenant.school_id)
            .order_by(PlatformInvoice.created_at.desc())
        )
    ).all()
    payments = await list_platform_payments(session, school_id=tenant.school_id)
    requests = await list_change_requests(session, school_id=tenant.school_id)
    metrics = (
        await session.scalars(
            select(UsageMetric)
            .where(UsageMetric.school_id == tenant.school_id)
            .order_by(UsageMetric.metric_key.asc())
        )
    ).all()

    return SchoolSubscriptionResponse(
        school_id=tenant.school_id,
        school_name=school.name if school else None,
        subscription_id=sub.id if sub else None,
        plan_code=entitlements.plan_code,
        plan_name=plan.name if plan else "Unassigned",
        subscription_status=entitlements.subscription_status,
        billing_cycle=sub.billing_cycle if sub else "monthly",
        trial_ends_on=sub.trial_ends_on if sub else None,
        current_period_start=sub.current_period_start if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        grace_period_ends_on=sub.grace_period_ends_on if sub else None,
        student_count=students,
        max_students=entitlements.max_students,
        campus_count=campuses,
        max_campuses=entitlements.max_campuses,
        plan_modules=sorted(entitlements.plan_modules),
        enabled_modules=sorted(entitlements.enabled_modules),
        disabled_by_school=sorted(entitlements.disabled_by_school),
        available_plans=available_plans,
        invoices=[invoice_to_summary(inv, school_name=school.name if school else None) for inv in invoices],
        payments=payments,
        pending_requests=requests,
        usage_metrics=[
            UsageMetricSummary(
                metric_key=m.metric_key,
                metric_value=m.metric_value,
                recorded_at=m.recorded_at,
            )
            for m in metrics
        ],
    )


@school_subscription_router.get(
    "/subscription/available-plans",
    response_model=list[PlanSummary],
    operation_id="listSchoolAvailablePlans",
)
async def list_school_available_plans(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[PlanSummary]:
    session, tenant = tenant_db
    if not (await _is_school_owner(session, tenant) or await has_permission(session, tenant, "roles.read")):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Owner access required")
    return await list_plans(session, include_inactive=False)


@school_subscription_router.post(
    "/subscription/requests",
    response_model=SubscriptionChangeRequestSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSchoolSubscriptionRequest",
)
async def create_school_subscription_request(
    body: SubscriptionChangeRequestCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SubscriptionChangeRequestSummary:
    session, tenant = tenant_db
    if not await _is_school_owner(session, tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the school owner can request subscription changes",
        )
    return await create_change_request(
        session,
        school_id=tenant.school_id,
        requested_by_user_id=tenant.user_id,
        body=body,
    )


@school_subscription_router.post(
    "/subscription/requests/{request_id}/cancel",
    response_model=SubscriptionChangeRequestSummary,
    operation_id="cancelSchoolSubscriptionRequest",
)
async def cancel_school_subscription_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SubscriptionChangeRequestSummary:
    session, tenant = tenant_db
    if not await _is_school_owner(session, tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the school owner can cancel subscription requests",
        )
    return await cancel_owner_request(
        session,
        school_id=tenant.school_id,
        request_id=request_id,
        actor_user_id=tenant.user_id,
    )


@school_subscription_router.post(
    "/subscription/requests/{request_id}/respond",
    response_model=SubscriptionChangeRequestSummary,
    operation_id="respondSchoolSubscriptionRequest",
)
async def respond_school_subscription_request(
    request_id: uuid.UUID,
    body: SubscriptionChangeRequestOwnerResponse,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SubscriptionChangeRequestSummary:
    session, tenant = tenant_db
    if not await _is_school_owner(session, tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the school owner can respond to subscription requests",
        )
    return await submit_owner_info_response(
        session,
        school_id=tenant.school_id,
        request_id=request_id,
        actor_user_id=tenant.user_id,
        owner_response=body.owner_response,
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


# =====================================================================
# Outbox Dead-Letter (Preserved)
# =====================================================================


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
