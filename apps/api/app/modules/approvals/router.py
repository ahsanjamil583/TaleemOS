import uuid
from datetime import datetime, timezone
from .service import open_request

from fastapi import Request, APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import has_permission, require_permission, school_grants, writable
from app.modules.tenancy.models import Membership, Role, RoleGrant
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.models import ApprovalDecision, ApprovalPolicy, ApprovalRequest
from app.modules.approvals.schemas import (
    ApprovalDecisionInput,
    ApprovalPolicyCreateRequest,
    ApprovalPolicySummary,
    ApprovalRequestCreateRequest,
    ApprovalRequestResubmitInput,
    ApprovalRequestSummary,
)

router = APIRouter(prefix="/schools/{school_id}", tags=["approvals"])


@router.get(
    "/approval-policies",
    response_model=list[ApprovalPolicySummary],
    operation_id="listApprovalPolicies",
)
async def list_approval_policies(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[ApprovalPolicySummary]:
    session, tenant = tenant_db
    rows = (
        await session.scalars(
            select(ApprovalPolicy)
            .where(ApprovalPolicy.school_id == tenant.school_id)
            .order_by(ApprovalPolicy.domain.asc(), ApprovalPolicy.version.desc())
        )
    ).all()
    return [ApprovalPolicySummary.model_validate(r) for r in rows]


@router.post(
    "/approval-policies",
    response_model=ApprovalPolicySummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createApprovalPolicy",
)
async def create_approval_policy(
    body: ApprovalPolicyCreateRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ApprovalPolicySummary:
    session, tenant = tenant_db
    if body.domain == "admissions":
        if (request.state.active_school_id != tenant.school_id or
                not await session.scalar(school_grants(("setup.manage",)).where(
                    Membership.id==tenant.membership_id))):
            raise HTTPException(403,"School-wide setup permission required")
        await writable(session,tenant.school_id)
    latest = await session.scalar(
        select(ApprovalPolicy)
        .where(
            ApprovalPolicy.school_id == tenant.school_id,
            ApprovalPolicy.domain == body.domain,
        )
        .order_by(ApprovalPolicy.version.desc())
        .limit(1)
    )
    next_version = (latest.version + 1) if latest else 1

    await session.execute(
        update(ApprovalPolicy)
        .where(
            ApprovalPolicy.school_id == tenant.school_id,
            ApprovalPolicy.domain == body.domain,
            ApprovalPolicy.is_active.is_(True),
        )
        .values(is_active=False)
    )

    ordered_steps = [
        s.model_dump(mode="json") for s in sorted(body.steps, key=lambda x: x.step_order)
    ]
    policy = ApprovalPolicy(
        school_id=tenant.school_id,
        domain=body.domain,
        name=body.name.strip(),
        mode=body.mode,
        steps=ordered_steps,
        allow_self_approval=body.allow_self_approval,
        expiry_hours=body.expiry_hours,
        version=next_version,
        is_active=True,
    )
    session.add(policy)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="approval_policy.created",
        target_type="approval_policy",
        target_id=str(policy.id),
        metadata={"domain": policy.domain, "version": policy.version, "mode": policy.mode},
    )
    return ApprovalPolicySummary.model_validate(policy)


@router.get(
    "/approval-requests",
    response_model=list[ApprovalRequestSummary],
    operation_id="listApprovalRequests",
)
async def list_approval_requests(
    domain: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[ApprovalRequestSummary]:
    session, tenant = tenant_db
    stmt = select(ApprovalRequest).where(ApprovalRequest.school_id == tenant.school_id)
    if domain:
        stmt = stmt.where(ApprovalRequest.domain == domain)
    if tenant.context_type!="staff" or not await session.scalar(school_grants(
            ("students.manage","setup.manage")).where(Membership.id==tenant.membership_id)):
        stmt = stmt.where(ApprovalRequest.target_type!="application")
    rows = (await session.scalars(stmt.order_by(ApprovalRequest.created_at.desc()).limit(100))).all()
    return [ApprovalRequestSummary.model_validate(r) for r in rows]


@router.post(
    "/approval-requests",
    response_model=ApprovalRequestSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createApprovalRequest",
)
async def create_approval_request(
    body: ApprovalRequestCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ApprovalRequestSummary:
    session, tenant = tenant_db
    if body.target_type.strip() == "application":
        raise HTTPException(409, "Use the application review action")
    req = await open_request(session, tenant, body)
    return ApprovalRequestSummary.model_validate(req)


@router.post(
    "/approval-requests/{request_id}/decide",
    response_model=ApprovalRequestSummary,
    operation_id="decideApprovalRequest",
)
async def decide_approval_request(
    request_id: uuid.UUID,
    body: ApprovalDecisionInput,
    request: Request,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"approvals.decide.{request_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.response_status, content=replay.response_body)

    req = await session.scalar(
        select(ApprovalRequest).with_for_update().where(
            ApprovalRequest.school_id == tenant.school_id,
            ApprovalRequest.id == request_id,
        )
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")

    policy = await session.scalar(
        select(ApprovalPolicy).where(
            ApprovalPolicy.school_id == tenant.school_id,
            ApprovalPolicy.id == req.policy_id,
        )
    )
    assert policy is not None

    now = datetime.now(timezone.utc)
    if req.expires_at <= now and req.status == "pending":
        req.status = "expired"
        await session.flush()
    if req.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request is {req.status} and cannot be decided",
        )
    if req.target_version != body.expected_target_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Stale approval: target was edited after request was opened",
        )
    if not policy.allow_self_approval and req.requester_user_id == tenant.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Self-approval is not permitted by this policy",
        )

    step_spec = policy.steps[req.current_step - 1]
    required_perm = str(step_spec.get("permission_key", "setup.manage"))
    if req.target_type == "application":
        if request.state.active_school_id != tenant.school_id:
            raise HTTPException(403,"Select the application school first")
        await writable(session, tenant.school_id)
        allowed = await session.scalar(school_grants((required_perm,)).join(Role, Role.id == RoleGrant.role_id)
            .where(Membership.id == tenant.membership_id, Membership.school_id == tenant.school_id,
                   Role.code == step_spec["role_code"]))
        if not allowed:
            raise HTTPException(403, "Designated school approver required")
        if req.total_steps > 1 and body.expected_step != req.current_step:
            raise HTTPException(409, "Refresh the current approval step")
    if not await has_permission(session, tenant, required_perm):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Permission denied for step {req.current_step}: {required_perm}",
        )

    session.add(
        ApprovalDecision(
            school_id=tenant.school_id,
            request_id=req.id,
            step_order=req.current_step,
            actor_user_id=tenant.user_id,
            decision=body.decision,
            comment=body.comment.strip() if body.comment else None,
        )
    )

    if body.decision == "returned":
        req.status = "returned"
    elif body.decision == "rejected":
        req.status = "rejected"
    elif req.current_step < req.total_steps:
        req.current_step += 1
    else:
        req.status = "approved"

    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action=f"approval_request.{body.decision}",
        target_type="approval_request",
        target_id=str(req.id),
        reason=body.comment,
        metadata={"step": req.current_step, "status": req.status},
    )

    payload = ApprovalRequestSummary.model_validate(req).model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"approvals.decide.{request_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_200_OK,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.post(
    "/approval-requests/{request_id}/resubmit",
    response_model=ApprovalRequestSummary,
    operation_id="resubmitApprovalRequest",
)
async def resubmit_approval_request(
    request_id: uuid.UUID,
    body: ApprovalRequestResubmitInput,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ApprovalRequestSummary:
    session, tenant = tenant_db
    req = await session.scalar(
        select(ApprovalRequest).with_for_update().where(
            ApprovalRequest.school_id == tenant.school_id,
            ApprovalRequest.id == request_id,
        )
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    if req.target_type == "application":
        raise HTTPException(409, "Use the application review action")
    if req.requester_user_id != tenant.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the requester can resubmit",
        )

    req.payload = body.payload
    req.target_version += 1
    req.current_step = 1
    req.status = "pending"
    await session.flush()
    return ApprovalRequestSummary.model_validate(req)
