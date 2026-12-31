"""Platform-level School Owner Upgrade / Downgrade Request workflow (Phase 2)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import set_transaction_school_context
from app.modules.platform.models import (
    Plan,
    Subscription,
    SubscriptionChangeRequest,
)
from app.modules.platform.schemas import (
    ChangePlanRequest,
    SubscriptionChangeRequestAdminAction,
    SubscriptionChangeRequestCreate,
    SubscriptionChangeRequestSummary,
)
from app.modules.platform.subscription_service import (
    PENDING_REQUEST_STATUSES,
    _record_owner_notice,
    change_subscription_plan,
    get_school_usage_counts,
)
from app.modules.tenancy.models import School


async def _to_summary(
    db: AsyncSession,
    req: SubscriptionChangeRequest,
    *,
    school_name: str | None = None,
) -> SubscriptionChangeRequestSummary:
    curr_plan = await db.get(Plan, req.current_plan_id)
    tgt_plan = await db.get(Plan, req.requested_plan_id)
    students, campuses = await get_school_usage_counts(db, req.school_id)
    return SubscriptionChangeRequestSummary(
        id=req.id,
        school_id=req.school_id,
        school_name=school_name,
        subscription_id=req.subscription_id,
        requested_by_user_id=req.requested_by_user_id,
        current_plan_code=curr_plan.code if curr_plan else "unknown",
        current_plan_name=curr_plan.name if curr_plan else "Unknown",
        requested_plan_code=tgt_plan.code if tgt_plan else "unknown",
        requested_plan_name=tgt_plan.name if tgt_plan else "Unknown",
        request_type=req.request_type,
        status=req.status,
        preferred_effective_date=req.preferred_effective_date,
        reason=req.reason,
        owner_remarks=req.owner_remarks,
        admin_notes=req.admin_notes,
        info_request_message=req.info_request_message,
        owner_response=req.owner_response,
        reviewed_by_user_id=req.reviewed_by_user_id,
        reviewed_at=req.reviewed_at,
        applied_at=req.applied_at,
        scheduled_change_id=req.scheduled_change_id,
        current_students=students,
        target_max_students=tgt_plan.max_students if tgt_plan else 0,
        current_campuses=campuses,
        target_max_campuses=tgt_plan.max_campuses if tgt_plan else 0,
        monthly_price_diff_paisa=(
            (tgt_plan.monthly_price_paisa - curr_plan.monthly_price_paisa)
            if (tgt_plan and curr_plan)
            else 0
        ),
        created_at=req.created_at,
        updated_at=req.updated_at,
    )


async def create_change_request(
    db: AsyncSession,
    *,
    school_id: uuid.UUID,
    requested_by_user_id: uuid.UUID,
    body: SubscriptionChangeRequestCreate,
) -> SubscriptionChangeRequestSummary:
    sub = await db.scalar(select(Subscription).where(Subscription.school_id == school_id))
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No subscription found for this school",
        )
    if sub.status == "cancelled":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot request a plan change on a cancelled subscription",
        )
    curr_plan = await db.get(Plan, sub.plan_id)
    tgt_plan = await db.scalar(
        select(Plan).where(Plan.code == body.requested_plan_code, Plan.is_active.is_(True))
    )
    if tgt_plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Requested plan not found or archived",
        )
    assert curr_plan is not None
    if tgt_plan.id == curr_plan.id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Requested plan is already your current plan",
        )

    existing = await db.scalar(
        select(SubscriptionChangeRequest.id).where(
            SubscriptionChangeRequest.school_id == school_id,
            SubscriptionChangeRequest.status.in_(PENDING_REQUEST_STATUSES),
        )
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Your school already has a pending plan change request. Wait for review or cancel it first.",
        )

    req_type = (
        "upgrade"
        if tgt_plan.monthly_price_paisa >= curr_plan.monthly_price_paisa
        else "downgrade"
    )
    req = SubscriptionChangeRequest(
        school_id=school_id,
        subscription_id=sub.id,
        requested_by_user_id=requested_by_user_id,
        current_plan_id=curr_plan.id,
        requested_plan_id=tgt_plan.id,
        request_type=req_type,
        status="submitted",
        preferred_effective_date=body.preferred_effective_date,
        reason=body.reason.strip(),
        owner_remarks=body.owner_remarks.strip() if body.owner_remarks else None,
    )
    db.add(req)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A pending plan change request already exists for this school.",
        ) from exc

    await record_audit_event(
        db,
        school_id=school_id,
        actor_user_id=requested_by_user_id,
        actor_context="staff",
        action="subscription_request.created",
        target_type="subscription_change_request",
        target_id=str(req.id),
        metadata={"from": curr_plan.code, "to": tgt_plan.code, "type": req_type},
    )
    school = await db.get(School, school_id)
    return await _to_summary(db, req, school_name=school.name if school else None)


async def list_change_requests(
    db: AsyncSession,
    *,
    school_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[SubscriptionChangeRequestSummary]:
    stmt = (
        select(SubscriptionChangeRequest, School.name)
        .join(School, School.id == SubscriptionChangeRequest.school_id)
        .order_by(SubscriptionChangeRequest.created_at.desc())
    )
    if school_id is not None:
        stmt = stmt.where(SubscriptionChangeRequest.school_id == school_id)
    if status_filter and status_filter != "all":
        stmt = stmt.where(SubscriptionChangeRequest.status == status_filter)
    rows = (await db.execute(stmt)).all()
    return [await _to_summary(db, r, school_name=sname) for r, sname in rows]


async def cancel_owner_request(
    db: AsyncSession,
    *,
    school_id: uuid.UUID,
    request_id: uuid.UUID,
    actor_user_id: uuid.UUID,
) -> SubscriptionChangeRequestSummary:
    req = await db.scalar(
        select(SubscriptionChangeRequest)
        .where(
            SubscriptionChangeRequest.id == request_id,
            SubscriptionChangeRequest.school_id == school_id,
        )
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    if req.status not in {"submitted", "under_review", "awaiting_information", "awaiting_payment"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot cancel request in status '{req.status}'",
        )
    req.status = "cancelled"
    await db.flush()
    await db.refresh(req)
    await record_audit_event(
        db,
        school_id=school_id,
        actor_user_id=actor_user_id,
        actor_context="staff",
        action="subscription_request.cancelled",
        target_type="subscription_change_request",
        target_id=str(req.id),
    )
    school = await db.get(School, school_id)
    return await _to_summary(db, req, school_name=school.name if school else None)


async def submit_owner_info_response(
    db: AsyncSession,
    *,
    school_id: uuid.UUID,
    request_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    owner_response: str,
) -> SubscriptionChangeRequestSummary:
    req = await db.scalar(
        select(SubscriptionChangeRequest)
        .where(
            SubscriptionChangeRequest.id == request_id,
            SubscriptionChangeRequest.school_id == school_id,
        )
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")
    if req.status != "awaiting_information":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Request is not awaiting information",
        )
    req.owner_response = owner_response.strip()
    req.status = "under_review"
    await db.flush()
    await db.refresh(req)
    school = await db.get(School, school_id)
    return await _to_summary(db, req, school_name=school.name if school else None)


async def admin_transition_request(
    db: AsyncSession,
    *,
    request_id: uuid.UUID,
    action: str,
    body: SubscriptionChangeRequestAdminAction,
    operator_user_id: uuid.UUID,
) -> SubscriptionChangeRequestSummary:
    req = await db.scalar(
        select(SubscriptionChangeRequest)
        .where(SubscriptionChangeRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Request not found")

    now = datetime.now(timezone.utc)
    if body.admin_notes:
        req.admin_notes = body.admin_notes.strip()

    if action == "start_review":
        if req.status != "submitted":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot start review from '{req.status}'")
        req.status = "under_review"
        req.reviewed_by_user_id = operator_user_id
        req.reviewed_at = now
    elif action == "request_info":
        if req.status not in {"submitted", "under_review"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot request info from '{req.status}'")
        if not body.info_request_message or not body.info_request_message.strip():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Info request message is required")
        req.info_request_message = body.info_request_message.strip()
        req.status = "awaiting_information"
        req.reviewed_by_user_id = operator_user_id
        req.reviewed_at = now
        await _record_owner_notice(
            db,
            school_id=req.school_id,
            title="More information requested for plan change",
            body=req.info_request_message,
            actor_user_id=operator_user_id,
        )
    elif action == "awaiting_payment":
        if req.status not in {"submitted", "under_review", "approved"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot mark awaiting payment from '{req.status}'")
        req.status = "awaiting_payment"
        req.reviewed_by_user_id = operator_user_id
        req.reviewed_at = now
    elif action == "reject":
        if req.status in {"applied", "rejected", "cancelled"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot reject request in status '{req.status}'")
        if not body.admin_notes or not body.admin_notes.strip():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Rejection reason is required in admin_notes")
        req.status = "rejected"
        req.reviewed_by_user_id = operator_user_id
        req.reviewed_at = now
        await _record_owner_notice(
            db,
            school_id=req.school_id,
            title="Plan change request rejected",
            body=f"Your plan change request was rejected. Reason: {req.admin_notes}",
            actor_user_id=operator_user_id,
        )
    elif action == "approve":
        if req.status not in {"submitted", "under_review", "awaiting_payment"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot approve request from '{req.status}'")
        req.status = "approved"
        req.reviewed_by_user_id = operator_user_id
        req.reviewed_at = now
        await _record_owner_notice(
            db,
            school_id=req.school_id,
            title="Plan change request approved",
            body="Your plan change request has been approved and will be applied shortly.",
            actor_user_id=operator_user_id,
        )
    elif action == "apply":
        if req.status not in {"approved", "awaiting_payment"}:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Only approved requests can be applied (current: '{req.status}')")
        tgt_plan = await db.get(Plan, req.requested_plan_id)
        if tgt_plan is None or not tgt_plan.is_active:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Requested plan is no longer active")
        await change_subscription_plan(
            db,
            subscription_id=req.subscription_id,
            body=ChangePlanRequest(
                target_plan_code=tgt_plan.code,
                effective_mode=body.effective_mode,
                effective_date=body.effective_date or req.preferred_effective_date,
                keep_current_status=body.keep_current_status,
                billing_method=body.billing_method,
                reason=req.reason,
            ),
            operator_user_id=operator_user_id,
            request_id=req.id,
        )
        req.status = "scheduled" if body.effective_mode == "period_end" else "applied"
        req.applied_at = None if body.effective_mode == "period_end" else now
    else:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Unknown action: {action}")

    await db.flush()
    await db.refresh(req)
    await set_transaction_school_context(db, req.school_id, use_runtime_role=False)
    await record_audit_event(
        db,
        school_id=req.school_id,
        actor_user_id=operator_user_id,
        actor_context="platform_operator",
        action=f"subscription_request.{action}",
        target_type="subscription_change_request",
        target_id=str(req.id),
        metadata={"status": req.status},
    )
    school = await db.get(School, req.school_id)
    return await _to_summary(db, req, school_name=school.name if school else None)
