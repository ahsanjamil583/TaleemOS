"""Authoritative Subscription & Platform Billing lifecycle service (Phases 1–4).

All subscription mutations go through this module:
- Transactional row locking (`FOR UPDATE`)
- Optimistic concurrency (`expected_version`)
- Idempotency receipts (`platform_command_receipts` + advisory lock)
- Permanent `SubscriptionChange` history + `AuditEvent`
- Strict separation from school finance (never touches cashbook/fee tables)
"""

from __future__ import annotations

import calendar
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import CORE_REQUIRED_MODULES, get_expiry_policy
from app.core.idempotency import compute_request_hash
from app.core.tenancy import set_transaction_school_context
from app.modules.platform.models import (
    Plan,
    PlatformCommandReceipt,
    PlatformInvoice,
    PlatformPayment,
    PlatformSetting,
    ScheduledSubscriptionChange,
    SchoolModule,
    Subscription,
    SubscriptionChange,
    SubscriptionChangeRequest,
    SubscriptionReminder,
)
from app.modules.platform.plans_service import plan_to_summary
from app.modules.platform.schemas import (
    ActivateSubscriptionRequest,
    CancelSubscriptionRequest,
    ChangePlanRequest,
    ExtendTrialRequest,
    PlanComparisonResponse,
    PlatformAnalyticsSummary,
    PlatformInvoiceSummary,
    PlatformPaymentCreateRequest,
    PlatformPaymentReverseRequest,
    PlatformPaymentSummary,
    PlatformSchoolSummary,
    PlatformSubscriptionDashboardSummary,
    PlatformSubscriptionsPage,
    RenewSubscriptionRequest,
    ResumeSubscriptionRequest,
    ScheduledChangeSummary,
    SubscriptionChangeHistoryPage,
    SubscriptionChangeSummary,
    SuspendSubscriptionRequest,
)
from app.modules.students.models import Student
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, School, User

CYCLE_MONTHS: dict[str, int] = {
    "monthly": 1,
    "quarterly": 3,
    "half_yearly": 6,
    "yearly": 12,
}

PENDING_REQUEST_STATUSES: frozenset[str] = frozenset(
    {"submitted", "under_review", "awaiting_payment", "awaiting_information", "approved", "scheduled"}
)


def add_months(start: date, months: int) -> date:
    """Add calendar months safely, clamping day to month length (handles month-end & leap years)."""
    total_months = start.month - 1 + months
    year = start.year + total_months // 12
    month = total_months % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(start.day, last_day))


def compute_cycle_amount(plan: Plan, billing_cycle: str) -> int:
    if billing_cycle == "yearly" and plan.annual_price_paisa is not None:
        return int(plan.annual_price_paisa)
    months = CYCLE_MONTHS.get(billing_cycle, 1)
    return int(plan.monthly_price_paisa) * months


def _gen_invoice_number(today: date) -> str:
    return f"SAAS-{today.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"


def _gen_payment_reference(today: date) -> str:
    return f"SPAY-{today.strftime('%Y%m')}-{secrets.token_hex(3).upper()}"


async def check_platform_idempotency(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    payload: Any,
) -> tuple[str | None, PlatformCommandReceipt | None]:
    if not idempotency_key or not idempotency_key.strip():
        return None, None
    key = idempotency_key.strip()[:128]
    lock_key = f"platform:{actor_user_id}:{operation}:{key}"
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": lock_key},
    )
    req_hash = compute_request_hash(payload)
    existing = await db.scalar(
        select(PlatformCommandReceipt).where(
            PlatformCommandReceipt.actor_user_id == actor_user_id,
            PlatformCommandReceipt.operation == operation,
            PlatformCommandReceipt.idempotency_key == key,
        )
    )
    if existing is not None:
        if existing.request_hash != req_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency-Key reused with altered request payload",
            )
        return req_hash, existing
    return req_hash, None


async def store_platform_idempotency(
    db: AsyncSession,
    *,
    actor_user_id: uuid.UUID,
    operation: str,
    idempotency_key: str | None,
    request_hash: str | None,
    response_status: int,
    response_body: dict[str, Any],
) -> None:
    if not idempotency_key or not idempotency_key.strip() or not request_hash:
        return
    db.add(
        PlatformCommandReceipt(
            actor_user_id=actor_user_id,
            operation=operation,
            idempotency_key=idempotency_key.strip()[:128],
            request_hash=request_hash,
            response_status=response_status,
            response_body=response_body,
        )
    )
    await db.flush()


async def _lock_subscription(
    db: AsyncSession,
    subscription_id: uuid.UUID,
    *,
    expected_version: int | None = None,
) -> tuple[Subscription, School, Plan]:
    sub = await db.scalar(
        select(Subscription).where(Subscription.id == subscription_id).with_for_update()
    )
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    if expected_version is not None and sub.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This subscription was modified by another request. Please refresh and try again.",
        )
    school = await db.get(School, sub.school_id)
    plan = await db.get(Plan, sub.plan_id)
    assert school is not None and plan is not None
    return sub, school, plan


async def get_school_usage_counts(db: AsyncSession, school_id: uuid.UUID) -> tuple[int, int]:
    """Return (active_students, campuses) inside school RLS context."""
    await set_transaction_school_context(db, school_id, use_runtime_role=False)
    student_count = int(
        await db.scalar(
            select(func.count(Student.id)).where(
                Student.school_id == school_id,
                Student.current_status.notin_(["withdrawn", "transferred", "graduated", "archived"]),
            )
        )
        or 0
    )
    campus_count = int(
        await db.scalar(select(func.count(Campus.id)).where(Campus.school_id == school_id)) or 0
    )
    return student_count, campus_count


async def _record_owner_notice(
    db: AsyncSession,
    *,
    school_id: uuid.UUID,
    title: str,
    body: str,
    actor_user_id: uuid.UUID | None,
) -> None:
    """Queue an in-app portal notice for active school owner(s) using existing messaging table."""
    try:
        from app.modules.messages.models import PortalNotice

        await set_transaction_school_context(db, school_id, use_runtime_role=False)
        owner_users = (
            await db.scalars(
                select(User.id)
                .join(Membership, Membership.user_id == User.id)
                .join(RoleGrant, RoleGrant.membership_id == Membership.id)
                .join(Role, Role.id == RoleGrant.role_id)
                .where(
                    Membership.school_id == school_id,
                    Membership.status == "active",
                    Role.code == "owner",
                )
            )
        ).all()
        for uid in set(owner_users):
            db.add(
                PortalNotice(
                    school_id=school_id,
                    user_id=uid,
                    title=title[:180],
                    body=body[:2000],
                    category="subscription",
                    created_by_user_id=actor_user_id,
                )
            )
        await db.flush()
    except Exception:
        # PortalNotice schema may vary across branches; never block subscription changes.
        pass


def _build_school_summary(
    school: School,
    sub: Subscription | None,
    plan: Plan | None,
    *,
    student_count: int = 0,
    campus_count: int = 0,
    outstanding_paisa: int = 0,
    owner_activation_pending: bool = False,
) -> PlatformSchoolSummary:
    return PlatformSchoolSummary(
        school_id=school.id,
        slug=school.slug,
        name=school.name,
        status=school.status,
        subscription_id=sub.id if sub else None,
        plan_id=plan.id if plan else None,
        plan_code=plan.code if plan else None,
        plan_name=plan.name if plan else None,
        subscription_status=sub.status if sub else None,
        subscription_version=sub.version if sub else 1,
        billing_cycle=sub.billing_cycle if sub else "monthly",
        trial_ends_on=sub.trial_ends_on if sub else None,
        current_period_start=sub.current_period_start if sub else None,
        current_period_end=sub.current_period_end if sub else None,
        grace_period_ends_on=sub.grace_period_ends_on if sub else None,
        student_count=student_count,
        max_students=plan.max_students if plan else 0,
        campus_count=campus_count,
        max_campuses=plan.max_campuses if plan else 0,
        outstanding_paisa=outstanding_paisa,
        owner_activation_pending=owner_activation_pending,
    )


def invoice_to_summary(
    inv: PlatformInvoice,
    *,
    school_name: str | None = None,
) -> PlatformInvoiceSummary:
    outstanding = max(0, int(inv.amount_paisa) - int(inv.paid_amount_paisa or 0))
    if inv.status in {"void", "cancelled"}:
        outstanding = 0
    return PlatformInvoiceSummary(
        id=inv.id,
        school_id=inv.school_id,
        school_name=school_name,
        subscription_id=inv.subscription_id,
        invoice_number=inv.invoice_number,
        invoice_type=inv.invoice_type or "subscription",
        plan_code_snapshot=inv.plan_code_snapshot,
        plan_name_snapshot=inv.plan_name_snapshot,
        original_amount_paisa=inv.original_amount_paisa,
        discount_paisa=inv.discount_paisa or 0,
        amount_paisa=inv.amount_paisa,
        paid_amount_paisa=inv.paid_amount_paisa or 0,
        outstanding_paisa=outstanding,
        currency=inv.currency,
        status=inv.status,
        billing_cycle=inv.billing_cycle,
        period_start=inv.period_start,
        period_end=inv.period_end,
        due_date=inv.due_date,
        notes=inv.notes,
        created_at=inv.created_at,
    )


async def list_subscriptions_dashboard(
    db: AsyncSession,
    *,
    q: str | None = None,
    plan_code: str | None = None,
    sub_status: str | None = None,
    expiring_within_days: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> PlatformSubscriptionsPage:
    today = date.today()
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

    outstanding_rows = (
        await db.execute(
            select(
                PlatformInvoice.school_id,
                func.coalesce(
                    func.sum(PlatformInvoice.amount_paisa - PlatformInvoice.paid_amount_paisa), 0
                ),
            )
            .where(PlatformInvoice.status.in_(["issued", "partially_paid", "overdue"]))
            .group_by(PlatformInvoice.school_id)
        )
    ).all()
    outstanding_by_school = {sid: max(0, int(total)) for sid, total in outstanding_rows}

    pending_requests = int(
        await db.scalar(
            select(func.count(SubscriptionChangeRequest.id)).where(
                SubscriptionChangeRequest.status.in_(PENDING_REQUEST_STATUSES)
            )
        )
        or 0
    )

    active_count = 0
    trial_count = 0
    expiring_7d_count = 0
    expired_count = 0
    suspended_count = 0
    cancelled_count = 0
    all_items: list[PlatformSchoolSummary] = []

    for school, sub, plan in rows:
        st = sub.status if sub else "unassigned"
        if st == "active":
            active_count += 1
        elif st == "trial":
            trial_count += 1
            if sub and sub.trial_ends_on:
                delta = (sub.trial_ends_on - today).days
                if 0 <= delta <= 7:
                    expiring_7d_count += 1
                elif delta < 0:
                    expired_count += 1
        elif st == "expired":
            expired_count += 1
        elif st == "suspended":
            suspended_count += 1
        elif st == "cancelled":
            cancelled_count += 1

        if q and q.strip():
            needle = q.strip().lower()
            if needle not in school.name.lower() and needle not in school.slug.lower():
                continue
        if plan_code and plan_code != "all":
            if not plan or plan.code != plan_code:
                continue
        if sub_status and sub_status != "all":
            if st != sub_status:
                continue
        if expiring_within_days is not None:
            exp = sub.trial_ends_on if (sub and sub.status == "trial") else (sub.current_period_end if sub else None)
            if not exp or (exp - today).days > expiring_within_days or (exp - today).days < 0:
                continue

        students, campuses = await get_school_usage_counts(db, school.id)
        all_items.append(
            _build_school_summary(
                school,
                sub,
                plan,
                student_count=students,
                campus_count=campuses,
                outstanding_paisa=outstanding_by_school.get(school.id, 0),
                owner_activation_pending=school.id in pending_owner_schools,
            )
        )

    total = len(all_items)
    start = max(0, (page - 1) * page_size)
    paged = all_items[start : start + page_size]

    summary = PlatformSubscriptionDashboardSummary(
        total_schools=len(rows),
        active_subscriptions=active_count,
        trial_schools=trial_count,
        trials_expiring_7d=expiring_7d_count,
        expired_subscriptions=expired_count,
        suspended_schools=suspended_count,
        cancelled_subscriptions=cancelled_count,
        pending_upgrade_requests=pending_requests,
        outstanding_saas_paisa=sum(outstanding_by_school.values()),
    )
    return PlatformSubscriptionsPage(
        summary=summary,
        items=paged,
        total=total,
        page=page,
        page_size=page_size,
    )


async def compare_plans_for_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    target_plan_code: str,
) -> PlanComparisonResponse:
    sub = await db.get(Subscription, subscription_id)
    if sub is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subscription not found")
    school = await db.get(School, sub.school_id)
    current_plan = await db.get(Plan, sub.plan_id)
    target_plan = await db.scalar(
        select(Plan).where(Plan.code == target_plan_code, Plan.is_active.is_(True))
    )
    if target_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target plan not found or archived")
    assert school is not None and current_plan is not None

    curr_mods = set(current_plan.included_modules or []) | CORE_REQUIRED_MODULES
    tgt_mods = set(target_plan.included_modules or []) | CORE_REQUIRED_MODULES
    added = sorted(tgt_mods - curr_mods)
    removed = sorted(curr_mods - tgt_mods)
    retained = sorted(curr_mods & tgt_mods)

    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    toggle_rows = (
        await db.execute(
            select(SchoolModule.module_key, SchoolModule.enabled).where(
                SchoolModule.school_id == school.id
            )
        )
    ).all()
    disabled_by_school = sorted({k for k, en in toggle_rows if not en and k != "core"})

    students, campuses = await get_school_usage_counts(db, school.id)
    student_ok = students <= target_plan.max_students
    campus_ok = campuses <= target_plan.max_campuses

    price_diff = target_plan.monthly_price_paisa - current_plan.monthly_price_paisa
    if price_diff > 0 or (len(added) > 0 and len(removed) == 0):
        direction = "upgrade"
    elif price_diff < 0 or (len(removed) > 0 and len(added) == 0):
        direction = "downgrade"
    else:
        direction = "lateral"

    blocking: list[str] = []
    warnings: list[str] = []
    if not student_ok:
        blocking.append(
            f"Current active students ({students}) exceed the {target_plan.name} limit ({target_plan.max_students})."
        )
    if not campus_ok:
        blocking.append(
            f"Current campuses ({campuses}) exceed the {target_plan.name} limit ({target_plan.max_campuses})."
        )
    if removed:
        warnings.append(
            f"Modules becoming unavailable: {', '.join(removed)}. Existing records will be preserved."
        )
    for mod in added:
        if mod in disabled_by_school:
            warnings.append(
                f"Module '{mod}' is included in {target_plan.name} but currently disabled in school settings."
            )

    default_mode = (
        "period_end"
        if (direction == "downgrade" and sub.status == "active" and sub.current_period_end is not None)
        else "immediate"
    )

    return PlanComparisonResponse(
        school_id=school.id,
        school_name=school.name,
        subscription_id=sub.id,
        current_status=sub.status,
        current_plan=plan_to_summary(current_plan),
        target_plan=plan_to_summary(target_plan),
        direction=direction,
        added_modules=added,
        removed_modules=removed,
        retained_modules=retained,
        school_disabled_modules=disabled_by_school,
        current_students=students,
        current_campuses=campuses,
        student_limit_ok=student_ok,
        campus_limit_ok=campus_ok,
        can_apply_immediately=len(blocking) == 0,
        default_effective_mode=default_mode,
        blocking_reasons=blocking,
        warnings=warnings,
        trial_ends_on=sub.trial_ends_on,
        current_period_end=sub.current_period_end,
        monthly_price_diff_paisa=price_diff,
    )


async def _record_change(
    db: AsyncSession,
    *,
    school_id: uuid.UUID,
    subscription_id: uuid.UUID,
    action_type: str,
    previous_plan: Plan | None,
    new_plan: Plan | None,
    previous_status: str | None,
    new_status: str | None,
    previous_trial_ends_on: date | None,
    new_trial_ends_on: date | None,
    previous_period_start: date | None,
    new_period_start: date | None,
    previous_period_end: date | None,
    new_period_end: date | None,
    effective_date: date,
    reason: str,
    operator_user_id: uuid.UUID | None,
    invoice_id: uuid.UUID | None = None,
    request_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> SubscriptionChange:
    entry = SubscriptionChange(
        school_id=school_id,
        subscription_id=subscription_id,
        action_type=action_type,
        previous_plan_id=previous_plan.id if previous_plan else None,
        new_plan_id=new_plan.id if new_plan else None,
        previous_plan_code=previous_plan.code if previous_plan else None,
        new_plan_code=new_plan.code if new_plan else None,
        previous_status=previous_status,
        new_status=new_status,
        previous_trial_ends_on=previous_trial_ends_on,
        new_trial_ends_on=new_trial_ends_on,
        previous_period_start=previous_period_start,
        new_period_start=new_period_start,
        previous_period_end=previous_period_end,
        new_period_end=new_period_end,
        effective_date=effective_date,
        reason=reason.strip(),
        operator_user_id=operator_user_id,
        invoice_id=invoice_id,
        request_id=request_id,
        metadata_json=metadata or {},
    )
    db.add(entry)
    await db.flush()
    return entry


async def change_subscription_plan(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: ChangePlanRequest,
    operator_user_id: uuid.UUID,
    request_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
) -> PlatformSchoolSummary:
    req_hash, receipt = await check_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"change_plan:{subscription_id}",
        idempotency_key=idempotency_key,
        payload=body,
    )
    if receipt is not None:
        return PlatformSchoolSummary.model_validate(receipt.response_body)

    sub, school, current_plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    target_plan = await db.scalar(
        select(Plan).where(Plan.code == body.target_plan_code, Plan.is_active.is_(True))
    )
    if target_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target plan not found or archived")
    if target_plan.id == current_plan.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Target plan is already the current plan",
        )
    if sub.status in {"cancelled"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot change plan on a cancelled subscription",
        )

    students, campuses = await get_school_usage_counts(db, school.id)
    if students > target_plan.max_students:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot switch to {target_plan.name}: {students} active students exceed limit ({target_plan.max_students}).",
        )
    if campuses > target_plan.max_campuses:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot switch to {target_plan.name}: {campuses} campuses exceed limit ({target_plan.max_campuses}).",
        )

    today = date.today()
    prev_status = sub.status
    prev_trial = sub.trial_ends_on
    prev_pstart = sub.current_period_start
    prev_pend = sub.current_period_end

    is_upgrade = target_plan.monthly_price_paisa >= current_plan.monthly_price_paisa
    action_type = "upgrade" if is_upgrade else "downgrade"

    # Active paid downgrade defaults to scheduled at period end if requested or enforced.
    if body.effective_mode == "period_end":
        eff_date = body.effective_date or sub.current_period_end or sub.trial_ends_on or today
        sched = ScheduledSubscriptionChange(
            school_id=school.id,
            subscription_id=sub.id,
            change_type=action_type,
            target_plan_id=target_plan.id,
            effective_date=eff_date,
            reason=body.reason.strip(),
            keep_current_status=body.keep_current_status,
            target_status=body.target_status,
            billing_method=body.billing_method,
            expected_subscription_version=sub.version,
            status="pending",
            created_by_user_id=operator_user_id,
            request_id=request_id,
        )
        db.add(sched)
        await db.flush()
        await _record_change(
            db,
            school_id=school.id,
            subscription_id=sub.id,
            action_type="scheduled_change",
            previous_plan=current_plan,
            new_plan=target_plan,
            previous_status=prev_status,
            new_status=prev_status,
            previous_trial_ends_on=prev_trial,
            new_trial_ends_on=prev_trial,
            previous_period_start=prev_pstart,
            new_period_start=prev_pstart,
            previous_period_end=prev_pend,
            new_period_end=prev_pend,
            effective_date=eff_date,
            reason=body.reason,
            operator_user_id=operator_user_id,
            request_id=request_id,
            metadata={"scheduled_change_id": str(sched.id), "direction": action_type},
        )
        await set_transaction_school_context(db, school.id, use_runtime_role=False)
        await record_audit_event(
            db,
            school_id=school.id,
            actor_user_id=operator_user_id,
            actor_context="platform_operator",
            action=f"subscription.{action_type}_scheduled",
            target_type="subscription",
            target_id=str(sub.id),
            metadata={"from": current_plan.code, "to": target_plan.code, "effective_date": str(eff_date)},
        )
        await _record_owner_notice(
            db,
            school_id=school.id,
            title=f"Plan change scheduled: {target_plan.name}",
            body=f"Your subscription will switch from {current_plan.name} to {target_plan.name} on {eff_date.isoformat()}.",
            actor_user_id=operator_user_id,
        )
        result = _build_school_summary(school, sub, current_plan, student_count=students, campus_count=campuses)
        await store_platform_idempotency(
            db,
            actor_user_id=operator_user_id,
            operation=f"change_plan:{subscription_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=200,
            response_body=result.model_dump(mode="json"),
        )
        return result

    # Immediate change supersedes any older pending scheduled plan changes.
    obsolete_scheds = (
        await db.scalars(
            select(ScheduledSubscriptionChange).where(
                ScheduledSubscriptionChange.subscription_id == sub.id,
                ScheduledSubscriptionChange.status == "pending",
                ScheduledSubscriptionChange.change_type.in_(["upgrade", "downgrade"]),
            )
        )
    ).all()
    for obs in obsolete_scheds:
        obs.status = "cancelled"
        obs.last_error = "Superseded by immediate plan change"

    sub.plan_id = target_plan.id
    if not body.keep_current_status and body.target_status is not None:
        sub.status = body.target_status
        if sub.status == "active":
            school.status = "active"
            if sub.current_period_start is None:
                sub.current_period_start = today
            if sub.current_period_end is None:
                sub.current_period_end = add_months(today, CYCLE_MONTHS.get(sub.billing_cycle, 1))
        elif sub.status == "trial":
            school.status = "active"
    # Preserves existing trial_ends_on when keeping trial status!
    sub.version = (sub.version or 1) + 1
    await db.flush()

    created_invoice: PlatformInvoice | None = None
    if body.billing_method == "full_invoice":
        amt = compute_cycle_amount(target_plan, sub.billing_cycle)
        if amt > 0:
            p_start = today
            p_end = sub.current_period_end or add_months(today, CYCLE_MONTHS.get(sub.billing_cycle, 1))
            created_invoice = PlatformInvoice(
                subscription_id=sub.id,
                school_id=school.id,
                invoice_number=_gen_invoice_number(today),
                invoice_type=action_type,
                plan_code_snapshot=target_plan.code,
                plan_name_snapshot=target_plan.name,
                original_amount_paisa=amt,
                discount_paisa=0,
                amount_paisa=amt,
                paid_amount_paisa=0,
                currency="PKR",
                status="issued",
                billing_cycle=sub.billing_cycle,
                period_start=p_start,
                period_end=p_end,
                due_date=today + timedelta(days=7),
                notes=body.reason.strip(),
                idempotency_key=idempotency_key,
            )
            db.add(created_invoice)
            await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type=action_type,
        previous_plan=current_plan,
        new_plan=target_plan,
        previous_status=prev_status,
        new_status=sub.status,
        previous_trial_ends_on=prev_trial,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=prev_pstart,
        new_period_start=sub.current_period_start,
        previous_period_end=prev_pend,
        new_period_end=sub.current_period_end,
        effective_date=body.effective_date or today,
        reason=body.reason,
        operator_user_id=operator_user_id,
        invoice_id=created_invoice.id if created_invoice else None,
        request_id=request_id,
        metadata={"billing_method": body.billing_method, "keep_current_status": body.keep_current_status},
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action=f"subscription.{action_type}",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={
            "from_plan": current_plan.code,
            "to_plan": target_plan.code,
            "status": sub.status,
            "trial_ends_on": str(sub.trial_ends_on) if sub.trial_ends_on else None,
            "billing_method": body.billing_method,
            "invoice_id": str(created_invoice.id) if created_invoice else None,
        },
    )
    await _record_owner_notice(
        db,
        school_id=school.id,
        title=f"Subscription plan updated to {target_plan.name}",
        body=f"Your plan was changed from {current_plan.name} to {target_plan.name}. Status: {sub.status}.",
        actor_user_id=operator_user_id,
    )

    result = _build_school_summary(school, sub, target_plan, student_count=students, campus_count=campuses)
    await store_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"change_plan:{subscription_id}",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=200,
        response_body=result.model_dump(mode="json"),
    )
    return result


async def extend_trial(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: ExtendTrialRequest,
    operator_user_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> PlatformSchoolSummary:
    req_hash, receipt = await check_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"extend_trial:{subscription_id}",
        idempotency_key=idempotency_key,
        payload=body,
    )
    if receipt is not None:
        return PlatformSchoolSummary.model_validate(receipt.response_body)

    sub, school, plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status in {"cancelled", "suspended"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot extend trial on a {sub.status} subscription",
        )
    if sub.status != "trial" and not (sub.status == "expired" and body.allow_expired_reactivation):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only trial subscriptions can be extended (current status: {sub.status})",
        )

    today = date.today()
    prev_trial = sub.trial_ends_on
    prev_status = sub.status
    base_date = max(prev_trial or today, today)

    if body.new_trial_ends_on is not None:
        new_expiry = body.new_trial_ends_on
    elif body.extension_days is not None:
        new_expiry = base_date + timedelta(days=body.extension_days)
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide either extension_days or new_trial_ends_on",
        )

    if new_expiry <= today:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New trial expiry date must be in the future",
        )
    if prev_trial is not None and new_expiry <= prev_trial:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="New trial expiry date must be later than the current trial expiry date",
        )

    sub.trial_ends_on = new_expiry
    if sub.status == "expired" and body.allow_expired_reactivation:
        sub.status = "trial"
        school.status = "active"
    sub.version = (sub.version or 1) + 1
    await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="trial_extension",
        previous_plan=plan,
        new_plan=plan,
        previous_status=prev_status,
        new_status=sub.status,
        previous_trial_ends_on=prev_trial,
        new_trial_ends_on=new_expiry,
        previous_period_start=sub.current_period_start,
        new_period_start=sub.current_period_start,
        previous_period_end=sub.current_period_end,
        new_period_end=sub.current_period_end,
        effective_date=today,
        reason=body.reason,
        operator_user_id=operator_user_id,
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.trial_extended",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"previous": str(prev_trial), "new": str(new_expiry), "reason": body.reason.strip()},
    )
    await _record_owner_notice(
        db,
        school_id=school.id,
        title="Trial extended",
        body=f"Your {plan.name} trial has been extended to {new_expiry.isoformat()}.",
        actor_user_id=operator_user_id,
    )

    students, campuses = await get_school_usage_counts(db, school.id)
    result = _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)
    await store_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"extend_trial:{subscription_id}",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=200,
        response_body=result.model_dump(mode="json"),
    )
    return result


async def activate_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: ActivateSubscriptionRequest,
    operator_user_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> PlatformSchoolSummary:
    req_hash, receipt = await check_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"activate:{subscription_id}",
        idempotency_key=idempotency_key,
        payload=body,
    )
    if receipt is not None:
        return PlatformSchoolSummary.model_validate(receipt.response_body)

    sub, school, current_plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status == "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subscription is already active. Use Renew Subscription for the next billing period.",
        )

    plan = current_plan
    if body.plan_code is not None and body.plan_code != current_plan.code:
        found = await db.scalar(
            select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True))
        )
        if found is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan not found or archived")
        plan = found

    today = date.today()
    p_start = body.period_start or today
    months = CYCLE_MONTHS.get(body.billing_cycle, 1)
    p_end = body.period_end or add_months(p_start, months)
    if p_end <= p_start:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Period end date must be after period start date",
        )

    orig_amt = body.amount_paisa if body.amount_paisa is not None else compute_cycle_amount(plan, body.billing_cycle)
    if body.discount_paisa > orig_amt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Discount cannot exceed the subscription amount",
        )
    final_amt = orig_amt - body.discount_paisa

    prev_status = sub.status
    prev_trial = sub.trial_ends_on
    prev_pstart = sub.current_period_start
    prev_pend = sub.current_period_end

    sub.plan_id = plan.id
    sub.status = "active"
    sub.billing_cycle = body.billing_cycle
    sub.current_period_start = p_start
    sub.current_period_end = p_end
    sub.grace_period_ends_on = None
    sub.suspended_at = None
    sub.suspension_reason = None
    sub.version = (sub.version or 1) + 1
    school.status = "active"
    await db.flush()

    created_invoice: PlatformInvoice | None = None
    if body.generate_invoice and final_amt >= 0:
        # Guard against duplicate activation invoice for the exact same period.
        existing_inv = await db.scalar(
            select(PlatformInvoice).where(
                PlatformInvoice.subscription_id == sub.id,
                PlatformInvoice.invoice_type == "activation",
                PlatformInvoice.period_start == p_start,
                PlatformInvoice.period_end == p_end,
                PlatformInvoice.status != "void",
            )
        )
        if existing_inv is not None:
            created_invoice = existing_inv
        else:
            created_invoice = PlatformInvoice(
                subscription_id=sub.id,
                school_id=school.id,
                invoice_number=_gen_invoice_number(today),
                invoice_type="activation",
                plan_code_snapshot=plan.code,
                plan_name_snapshot=plan.name,
                original_amount_paisa=orig_amt,
                discount_paisa=body.discount_paisa,
                amount_paisa=final_amt,
                paid_amount_paisa=0,
                currency="PKR",
                status="issued",
                billing_cycle=body.billing_cycle,
                period_start=p_start,
                period_end=p_end,
                due_date=p_start + timedelta(days=7),
                notes=body.remarks,
                idempotency_key=idempotency_key,
            )
            db.add(created_invoice)
            await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="activation",
        previous_plan=current_plan,
        new_plan=plan,
        previous_status=prev_status,
        new_status="active",
        previous_trial_ends_on=prev_trial,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=prev_pstart,
        new_period_start=p_start,
        previous_period_end=prev_pend,
        new_period_end=p_end,
        effective_date=p_start,
        reason=body.reason,
        operator_user_id=operator_user_id,
        invoice_id=created_invoice.id if created_invoice else None,
        metadata={"billing_cycle": body.billing_cycle, "discount_paisa": body.discount_paisa},
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.activated",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"plan_code": plan.code, "invoice_id": str(created_invoice.id) if created_invoice else None},
    )
    await _record_owner_notice(
        db,
        school_id=school.id,
        title="Subscription activated",
        body=f"Your {plan.name} subscription is now active until {p_end.isoformat()}.",
        actor_user_id=operator_user_id,
    )

    students, campuses = await get_school_usage_counts(db, school.id)
    result = _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)
    await store_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"activate:{subscription_id}",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=200,
        response_body=result.model_dump(mode="json"),
    )
    return result


async def renew_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: RenewSubscriptionRequest,
    operator_user_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> PlatformSchoolSummary:
    req_hash, receipt = await check_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"renew:{subscription_id}",
        idempotency_key=idempotency_key,
        payload=body,
    )
    if receipt is not None:
        return PlatformSchoolSummary.model_validate(receipt.response_body)

    sub, school, plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status not in {"active", "expired"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only active or expired subscriptions can be renewed (current status: {sub.status})",
        )

    today = date.today()
    prev_status = sub.status
    prev_pstart = sub.current_period_start
    prev_pend = sub.current_period_end

    # Gap-free renewal: if renewing early (period still active), start next day after current_period_end.
    p_start = (prev_pend + timedelta(days=1)) if (prev_pend and prev_pend >= today) else today
    months = CYCLE_MONTHS.get(body.billing_cycle, 1)
    p_end = add_months(p_start, months) - timedelta(days=1)

    orig_amt = compute_cycle_amount(plan, body.billing_cycle)
    if body.discount_paisa > orig_amt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Discount cannot exceed the renewal amount",
        )
    final_amt = orig_amt - body.discount_paisa

    sub.status = "active"
    sub.billing_cycle = body.billing_cycle
    sub.current_period_start = p_start
    sub.current_period_end = p_end
    sub.grace_period_ends_on = None
    sub.version = (sub.version or 1) + 1
    school.status = "active"
    # Renewing explicitly supersedes any pending scheduled cancellation.
    pending_cancels = (
        await db.scalars(
            select(ScheduledSubscriptionChange).where(
                ScheduledSubscriptionChange.subscription_id == sub.id,
                ScheduledSubscriptionChange.status == "pending",
                ScheduledSubscriptionChange.change_type == "cancel",
            )
        )
    ).all()
    for pc in pending_cancels:
        pc.status = "cancelled"
        pc.last_error = "Superseded by subscription renewal"
    await db.flush()

    created_invoice: PlatformInvoice | None = None
    if body.generate_invoice:
        existing_inv = await db.scalar(
            select(PlatformInvoice).where(
                PlatformInvoice.subscription_id == sub.id,
                PlatformInvoice.invoice_type == "renewal",
                PlatformInvoice.period_start == p_start,
                PlatformInvoice.period_end == p_end,
                PlatformInvoice.status != "void",
            )
        )
        if existing_inv is not None:
            created_invoice = existing_inv
        else:
            created_invoice = PlatformInvoice(
                subscription_id=sub.id,
                school_id=school.id,
                invoice_number=_gen_invoice_number(today),
                invoice_type="renewal",
                plan_code_snapshot=plan.code,
                plan_name_snapshot=plan.name,
                original_amount_paisa=orig_amt,
                discount_paisa=body.discount_paisa,
                amount_paisa=final_amt,
                paid_amount_paisa=0,
                currency="PKR",
                status="issued",
                billing_cycle=body.billing_cycle,
                period_start=p_start,
                period_end=p_end,
                due_date=p_start + timedelta(days=7),
                notes=body.remarks,
                idempotency_key=idempotency_key,
            )
            db.add(created_invoice)
            await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="renewal",
        previous_plan=plan,
        new_plan=plan,
        previous_status=prev_status,
        new_status="active",
        previous_trial_ends_on=sub.trial_ends_on,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=prev_pstart,
        new_period_start=p_start,
        previous_period_end=prev_pend,
        new_period_end=p_end,
        effective_date=p_start,
        reason=body.reason,
        operator_user_id=operator_user_id,
        invoice_id=created_invoice.id if created_invoice else None,
        metadata={"billing_cycle": body.billing_cycle, "discount_paisa": body.discount_paisa},
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.renewed",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"period_start": str(p_start), "period_end": str(p_end)},
    )
    await _record_owner_notice(
        db,
        school_id=school.id,
        title="Subscription renewed",
        body=f"Your {plan.name} subscription has been renewed for {p_start.isoformat()} to {p_end.isoformat()}.",
        actor_user_id=operator_user_id,
    )

    students, campuses = await get_school_usage_counts(db, school.id)
    result = _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)
    await store_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"renew:{subscription_id}",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=200,
        response_body=result.model_dump(mode="json"),
    )
    return result


async def suspend_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: SuspendSubscriptionRequest,
    operator_user_id: uuid.UUID,
) -> PlatformSchoolSummary:
    sub, school, plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status == "suspended":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription is already suspended")
    if sub.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot suspend a cancelled subscription")

    today = date.today()
    prev_status = sub.status
    sub.previous_status = prev_status
    sub.status = "suspended"
    sub.suspended_at = datetime.now(timezone.utc)
    sub.suspension_reason = f"[{body.reason_category}] {body.reason.strip()}"
    sub.version = (sub.version or 1) + 1
    school.status = "suspended"
    await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="suspension",
        previous_plan=plan,
        new_plan=plan,
        previous_status=prev_status,
        new_status="suspended",
        previous_trial_ends_on=sub.trial_ends_on,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=sub.current_period_start,
        new_period_start=sub.current_period_start,
        previous_period_end=sub.current_period_end,
        new_period_end=sub.current_period_end,
        effective_date=body.effective_date or today,
        reason=sub.suspension_reason,
        operator_user_id=operator_user_id,
        metadata={"reason_category": body.reason_category},
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.suspended",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"reason": sub.suspension_reason},
    )
    if body.notify_owner:
        await _record_owner_notice(
            db,
            school_id=school.id,
            title="Subscription suspended",
            body=f"Your school subscription has been suspended. Reason: {body.reason.strip()}",
            actor_user_id=operator_user_id,
        )

    students, campuses = await get_school_usage_counts(db, school.id)
    return _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)


async def resume_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: ResumeSubscriptionRequest,
    operator_user_id: uuid.UUID,
) -> PlatformSchoolSummary:
    sub, school, plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status != "suspended":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only suspended subscriptions can be resumed (current status: {sub.status})",
        )

    today = date.today()
    restored = sub.previous_status or "active"
    # Never silently resurrect expired access as active/trial without explicit renewal/extension.
    if restored == "trial" and sub.trial_ends_on is not None and sub.trial_ends_on < today:
        restored = "expired"
    elif restored == "active" and sub.current_period_end is not None and sub.current_period_end < today:
        restored = "expired"

    sub.status = restored
    sub.previous_status = None
    sub.suspended_at = None
    sub.suspension_reason = None
    sub.version = (sub.version or 1) + 1
    school.status = "active" if restored in {"active", "trial"} else school.status
    await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="resumption",
        previous_plan=plan,
        new_plan=plan,
        previous_status="suspended",
        new_status=restored,
        previous_trial_ends_on=sub.trial_ends_on,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=sub.current_period_start,
        new_period_start=sub.current_period_start,
        previous_period_end=sub.current_period_end,
        new_period_end=sub.current_period_end,
        effective_date=today,
        reason=body.reason,
        operator_user_id=operator_user_id,
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.resumed",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"restored_status": restored},
    )
    if body.notify_owner:
        await _record_owner_notice(
            db,
            school_id=school.id,
            title="Subscription resumed",
            body=f"Your school subscription has been resumed with status: {restored}.",
            actor_user_id=operator_user_id,
        )

    students, campuses = await get_school_usage_counts(db, school.id)
    return _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)


async def cancel_subscription(
    db: AsyncSession,
    *,
    subscription_id: uuid.UUID,
    body: CancelSubscriptionRequest,
    operator_user_id: uuid.UUID,
) -> PlatformSchoolSummary:
    sub, school, plan = await _lock_subscription(
        db, subscription_id, expected_version=body.expected_version
    )
    if sub.status == "cancelled":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Subscription is already cancelled")

    today = date.today()
    prev_status = sub.status
    if body.effective_mode == "period_end":
        eff_date = body.effective_date or sub.current_period_end or sub.trial_ends_on or today
        sched = ScheduledSubscriptionChange(
            school_id=school.id,
            subscription_id=sub.id,
            change_type="cancel",
            effective_date=eff_date,
            reason=body.reason.strip(),
            expected_subscription_version=sub.version,
            status="pending",
            created_by_user_id=operator_user_id,
        )
        db.add(sched)
        await db.flush()
        await _record_change(
            db,
            school_id=school.id,
            subscription_id=sub.id,
            action_type="scheduled_change",
            previous_plan=plan,
            new_plan=plan,
            previous_status=prev_status,
            new_status=prev_status,
            previous_trial_ends_on=sub.trial_ends_on,
            new_trial_ends_on=sub.trial_ends_on,
            previous_period_start=sub.current_period_start,
            new_period_start=sub.current_period_start,
            previous_period_end=sub.current_period_end,
            new_period_end=sub.current_period_end,
            effective_date=eff_date,
            reason=body.reason,
            operator_user_id=operator_user_id,
            metadata={"scheduled_change_id": str(sched.id), "change_type": "cancel"},
        )
        students, campuses = await get_school_usage_counts(db, school.id)
        return _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)

    sub.status = "cancelled"
    sub.cancelled_at = datetime.now(timezone.utc)
    sub.cancellation_reason = body.reason.strip()
    sub.version = (sub.version or 1) + 1
    school.status = "suspended"

    # Cancel any pending scheduled changes and open requests.
    pending_scheds = (
        await db.scalars(
            select(ScheduledSubscriptionChange).where(
                ScheduledSubscriptionChange.subscription_id == sub.id,
                ScheduledSubscriptionChange.status == "pending",
            )
        )
    ).all()
    for sc in pending_scheds:
        sc.status = "cancelled"

    pending_reqs = (
        await db.scalars(
            select(SubscriptionChangeRequest).where(
                SubscriptionChangeRequest.subscription_id == sub.id,
                SubscriptionChangeRequest.status.in_(PENDING_REQUEST_STATUSES),
            )
        )
    ).all()
    for req in pending_reqs:
        req.status = "cancelled"
    await db.flush()

    await _record_change(
        db,
        school_id=school.id,
        subscription_id=sub.id,
        action_type="cancellation",
        previous_plan=plan,
        new_plan=plan,
        previous_status=prev_status,
        new_status="cancelled",
        previous_trial_ends_on=sub.trial_ends_on,
        new_trial_ends_on=sub.trial_ends_on,
        previous_period_start=sub.current_period_start,
        new_period_start=sub.current_period_start,
        previous_period_end=sub.current_period_end,
        new_period_end=sub.current_period_end,
        effective_date=today,
        reason=body.reason,
        operator_user_id=operator_user_id,
    )
    await set_transaction_school_context(db, school.id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=school.id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action="subscription.cancelled",
        target_type="subscription",
        target_id=str(sub.id),
        metadata={"reason": body.reason.strip()},
    )
    if body.notify_owner:
        await _record_owner_notice(
            db,
            school_id=school.id,
            title="Subscription cancelled",
            body=f"Your school subscription has been cancelled. All school data remains preserved. Reason: {body.reason.strip()}",
            actor_user_id=operator_user_id,
        )

    students, campuses = await get_school_usage_counts(db, school.id)
    return _build_school_summary(school, sub, plan, student_count=students, campus_count=campuses)


async def list_subscription_history(
    db: AsyncSession,
    *,
    school_id: uuid.UUID | None = None,
    action_type: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> SubscriptionChangeHistoryPage:
    stmt = (
        select(SubscriptionChange, School.name, User.full_name)
        .join(School, School.id == SubscriptionChange.school_id)
        .outerjoin(User, User.id == SubscriptionChange.operator_user_id)
    )
    count_stmt = select(func.count(SubscriptionChange.id))
    if school_id is not None:
        stmt = stmt.where(SubscriptionChange.school_id == school_id)
        count_stmt = count_stmt.where(SubscriptionChange.school_id == school_id)
    if action_type and action_type != "all":
        stmt = stmt.where(SubscriptionChange.action_type == action_type)
        count_stmt = count_stmt.where(SubscriptionChange.action_type == action_type)

    total = int(await db.scalar(count_stmt) or 0)
    rows = (
        await db.execute(
            stmt.order_by(SubscriptionChange.created_at.desc())
            .offset(max(0, (page - 1) * page_size))
            .limit(page_size)
        )
    ).all()

    return SubscriptionChangeHistoryPage(
        items=[
            SubscriptionChangeSummary(
                id=ch.id,
                school_id=ch.school_id,
                school_name=sname,
                subscription_id=ch.subscription_id,
                action_type=ch.action_type,
                previous_plan_code=ch.previous_plan_code,
                new_plan_code=ch.new_plan_code,
                previous_status=ch.previous_status,
                new_status=ch.new_status,
                previous_trial_ends_on=ch.previous_trial_ends_on,
                new_trial_ends_on=ch.new_trial_ends_on,
                previous_period_start=ch.previous_period_start,
                new_period_start=ch.new_period_start,
                previous_period_end=ch.previous_period_end,
                new_period_end=ch.new_period_end,
                effective_date=ch.effective_date,
                reason=ch.reason,
                operator_user_id=ch.operator_user_id,
                operator_name=oname,
                invoice_id=ch.invoice_id,
                request_id=ch.request_id,
                metadata_json=ch.metadata_json or {},
                created_at=ch.created_at,
            )
            for ch, sname, oname in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


async def list_scheduled_changes(
    db: AsyncSession,
    *,
    school_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[ScheduledChangeSummary]:
    stmt = (
        select(ScheduledSubscriptionChange, Plan.code)
        .outerjoin(Plan, Plan.id == ScheduledSubscriptionChange.target_plan_id)
        .order_by(ScheduledSubscriptionChange.effective_date.asc())
    )
    if school_id is not None:
        stmt = stmt.where(ScheduledSubscriptionChange.school_id == school_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(ScheduledSubscriptionChange.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [
        ScheduledChangeSummary(
            id=sc.id,
            school_id=sc.school_id,
            subscription_id=sc.subscription_id,
            change_type=sc.change_type,
            target_plan_code=pcode,
            effective_date=sc.effective_date,
            reason=sc.reason,
            status=sc.status,
            attempts=sc.attempts,
            last_error=sc.last_error,
            applied_at=sc.applied_at,
            created_at=sc.created_at,
        )
        for sc, pcode in rows
    ]


async def cancel_scheduled_change(
    db: AsyncSession,
    *,
    change_id: uuid.UUID,
    operator_user_id: uuid.UUID,
) -> ScheduledChangeSummary:
    sc = await db.scalar(
        select(ScheduledSubscriptionChange)
        .where(ScheduledSubscriptionChange.id == change_id)
        .with_for_update()
    )
    if sc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scheduled change not found")
    if sc.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Only pending scheduled changes can be cancelled (current: {sc.status})",
        )
    sc.status = "cancelled"
    await db.flush()
    sub = await db.get(Subscription, sc.subscription_id)
    plan = await db.get(Plan, sub.plan_id) if sub else None
    await _record_change(
        db,
        school_id=sc.school_id,
        subscription_id=sc.subscription_id,
        action_type="scheduled_change_cancelled",
        previous_plan=plan,
        new_plan=plan,
        previous_status=sub.status if sub else None,
        new_status=sub.status if sub else None,
        previous_trial_ends_on=sub.trial_ends_on if sub else None,
        new_trial_ends_on=sub.trial_ends_on if sub else None,
        previous_period_start=sub.current_period_start if sub else None,
        new_period_start=sub.current_period_start if sub else None,
        previous_period_end=sub.current_period_end if sub else None,
        new_period_end=sub.current_period_end if sub else None,
        effective_date=sc.effective_date,
        reason="Scheduled change cancelled by platform operator",
        operator_user_id=operator_user_id,
        metadata={"scheduled_change_id": str(sc.id)},
    )
    return ScheduledChangeSummary(
        id=sc.id,
        school_id=sc.school_id,
        subscription_id=sc.subscription_id,
        change_type=sc.change_type,
        target_plan_code=None,
        effective_date=sc.effective_date,
        reason=sc.reason,
        status=sc.status,
        attempts=sc.attempts,
        last_error=sc.last_error,
        applied_at=sc.applied_at,
        created_at=sc.created_at,
    )


async def list_platform_invoices(
    db: AsyncSession,
    *,
    school_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[PlatformInvoiceSummary]:
    stmt = (
        select(PlatformInvoice, School.name)
        .join(School, School.id == PlatformInvoice.school_id)
        .order_by(PlatformInvoice.created_at.desc())
    )
    if school_id is not None:
        stmt = stmt.where(PlatformInvoice.school_id == school_id)
    if status_filter == "outstanding":
        stmt = stmt.where(PlatformInvoice.status.in_(["issued", "partially_paid", "overdue"]))
    elif status_filter and status_filter != "all":
        stmt = stmt.where(PlatformInvoice.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [invoice_to_summary(inv, school_name=sname) for inv, sname in rows]


async def record_platform_payment(
    db: AsyncSession,
    *,
    body: PlatformPaymentCreateRequest,
    operator_user_id: uuid.UUID,
    idempotency_key: str | None = None,
) -> PlatformPaymentSummary:
    req_hash, receipt = await check_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"platform_payment:{body.invoice_id}",
        idempotency_key=idempotency_key,
        payload=body,
    )
    if receipt is not None:
        return PlatformPaymentSummary.model_validate(receipt.response_body)

    inv = await db.scalar(
        select(PlatformInvoice).where(PlatformInvoice.id == body.invoice_id).with_for_update()
    )
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invoice not found")
    if inv.status in {"void", "cancelled", "paid"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot record payment on invoice with status '{inv.status}'",
        )
    outstanding = int(inv.amount_paisa) - int(inv.paid_amount_paisa or 0)
    if body.amount_paisa > outstanding:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Payment amount ({body.amount_paisa}) exceeds outstanding balance ({outstanding})",
        )

    today = date.today()
    pay_ref = (body.payment_reference or "").strip() or _gen_payment_reference(today)
    dup_ref = await db.scalar(
        select(PlatformPayment.id).where(PlatformPayment.payment_reference == pay_ref)
    )
    if dup_ref is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Payment reference '{pay_ref}' already exists",
        )

    payment = PlatformPayment(
        invoice_id=inv.id,
        school_id=inv.school_id,
        subscription_id=inv.subscription_id,
        payment_reference=pay_ref,
        amount_paisa=body.amount_paisa,
        payment_date=body.payment_date or today,
        payment_method=body.payment_method,
        recorded_by_user_id=operator_user_id,
        remarks=body.remarks,
        is_reversal=False,
        idempotency_key=idempotency_key,
    )
    db.add(payment)
    inv.paid_amount_paisa = int(inv.paid_amount_paisa or 0) + body.amount_paisa
    inv.status = "paid" if inv.paid_amount_paisa >= inv.amount_paisa else "partially_paid"
    await db.flush()

    school = await db.get(School, inv.school_id)
    result = PlatformPaymentSummary(
        id=payment.id,
        invoice_id=inv.id,
        invoice_number=inv.invoice_number,
        school_id=inv.school_id,
        school_name=school.name if school else None,
        payment_reference=payment.payment_reference,
        amount_paisa=payment.amount_paisa,
        payment_date=payment.payment_date,
        payment_method=payment.payment_method,
        recorded_by_user_id=payment.recorded_by_user_id,
        remarks=payment.remarks,
        is_reversal=False,
        reversed_payment_id=None,
        created_at=payment.created_at,
    )
    await store_platform_idempotency(
        db,
        actor_user_id=operator_user_id,
        operation=f"platform_payment:{body.invoice_id}",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=201,
        response_body=result.model_dump(mode="json"),
    )
    return result


async def reverse_platform_payment(
    db: AsyncSession,
    *,
    payment_id: uuid.UUID,
    body: PlatformPaymentReverseRequest,
    operator_user_id: uuid.UUID,
) -> PlatformPaymentSummary:
    orig = await db.scalar(
        select(PlatformPayment).where(PlatformPayment.id == payment_id).with_for_update()
    )
    if orig is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment not found")
    if orig.is_reversal:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot reverse a reversal entry",
        )
    already = await db.scalar(
        select(PlatformPayment.id).where(PlatformPayment.reversed_payment_id == orig.id)
    )
    if already is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This payment has already been reversed",
        )
    inv = await db.scalar(
        select(PlatformInvoice).where(PlatformInvoice.id == orig.invoice_id).with_for_update()
    )
    assert inv is not None
    today = date.today()
    rev = PlatformPayment(
        invoice_id=inv.id,
        school_id=inv.school_id,
        subscription_id=inv.subscription_id,
        payment_reference=f"REV-{orig.payment_reference}"[:64],
        amount_paisa=-abs(orig.amount_paisa),
        payment_date=body.payment_date or today,
        payment_method=orig.payment_method,
        recorded_by_user_id=operator_user_id,
        remarks=body.reason.strip(),
        is_reversal=True,
        reversed_payment_id=orig.id,
    )
    db.add(rev)
    inv.paid_amount_paisa = max(0, int(inv.paid_amount_paisa or 0) - abs(orig.amount_paisa))
    inv.status = "paid" if inv.paid_amount_paisa >= inv.amount_paisa else ("partially_paid" if inv.paid_amount_paisa > 0 else "issued")
    await db.flush()
    school = await db.get(School, inv.school_id)
    return PlatformPaymentSummary(
        id=rev.id,
        invoice_id=inv.id,
        invoice_number=inv.invoice_number,
        school_id=inv.school_id,
        school_name=school.name if school else None,
        payment_reference=rev.payment_reference,
        amount_paisa=rev.amount_paisa,
        payment_date=rev.payment_date,
        payment_method=rev.payment_method,
        recorded_by_user_id=rev.recorded_by_user_id,
        remarks=rev.remarks,
        is_reversal=True,
        reversed_payment_id=orig.id,
        created_at=rev.created_at,
    )


async def list_platform_payments(
    db: AsyncSession,
    *,
    school_id: uuid.UUID | None = None,
) -> list[PlatformPaymentSummary]:
    stmt = (
        select(PlatformPayment, PlatformInvoice.invoice_number, School.name)
        .join(PlatformInvoice, PlatformInvoice.id == PlatformPayment.invoice_id)
        .join(School, School.id == PlatformPayment.school_id)
        .order_by(PlatformPayment.created_at.desc())
    )
    if school_id is not None:
        stmt = stmt.where(PlatformPayment.school_id == school_id)
    rows = (await db.execute(stmt)).all()
    return [
        PlatformPaymentSummary(
            id=p.id,
            invoice_id=p.invoice_id,
            invoice_number=inv_no,
            school_id=p.school_id,
            school_name=sname,
            payment_reference=p.payment_reference,
            amount_paisa=p.amount_paisa,
            payment_date=p.payment_date,
            payment_method=p.payment_method,
            recorded_by_user_id=p.recorded_by_user_id,
            remarks=p.remarks,
            is_reversal=p.is_reversal,
            reversed_payment_id=p.reversed_payment_id,
            created_at=p.created_at,
        )
        for p, inv_no, sname in rows
    ]


async def get_platform_analytics(db: AsyncSession) -> PlatformAnalyticsSummary:
    rows = (
        await db.execute(
            select(Subscription, Plan).join(Plan, Plan.id == Subscription.plan_id)
        )
    ).all()
    total_schools = int(await db.scalar(select(func.count(School.id))) or 0)
    active_c = trial_c = expired_c = suspended_c = cancelled_c = 0
    mrr = 0
    dist: dict[str, dict[str, Any]] = {}
    for sub, plan in rows:
        d = dist.setdefault(
            plan.code, {"plan_code": plan.code, "plan_name": plan.name, "count": 0, "active": 0, "trial": 0}
        )
        d["count"] += 1
        if sub.status == "active":
            active_c += 1
            d["active"] += 1
            mrr += int(plan.monthly_price_paisa)
        elif sub.status == "trial":
            trial_c += 1
            d["trial"] += 1
        elif sub.status == "expired":
            expired_c += 1
        elif sub.status == "suspended":
            suspended_c += 1
        elif sub.status == "cancelled":
            cancelled_c += 1

    invoiced_total = int(
        await db.scalar(
            select(func.coalesce(func.sum(PlatformInvoice.amount_paisa), 0)).where(
                PlatformInvoice.status.notin_(["void", "cancelled"])
            )
        )
        or 0
    )
    collected_total = int(
        await db.scalar(select(func.coalesce(func.sum(PlatformPayment.amount_paisa), 0))) or 0
    )
    outstanding_total = int(
        await db.scalar(
            select(
                func.coalesce(
                    func.sum(PlatformInvoice.amount_paisa - PlatformInvoice.paid_amount_paisa), 0
                )
            ).where(PlatformInvoice.status.in_(["issued", "partially_paid", "overdue"]))
        )
        or 0
    )

    counts_by_action = dict(
        (
            await db.execute(
                select(SubscriptionChange.action_type, func.count(SubscriptionChange.id)).group_by(
                    SubscriptionChange.action_type
                )
            )
        ).all()
    )

    return PlatformAnalyticsSummary(
        total_schools=total_schools,
        active_customers=active_c,
        trial_customers=trial_c,
        expired_subscriptions=expired_c,
        suspended_subscriptions=suspended_c,
        cancelled_subscriptions=cancelled_c,
        mrr_paisa=mrr,
        arr_paisa=mrr * 12,
        invoiced_total_paisa=invoiced_total,
        collected_total_paisa=max(0, collected_total),
        outstanding_total_paisa=max(0, outstanding_total),
        upgrades_count=int(counts_by_action.get("upgrade", 0)),
        downgrades_count=int(counts_by_action.get("downgrade", 0)),
        cancellations_count=int(counts_by_action.get("cancellation", 0)),
        activations_count=int(counts_by_action.get("activation", 0)),
        plan_distribution=sorted(dist.values(), key=lambda x: x["count"], reverse=True),
    )


async def update_expiry_policy(
    db: AsyncSession,
    *,
    enforce_expiry: bool,
    grace_period_days: int,
    operator_user_id: uuid.UUID,
) -> dict:
    row = await db.get(PlatformSetting, "expiry_policy")
    val = {"enforce_expiry": enforce_expiry, "grace_period_days": max(0, grace_period_days)}
    if row is None:
        row = PlatformSetting(key="expiry_policy", value_json=val, updated_by_user_id=operator_user_id)
        db.add(row)
    else:
        row.value_json = val
        row.updated_by_user_id = operator_user_id
    await db.flush()
    return await get_expiry_policy(db)


async def process_scheduled_changes(db: AsyncSession, *, today: date | None = None) -> dict[str, int]:
    """Worker job: apply due scheduled changes with obsolescence checks, options, and retry backoff."""
    check_date = today or date.today()
    now_utc = datetime.now(timezone.utc)
    stats = {"processed": 0, "applied": 0, "cancelled": 0, "retried": 0, "failed": 0}
    due = (
        await db.scalars(
            select(ScheduledSubscriptionChange)
            .where(
                ScheduledSubscriptionChange.status == "pending",
                ScheduledSubscriptionChange.effective_date <= check_date,
                (ScheduledSubscriptionChange.next_attempt_at.is_(None))
                | (ScheduledSubscriptionChange.next_attempt_at <= now_utc),
            )
            .with_for_update(skip_locked=True)
        )
    ).all()
    for sc in due:
        stats["processed"] += 1
        sc.attempts += 1
        try:
            async with db.begin_nested():
                sub = await db.scalar(
                    select(Subscription).where(Subscription.id == sc.subscription_id).with_for_update()
                )
                if sub is None:
                    sc.status = "failed"
                    sc.last_error = "Subscription not found"
                    stats["failed"] += 1
                    continue
                if sub.status == "cancelled":
                    sc.status = "cancelled"
                    sc.last_error = "Subscription is already cancelled"
                    stats["cancelled"] += 1
                    continue
                if (
                    sc.expected_subscription_version is not None
                    and sub.version != sc.expected_subscription_version
                ):
                    sc.status = "cancelled"
                    sc.last_error = "Superseded by subsequent subscription change"
                    stats["cancelled"] += 1
                    continue
                if sc.change_type in {"upgrade", "downgrade"} and sc.target_plan_id is not None:
                    if sub.plan_id == sc.target_plan_id:
                        sc.status = "cancelled"
                        sc.last_error = "Subscription is already on the target plan"
                        stats["cancelled"] += 1
                        continue
                    target = await db.get(Plan, sc.target_plan_id)
                    old_plan = await db.get(Plan, sub.plan_id)
                    if target is None or not target.is_active:
                        sc.status = "failed"
                        sc.last_error = "Target plan is unavailable or archived"
                        stats["failed"] += 1
                        continue
                    students, campuses = await get_school_usage_counts(db, sub.school_id)
                    if students > target.max_students or campuses > target.max_campuses:
                        sc.status = "failed"
                        sc.last_error = (
                            f"Limits exceeded at execution time (students {students}/{target.max_students}, "
                            f"campuses {campuses}/{target.max_campuses})"
                        )
                        stats["failed"] += 1
                        continue

                    prev_status = sub.status
                    prev_trial = sub.trial_ends_on
                    prev_pstart = sub.current_period_start
                    prev_pend = sub.current_period_end

                    sub.plan_id = target.id
                    cycle_months = CYCLE_MONTHS.get(sub.billing_cycle, 1)
                    if not sc.keep_current_status and sc.target_status is not None:
                        sub.status = sc.target_status
                        if sc.target_status == "active":
                            school = await db.get(School, sub.school_id)
                            if school:
                                school.status = "active"
                            if sub.current_period_start is None or sc.billing_method == "full_invoice":
                                sub.current_period_start = check_date
                            if (
                                sub.current_period_end is None
                                or sub.current_period_end <= check_date
                                or sc.billing_method == "full_invoice"
                            ):
                                sub.current_period_end = add_months(check_date, cycle_months) - timedelta(days=1)
                    sub.version = (sub.version or 1) + 1

                    created_invoice: PlatformInvoice | None = None
                    if sc.billing_method == "full_invoice":
                        amt = compute_cycle_amount(target, sub.billing_cycle)
                        if amt > 0:
                            p_start = check_date
                            p_end = add_months(p_start, cycle_months) - timedelta(days=1)
                            created_invoice = PlatformInvoice(
                                subscription_id=sub.id,
                                school_id=sub.school_id,
                                invoice_number=_gen_invoice_number(check_date),
                                invoice_type=sc.change_type,
                                plan_code_snapshot=target.code,
                                plan_name_snapshot=target.name,
                                original_amount_paisa=amt,
                                discount_paisa=0,
                                amount_paisa=amt,
                                paid_amount_paisa=0,
                                currency="PKR",
                                status="issued",
                                billing_cycle=sub.billing_cycle,
                                period_start=p_start,
                                period_end=p_end,
                                due_date=check_date + timedelta(days=7),
                                notes=sc.reason,
                                idempotency_key=f"sched-{sc.id}",
                            )
                            db.add(created_invoice)
                            await db.flush()

                    sc.last_error = None
                    sc.status = "applied"
                    sc.applied_at = now_utc
                    sc.next_attempt_at = None
                    await _record_change(
                        db,
                        school_id=sub.school_id,
                        subscription_id=sub.id,
                        action_type="scheduled_change_applied",
                        previous_plan=old_plan,
                        new_plan=target,
                        previous_status=prev_status,
                        new_status=sub.status,
                        previous_trial_ends_on=prev_trial,
                        new_trial_ends_on=sub.trial_ends_on,
                        previous_period_start=prev_pstart,
                        new_period_start=sub.current_period_start,
                        previous_period_end=prev_pend,
                        new_period_end=sub.current_period_end,
                        effective_date=check_date,
                        reason=sc.reason,
                        operator_user_id=sc.created_by_user_id,
                        invoice_id=created_invoice.id if created_invoice else None,
                        request_id=sc.request_id,
                        metadata={
                            "scheduled_change_id": str(sc.id),
                            "billing_method": sc.billing_method,
                            "keep_current_status": sc.keep_current_status,
                        },
                    )
                    if sc.request_id:
                        req = await db.get(SubscriptionChangeRequest, sc.request_id)
                        if req:
                            req.status = "applied"
                            req.applied_at = now_utc
                elif sc.change_type == "cancel":
                    old_plan = await db.get(Plan, sub.plan_id)
                    prev_status = sub.status
                    sub.status = "cancelled"
                    sub.cancelled_at = now_utc
                    sub.cancellation_reason = sc.reason
                    sub.version = (sub.version or 1) + 1
                    school = await db.get(School, sub.school_id)
                    if school:
                        school.status = "suspended"
                    sc.last_error = None
                    sc.status = "applied"
                    sc.applied_at = now_utc
                    sc.next_attempt_at = None
                    await _record_change(
                        db,
                        school_id=sub.school_id,
                        subscription_id=sub.id,
                        action_type="cancellation",
                        previous_plan=old_plan,
                        new_plan=old_plan,
                        previous_status=prev_status,
                        new_status="cancelled",
                        previous_trial_ends_on=sub.trial_ends_on,
                        new_trial_ends_on=sub.trial_ends_on,
                        previous_period_start=sub.current_period_start,
                        new_period_start=sub.current_period_start,
                        previous_period_end=sub.current_period_end,
                        new_period_end=sub.current_period_end,
                        effective_date=check_date,
                        reason=sc.reason,
                        operator_user_id=sc.created_by_user_id,
                    )
            if sc.status == "applied":
                stats["applied"] += 1
        except Exception as exc:
            # SAVEPOINT rollback expires modified ORM attributes. Reload them with explicit async I/O.
            await db.refresh(sc)
            sc.last_error = str(exc)[:500]
            if sc.attempts >= (sc.max_attempts or 3):
                sc.status = "failed"
                sc.next_attempt_at = None
                stats["failed"] += 1
            else:
                delay = min(3600, 60 * (2 ** max(0, sc.attempts - 1)))
                sc.next_attempt_at = now_utc + timedelta(seconds=delay)
                stats["retried"] += 1
    await db.flush()
    return stats


async def process_trial_reminders(db: AsyncSession, *, today: date | None = None) -> dict[str, int]:
    """Worker job: emit deduplicated 7d / 3d / 1d / 0d trial expiry notices."""
    check_date = today or date.today()
    stats = {"checked": 0, "sent": 0}
    trials = (
        await db.scalars(
            select(Subscription).where(
                Subscription.status == "trial",
                Subscription.trial_ends_on.is_not(None),
            )
        )
    ).all()
    for sub in trials:
        stats["checked"] += 1
        assert sub.trial_ends_on is not None
        days_left = (sub.trial_ends_on - check_date).days
        stage: str | None = None
        if days_left == 7:
            stage = "7d"
        elif days_left == 3:
            stage = "3d"
        elif days_left == 1:
            stage = "1d"
        elif days_left == 0:
            stage = "0d"
        if stage is None:
            continue

        await set_transaction_school_context(db, sub.school_id, use_runtime_role=False)
        owner_ids = set(
            (
                await db.scalars(
                    select(User.id)
                    .join(Membership, Membership.user_id == User.id)
                    .join(RoleGrant, RoleGrant.membership_id == Membership.id)
                    .join(Role, Role.id == RoleGrant.role_id)
                    .where(
                        Membership.school_id == sub.school_id,
                        Membership.status == "active",
                        Role.code == "owner",
                    )
                )
            ).all()
        )
        for uid in owner_ids:
            exists = await db.scalar(
                select(SubscriptionReminder.id).where(
                    SubscriptionReminder.subscription_id == sub.id,
                    SubscriptionReminder.target_expiry_date == sub.trial_ends_on,
                    SubscriptionReminder.reminder_stage == stage,
                    SubscriptionReminder.recipient_user_id == uid,
                )
            )
            if exists is not None:
                continue
            db.add(
                SubscriptionReminder(
                    subscription_id=sub.id,
                    school_id=sub.school_id,
                    reminder_stage=stage,
                    target_expiry_date=sub.trial_ends_on,
                    recipient_user_id=uid,
                    status="sent",
                )
            )
            await _record_owner_notice(
                db,
                school_id=sub.school_id,
                title="Trial expiring soon" if days_left > 0 else "Trial ends today",
                body=(
                    f"Your school trial ends on {sub.trial_ends_on.isoformat()} "
                    f"({days_left} day(s) remaining)."
                ),
                actor_user_id=None,
            )
            stats["sent"] += 1
    await db.flush()
    return stats
