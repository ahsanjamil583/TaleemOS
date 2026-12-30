import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import require_permission, can_write, school_grants, writable
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals import decisions
from app.modules.approvals.models import ApprovalPolicy, ApprovalRequest
from app.modules.approvals.schemas import (
    ApprovalDecisionInput,
    ApprovalPolicyCreateRequest,
    ApprovalPolicySummary,
    ApprovalRequestSummary,
    ApprovalSetupOut,
)
from app.modules.tenancy.models import Membership, Role, RolePermission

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


async def _require_policy_owner(session, tenant):
    from app.modules.planning.service import leadership_for_audiences

    if await leadership_for_audiences(session, tenant, {None}) != "owner":
        raise HTTPException(403, "Only a school owner can change this approval rule")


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
    if body.domain == "announcement":
        await _require_policy_owner(session, tenant)
    if body.domain in {"inventory", "stock_writeoff", "asset_writeoff"}:
        await _require_policy_owner(session, tenant)
        if any(step.role_code not in ("principal", "owner") or step.permission_key != "setup.manage"
               for step in body.steps):
            raise HTTPException(422, "Choose a principal or owner for operational approvals")
    if body.domain == "admissions":
        if (request.state.active_school_id != tenant.school_id or
                not await session.scalar(school_grants(("setup.manage",)).where(
                    Membership.id==tenant.membership_id))):
            raise HTTPException(403,"School-wide setup permission required")
        await writable(session,tenant.school_id)
    held = {
        (code, permission)
        for code, permission in await session.execute(
            select(Role.code, RolePermission.permission_key)
            .join(RolePermission, RolePermission.role_id == Role.id)
            .where(Role.school_id == tenant.school_id, RolePermission.school_id == tenant.school_id)
        )
    }
    if any((step.role_code, step.permission_key) not in held for step in body.steps):
        raise HTTPException(422, "One of the chosen roles cannot approve this. Choose another approver")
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
        {**step.model_dump(mode="json"), "step_order": number}
        for number, step in enumerate(sorted(body.steps, key=lambda x: x.step_order), start=1)
    ]
    if body.domain == "announcement":
        ordered_steps[0]["principal_requires_owner"] = body.principal_requires_owner
    policy = ApprovalPolicy(
        school_id=tenant.school_id,
        domain=body.domain,
        name=body.name.strip(),
        mode=body.mode,
        steps=ordered_steps,
        allow_self_approval=body.allow_self_approval and body.domain not in {"announcement", "inventory", "stock_writeoff", "asset_writeoff"},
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
    # Anything of this kind that was already waiting now has someone to decide it.
    await decisions.connect_waiting(session, tenant, policy.domain)
    return ApprovalPolicySummary.model_validate(policy)


@router.post(
    "/approval-policies/{policy_id}/turn-off",
    response_model=ApprovalPolicySummary,
    operation_id="turnOffApprovalPolicy",
)
async def turn_off_approval_policy(
    policy_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ApprovalPolicySummary:
    """New submissions no longer need approval. Requests already waiting are still decided."""
    session, tenant = tenant_db
    policy = await session.scalar(
        select(ApprovalPolicy).where(ApprovalPolicy.school_id == tenant.school_id, ApprovalPolicy.id == policy_id)
    )
    if policy is None:
        raise HTTPException(404, "Approval rule not found")
    if policy.domain in {"announcement", "inventory", "stock_writeoff", "asset_writeoff"}:
        await _require_policy_owner(session, tenant)
    if not policy.is_active:
        raise HTTPException(409, "This approval rule is already off")
    policy.is_active = False
    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="approval_policy.turned_off",
        target_type="approval_policy",
        target_id=str(policy.id),
        metadata={"domain": policy.domain, "version": policy.version},
    )
    return ApprovalPolicySummary.model_validate(policy)


@router.get("/approval-setup", response_model=ApprovalSetupOut, operation_id="getApprovalSetup")
async def get_approval_setup(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ApprovalSetupOut:
    return await decisions.setup_options(*tenant_db)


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
    if tenant.context_type == "staff" and await can_write(session, tenant.school_id):
        # Records submitted before their area was connected get their missing request here.
        await decisions.connect_waiting(session, tenant, domain)
    return await decisions.list_requests(session, tenant, domain)


async def _locked(session: AsyncSession, tenant: TenantContext, request_id: uuid.UUID) -> ApprovalRequest:
    req = await session.scalar(
        select(ApprovalRequest)
        .where(ApprovalRequest.school_id == tenant.school_id, ApprovalRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    return req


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

    req = await _locked(session, tenant, request_id)
    if request.state.active_school_id != tenant.school_id:
        raise HTTPException(403, "Select this school first")
    if req.target_version != body.expected_target_version:
        raise HTTPException(409, "This was changed after the request was opened. Refresh the page")
    if req.total_steps > 1 and body.expected_step != req.current_step:
        raise HTTPException(409, "Someone has already decided this stage. Refresh the page")
    await decisions.decide(session, tenant, req, body.decision, body.comment)
    await session.refresh(req)
    [summary] = await decisions.present(session, tenant, [req])
    payload = summary.model_dump(mode="json")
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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ApprovalRequestSummary:
    session, tenant = tenant_db
    fresh = await decisions.resubmit(session, tenant, await _locked(session, tenant, request_id))
    [summary] = await decisions.present(session, tenant, [fresh])
    return summary
