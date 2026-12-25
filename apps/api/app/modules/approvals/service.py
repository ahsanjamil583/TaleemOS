from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy import select

from app.core.audit import record_audit_event
from .models import ApprovalPolicy, ApprovalRequest
from .schemas import ApprovalRequestCreateRequest


async def open_request(session, tenant, body: ApprovalRequestCreateRequest, version=1):
    policy = await session.scalar(
        select(ApprovalPolicy).where(
            ApprovalPolicy.school_id == tenant.school_id,
            ApprovalPolicy.domain == body.domain,
            ApprovalPolicy.is_active.is_(True),
        )
    )
    if policy is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No active approval policy for domain {body.domain}",
        )

    now = datetime.now(timezone.utc)
    req = ApprovalRequest(
        school_id=tenant.school_id,
        policy_id=policy.id,
        policy_version=policy.version,
        domain=body.domain,
        target_type=body.target_type.strip(),
        target_id=body.target_id.strip(),
        target_version=version,
        requester_user_id=tenant.user_id,
        current_step=1,
        total_steps=len(policy.steps),
        status="pending",
        payload=body.payload,
        expires_at=now + timedelta(hours=policy.expiry_hours),
    )
    session.add(req)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="approval_request.created",
        target_type="approval_request",
        target_id=str(req.id),
        metadata={"domain": req.domain, "policy_version": req.policy_version},
    )
    return req
