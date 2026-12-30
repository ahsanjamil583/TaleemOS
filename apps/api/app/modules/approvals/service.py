"""Opening and closing approval requests. Modules call this when something is submitted.

What each kind of request is about, and what a decision does to it, is in domains.py.
Deciding is in decisions.py.
"""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext

from .models import ApprovalPolicy, ApprovalRequest

ALREADY_WAITING = "This is already waiting for approval"


async def active_policy(db: AsyncSession, school_id: uuid.UUID, domain: str) -> ApprovalPolicy | None:
    return await db.scalar(
        select(ApprovalPolicy).where(
            ApprovalPolicy.school_id == school_id,
            ApprovalPolicy.domain == domain,
            ApprovalPolicy.is_active.is_(True),
        )
    )


def status_of(req: ApprovalRequest) -> str:
    """A request whose time has passed is expired, even before anything has marked it so."""
    if req.status == "pending" and req.expires_at <= datetime.now(timezone.utc):
        return "expired"
    return req.status


async def waiting_request(
    db: AsyncSession, school_id: uuid.UUID, target_type: str, target_id: object
) -> ApprovalRequest | None:
    return await db.scalar(
        select(ApprovalRequest)
        .where(
            ApprovalRequest.school_id == school_id,
            ApprovalRequest.target_type == target_type,
            ApprovalRequest.target_id == str(target_id),
            ApprovalRequest.status == "pending",
        )
        .order_by(ApprovalRequest.created_at.desc())
        .limit(1)
        .with_for_update()
    )


OPERATIONS_DOMAINS = {"inventory", "stock_writeoff", "asset_writeoff"}


def approval_steps(policy: ApprovalPolicy, target_type: str, payload: dict | None) -> list[dict]:
    # Freeze the submission route even if roles or school settings later change.
    if (target_type == "circular" and (payload or {}).get("_circular_owner_review")) or (
        policy.domain in OPERATIONS_DOMAINS and (payload or {}).get("_owner_review")
    ):
        return [{"step_order": 1, "role_code": "owner", "permission_key": "setup.manage"}]
    return policy.steps


def request_changes(req: ApprovalRequest) -> dict:
    if req.target_type == "circular":
        return {k: v for k, v in req.payload.items() if k != "_circular_owner_review"}
    if req.domain in OPERATIONS_DOMAINS:
        return {k: v for k, v in req.payload.items() if k != "_owner_review"}
    return req.payload


async def open_request(
    db: AsyncSession,
    actor: TenantContext,
    policy: ApprovalPolicy,
    target_type: str,
    target_id: object,
    *,
    version: int = 1,
    requester_user_id: uuid.UUID | None = None,
    payload: dict | None = None,
) -> ApprovalRequest:
    """Open a request, unless one is already waiting for the same record."""
    before = await waiting_request(db, actor.school_id, target_type, target_id)
    if before is not None:
        if status_of(before) == "pending":
            raise HTTPException(409, ALREADY_WAITING)
        before.status = "expired"
        await db.flush()
    if policy.domain in OPERATIONS_DOMAINS:
        from app.modules.operations.service import user_holds_system_role

        uid = requester_user_id or actor.user_id
        if await user_holds_system_role(db, actor.school_id, uid, "principal") and not await user_holds_system_role(
            db, actor.school_id, uid, "owner"
        ):
            payload = {**(payload or {}), "_owner_review": True}
    req = ApprovalRequest(
        school_id=actor.school_id,
        policy_id=policy.id,
        policy_version=policy.version,
        domain=policy.domain,
        target_type=target_type,
        target_id=str(target_id),
        target_version=version,
        requester_user_id=requester_user_id or actor.user_id,
        current_step=1,
        total_steps=len(approval_steps(policy, target_type, payload)),
        status="pending",
        payload=payload or {},
        expires_at=datetime.now(timezone.utc) + timedelta(hours=policy.expiry_hours),
    )
    if policy.domain in OPERATIONS_DOMAINS and requester_user_id is None:
        # Validate the new submission before committing it. Older requests retain their assigned rule.
        from .decisions import People
        from .domains import SOURCES

        source = SOURCES[target_type]
        details = (await source.describe(db, actor.school_id, [req]))[req.target_id]
        people = await People.load(db, actor.school_id)
        candidates = [
            set(people.may_decide(step, details.campus_id, source.school_wide)) - {actor.user_id}
            for step in approval_steps(policy, target_type, payload)
        ]
        if any(not stage for stage in candidates) or len(set().union(*candidates)) < len(candidates):
            raise HTTPException(409, "No independent reviewer is available. Ask the owner to check Approval rules and role assignments.")
    try:
        async with db.begin_nested():
            db.add(req)
            await db.flush()
    except IntegrityError as exc:  # another request for the same record was opened at the same moment
        raise HTTPException(409, ALREADY_WAITING) from exc
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="approval_request.created",
        target_type="approval_request",
        target_id=str(req.id),
        metadata={"domain": req.domain, "policy_version": req.policy_version, "for": req.target_id},
    )
    return req


async def ask_approval(
    db: AsyncSession,
    actor: TenantContext,
    domain: str,
    target_type: str,
    target_id: object,
    *,
    version: int = 1,
    payload: dict | None = None,
) -> ApprovalRequest | None:
    """Send a new submission for approval. None when the school has no approval rule for this area."""
    policy = await active_policy(db, actor.school_id, domain)
    if policy is None:
        return None
    return await open_request(db, actor, policy, target_type, target_id, version=version, payload=payload)


async def withdraw_request(
    db: AsyncSession, actor: TenantContext, target_type: str, target_id: object, reason: str
) -> None:
    """Close the waiting request of a record that was cancelled or replaced."""
    req = await waiting_request(db, actor.school_id, target_type, target_id)
    if req is None:
        return
    req.status = "cancelled"
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="approval_request.cancelled",
        target_type="approval_request",
        target_id=str(req.id),
        reason=reason,
    )
