"""Who may decide an approval request, deciding it, and showing it.

Every approve button in the app ends in `decide`, so the school's rule holds wherever it is pressed.
"""

import uuid
from collections import defaultdict
from datetime import date
from typing import Any, NamedTuple

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import get_actor_permissions_in_scope, writable
from app.core.tenancy import TenantContext
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, RolePermission, User

from . import schemas as s
from .domains import SOURCES, Decision, Details, describe_all
from .models import ApprovalDecision, ApprovalPolicy, ApprovalRequest
from .service import ALREADY_WAITING, active_policy, approval_steps, open_request, request_changes, status_of

# What a role must be able to do to approve. The first one it holds is used.
APPROVER_PERMISSIONS = ("setup.manage", "results.approve", "students.manage", "staff.manage", "fees.collect")
SHOWN = 150


class Holder(NamedTuple):
    user_id: uuid.UUID
    name: str
    role_code: str
    role_name: str
    campus_id: uuid.UUID | None
    permissions: frozenset[str]


class People:
    """Everyone in the school who holds a role today, and who may decide what."""

    def __init__(self, holders: list[Holder], roles: dict[str, str], only_campus: uuid.UUID | None) -> None:
        self.holders, self.roles, self.only_campus = holders, roles, only_campus

    @classmethod
    async def load(cls, db: AsyncSession, sid: uuid.UUID) -> "People":
        today = date.today()
        permissions: dict[uuid.UUID, set[str]] = defaultdict(set)
        for role_id, key in await db.execute(
            select(RolePermission.role_id, RolePermission.permission_key).where(RolePermission.school_id == sid)
        ):
            permissions[role_id].add(key)
        rows = await db.execute(
            select(User.id, User.full_name, Role.id, Role.code, Role.name, RoleGrant.campus_id)
            .join(Membership, Membership.user_id == User.id)
            .join(RoleGrant, and_(RoleGrant.school_id == sid, RoleGrant.membership_id == Membership.id))
            .join(Role, and_(Role.school_id == sid, Role.id == RoleGrant.role_id))
            .where(
                Membership.school_id == sid,
                Membership.context_type == "staff",
                Membership.status == "active",
                User.account_state == "active",
                RoleGrant.section_id.is_(None),
                RoleGrant.subject_id.is_(None),
                or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
                or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
            )
            .order_by(User.full_name)
        )
        holders = [
            Holder(uid, name, code, role, campus, frozenset(permissions[role_id]))
            for uid, name, role_id, code, role, campus in rows
        ]
        roles = {code: name for code, name in await db.execute(select(Role.code, Role.name).where(Role.school_id == sid))}
        campuses = list(await db.scalars(select(Campus.id).where(Campus.school_id == sid)))
        return cls(holders, roles, campuses[0] if len(campuses) == 1 else None)

    def may_decide(self, step: dict, campus_id: uuid.UUID | None, school_wide: bool) -> dict[uuid.UUID, str]:
        campus = campus_id or self.only_campus
        return {
            h.user_id: h.name
            for h in self.holders
            if h.role_code == step.get("role_code")
            and step.get("permission_key", "setup.manage") in h.permissions
            and (h.campus_id is None or (not school_wide and h.campus_id == campus))
        }

    def role_name(self, step: dict) -> str:
        code = str(step.get("role_code", ""))
        return self.roles.get(code, code.replace("_", " ").capitalize())


def _why_not(
    req: ApprovalRequest,
    policy: ApprovalPolicy,
    user_id: uuid.UUID,
    people: People,
    about: Details,
    decided: list[ApprovalDecision],
) -> str | None:
    """Why this person cannot decide the current stage, or None when they can."""
    source = SOURCES.get(req.target_type)
    if source is None:
        return "This request is not connected to a record"
    step = approval_steps(policy, req.target_type, req.payload)[req.current_step - 1]
    if user_id not in people.may_decide(step, about.campus_id, source.school_wide):
        return f"This stage must be decided by: {people.role_name(step)}"
    if policy.allow_self_approval and req.domain not in {"announcement", "inventory", "stock_writeoff", "asset_writeoff"}:
        return None
    if about.for_user_id == user_id:
        return "This is for you, so someone else must approve it"
    if req.requester_user_id == user_id:
        return "You sent this, so someone else must approve it"
    if any(d.actor_user_id == user_id for d in decided):
        return "You approved an earlier stage, so someone else must approve this one"
    return None


async def _policy_of(db: AsyncSession, req: ApprovalRequest) -> ApprovalPolicy:
    return await db.scalar(
        select(ApprovalPolicy).where(ApprovalPolicy.school_id == req.school_id, ApprovalPolicy.id == req.policy_id)
    )


async def decide(
    db: AsyncSession, actor: TenantContext, req: ApprovalRequest, decision: str, comment: str | None
) -> Any:
    """Record one decision on a request that is locked. The last one changes the original record.

    Returns what the original module returned, or None while more stages remain.
    """
    await writable(db, actor.school_id)
    status = status_of(req)
    if status == "expired":
        raise HTTPException(409, "The time to decide this has passed. Send it for approval again")
    if status != "pending":
        raise HTTPException(409, f"This request is already {status}")
    source = SOURCES.get(req.target_type)
    if source is None:
        raise HTTPException(409, "This request is not connected to a record, so it cannot be decided")
    policy = await _policy_of(db, req)
    details = (await describe_all(db, req.school_id, [req]))[req.id]
    decided = list(await db.scalars(select(ApprovalDecision).where(ApprovalDecision.request_id == req.id)))
    if actor.context_type != "staff":
        raise HTTPException(403, "Only school staff can decide this")
    if why := _why_not(req, policy, actor.user_id, await People.load(db, req.school_id), details, decided):
        raise HTTPException(403, why)
    comment = (comment or "").strip()
    if decision == "returned" and not source.can_return:
        raise HTTPException(409, "This can only be approved or rejected")
    if decision == "rejected" and not comment and req.target_type != "application":
        raise HTTPException(422, "Give a reason for rejecting this")

    step = req.current_step
    db.add(
        ApprovalDecision(
            school_id=req.school_id,
            request_id=req.id,
            step_order=step,
            actor_user_id=actor.user_id,
            decision=decision,
            comment=comment or None,
        )
    )
    result = None
    if decision == "approved" and step < req.total_steps:
        req.current_step += 1
    else:
        req.status = decision
        if decision != "returned":
            result = await source.apply(
                db, actor, req, Decision(decision == "approved", comment, policy.allow_self_approval)
            )
    await db.flush()
    await record_audit_event(
        db,
        school_id=req.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"approval_request.{decision}",
        target_type="approval_request",
        target_id=str(req.id),
        reason=comment[:500] or None,
        metadata={"step": step, "status": req.status, "domain": req.domain, "for": req.target_id},
    )
    return result


async def decide_record(
    db: AsyncSession, actor: TenantContext, target_type: str, target_id: uuid.UUID, approved: bool, comment: str = ""
) -> bool:
    """Used by the approve buttons inside each module.

    False when the school has no approval rule for this, so the module's own rule applies.
    """
    newest = (
        select(ApprovalRequest)
        .where(
            ApprovalRequest.school_id == actor.school_id,
            ApprovalRequest.target_type == target_type,
            ApprovalRequest.target_id == str(target_id),
        )
        .order_by(ApprovalRequest.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    req = await db.scalar(newest)
    if req is None:
        await connect_waiting(db, actor, SOURCES[target_type].domain)
        req = await db.scalar(newest)
    if req is None:
        return False
    if req.status == "cancelled":
        if await active_policy(db, actor.school_id, req.domain) is None:
            return False
        raise HTTPException(409, "This is no longer waiting for approval")
    await decide(db, actor, req, "approved" if approved else "rejected", comment)
    return True


async def connect_waiting(db: AsyncSession, actor: TenantContext, domain: str | None = None) -> None:
    """Open the missing request for records that were submitted before their area was connected.

    Safe to repeat: a record that ever had a request is left alone, and the original sender is kept.
    """
    for source in SOURCES.values():
        if domain and source.domain != domain:
            continue
        policy = await active_policy(db, actor.school_id, source.domain)
        if policy is None:
            continue
        for item in await _unconnected(db, actor.school_id, source.target_type):
            if item.requester_user_id is None:
                continue
            try:
                await open_request(
                    db, actor, policy, source.target_type, item.id, requester_user_id=item.requester_user_id
                )
            except HTTPException as exc:
                if exc.detail != ALREADY_WAITING:  # someone else connected it at the same moment
                    raise


async def _unconnected(db: AsyncSession, sid: uuid.UUID, target_type: str):
    waiting = await SOURCES[target_type].waiting(db, sid)
    if not waiting:
        return []
    known = set(
        await db.scalars(
            select(ApprovalRequest.target_id).where(
                ApprovalRequest.school_id == sid,
                ApprovalRequest.target_type == target_type,
                ApprovalRequest.target_id.in_([str(item.id) for item in waiting]),
            )
        )
    )
    return [item for item in waiting if str(item.id) not in known]


async def _manages(db: AsyncSession, actor: TenantContext) -> set[str]:
    return await get_actor_permissions_in_scope(db, actor, require_school_wide=True)


async def list_requests(db: AsyncSession, actor: TenantContext, domain: str | None) -> list[s.ApprovalRequestSummary]:
    sid = actor.school_id
    rights = await _manages(db, actor)
    people = await People.load(db, sid)
    stmt = select(ApprovalRequest).where(ApprovalRequest.school_id == sid)
    if domain:
        stmt = stmt.where(ApprovalRequest.domain == domain)
    if "setup.manage" not in rights:
        # Others see what they sent and what their role helps to decide.
        mine = {h.role_code for h in people.holders if h.user_id == actor.user_id}
        policies = [
            row.id
            for row in await db.scalars(select(ApprovalPolicy).where(ApprovalPolicy.school_id == sid))
            if actor.context_type == "staff" and (
                any(step.get("role_code") in mine for step in row.steps)
                or (row.domain in {"announcement", "inventory", "stock_writeoff", "asset_writeoff"} and "owner" in mine)
            )
        ]
        seen = [ApprovalRequest.requester_user_id == actor.user_id, ApprovalRequest.policy_id.in_(policies)]
        if "students.manage" in rights:
            seen.append(ApprovalRequest.target_type == "application")
        stmt = stmt.where(or_(*seen))
    stmt = stmt.order_by(case((ApprovalRequest.status == "pending", 0), else_=1), ApprovalRequest.created_at.desc())
    rows = await present(db, actor, list(await db.scalars(stmt.limit(SHOWN))), people=people, rights=rights)
    return [row for row in rows if row is not None]


async def present(
    db: AsyncSession,
    actor: TenantContext,
    requests: list[ApprovalRequest],
    *,
    people: People | None = None,
    rights: set[str] | None = None,
) -> list[s.ApprovalRequestSummary | None]:
    """Requests in words. None for one about a campus this person has no part in."""
    sid = actor.school_id
    people = people or await People.load(db, sid)
    rights = await _manages(db, actor) if rights is None else rights
    details = await describe_all(db, sid, requests)
    policies = {row.id: row for row in await db.scalars(select(ApprovalPolicy).where(ApprovalPolicy.school_id == sid))}
    active = {row.domain: row.id for row in policies.values() if row.is_active}
    decisions: dict[uuid.UUID, list[ApprovalDecision]] = defaultdict(list)
    for row in await db.scalars(
        select(ApprovalDecision)
        .where(ApprovalDecision.school_id == sid, ApprovalDecision.request_id.in_([r.id for r in requests]))
        .order_by(ApprovalDecision.created_at)
    ):
        decisions[row.request_id].append(row)
    ids = {r.requester_user_id for r in requests} | {d.actor_user_id for ds in decisions.values() for d in ds}
    names = {uid: name for uid, name in await db.execute(select(User.id, User.full_name).where(User.id.in_(ids)))}
    # An old request is not offered again once its record has a newer one.
    newest: dict[tuple[str, str], ApprovalRequest] = {}
    for req in sorted(requests, key=lambda r: r.created_at):
        newest[(req.target_type, req.target_id)] = req

    out: list[s.ApprovalRequestSummary | None] = []
    for req in requests:
        policy, about, decided = policies[req.policy_id], details[req.id], decisions[req.id]
        source, status = SOURCES.get(req.target_type), status_of(req)
        by_step = {d.step_order: d for d in decided}
        stages, reach = [], set()
        for number, step in enumerate(approval_steps(policy, req.target_type, req.payload), start=1):
            who = people.may_decide(step, about.campus_id, bool(source and source.school_wide))
            if req.target_type == "circular" or req.domain in {"inventory", "stock_writeoff", "asset_writeoff"}:
                who.pop(req.requester_user_id, None)
            reach |= set(who)
            done = by_step.get(number)
            stages.append(
                s.ApprovalStage(
                    step_order=number,
                    role_name=people.role_name(step),
                    approver_names=list(who.values()),
                    state=done.decision
                    if done
                    else ("current" if number == req.current_step else "later")
                    if status == "pending"
                    else "not_needed",
                    decided_by=names.get(done.actor_user_id) if done else None,
                    decided_at=done.created_at if done else None,
                    comment=done.comment if done else None,
                )
            )
        sent_it, manages = req.requester_user_id == actor.user_id, "setup.manage" in rights
        applications = req.target_type == "application" and "students.manage" in rights
        took_part = any(d.actor_user_id == actor.user_id for d in decided)
        if not (sent_it or about.for_user_id == actor.user_id or manages or applications or took_part or actor.user_id in reach):
            out.append(None)
            continue
        why, stuck = None, False
        if status == "pending":
            why = _why_not(req, policy, actor.user_id, people, about, decided)
            if actor.context_type != "staff":
                why = why or "Only school staff can decide this"
            everyone = {h.user_id for h in people.holders}
            stuck = all(_why_not(req, policy, user_id, people, about, decided) for user_id in everyone)
        if status == "pending" and not why and about.title == "Record no longer available":
            why = about.title
        out.append(
            s.ApprovalRequestSummary(
                id=req.id,
                domain=req.domain,
                target_type=req.target_type,
                target_id=req.target_id,
                target_version=req.target_version,
                policy_name=policy.name,
                requester_name=names.get(req.requester_user_id, "Former user"),
                sent_by_me=sent_it,
                title=about.title,
                facts=[s.ApprovalFact(label=label, value=value) for label, value in about.facts],
                current_step=req.current_step,
                total_steps=req.total_steps,
                stages=stages,
                status=status,
                can_decide=status == "pending" and why is None,
                can_return=bool(source and source.can_return),
                cannot_decide_reason=why,
                nobody_can_decide=stuck,
                can_resubmit=_can_resubmit(req, status, active, sent_it or manages)
                and newest[(req.target_type, req.target_id)] is req,
                expires_at=req.expires_at,
                created_at=req.created_at,
            )
        )
    return out


def _can_resubmit(req: ApprovalRequest, status: str, active: dict[str, uuid.UUID], entitled: bool) -> bool:
    """Late ones, and ones stuck under a rule the school has since replaced."""
    if not entitled or req.target_type not in SOURCES or req.target_type == "application" or req.domain not in active:
        return False
    return status == "expired" or (status == "pending" and active[req.domain] != req.policy_id)


async def resubmit(db: AsyncSession, actor: TenantContext, req: ApprovalRequest) -> ApprovalRequest:
    """Send it again under today's rule, as a new request, so the old one stays in the history."""
    await writable(db, actor.school_id)
    policy = await active_policy(db, actor.school_id, req.domain)
    entitled = req.requester_user_id == actor.user_id or "setup.manage" in await _manages(db, actor)
    if not entitled:
        raise HTTPException(403, "Only the person who sent this, or the school's managers, can send it again")
    if not _can_resubmit(req, status_of(req), {req.domain: policy.id} if policy else {}, entitled):
        raise HTTPException(409, "This request cannot be sent again")
    source = SOURCES[req.target_type]
    if not request_changes(req) and uuid.UUID(req.target_id) not in {w.id for w in await source.waiting(db, req.school_id)}:
        raise HTTPException(409, "The original record is no longer waiting for approval")
    if req.status == "pending":
        req.status = "expired" if status_of(req) == "expired" else "cancelled"
        await db.flush()
    return await open_request(
        db, actor, policy, req.target_type, req.target_id,
        version=req.target_version + 1, requester_user_id=req.requester_user_id, payload=req.payload,
    )  # fmt: skip


async def setup_options(db: AsyncSession, actor: TenantContext) -> s.ApprovalSetupOut:
    """Who can be chosen as an approver, and what waits in areas that have no rule yet."""
    people = await People.load(db, actor.school_id)
    roles = []
    rows = await db.execute(
        select(Role.code, Role.name, func.array_agg(RolePermission.permission_key))
        .join(RolePermission, and_(RolePermission.school_id == Role.school_id, RolePermission.role_id == Role.id))
        .where(Role.school_id == actor.school_id)
        .group_by(Role.id, Role.code, Role.name)
        .order_by(Role.name)
    )
    for code, name, keys in rows:
        permission = next((p for p in APPROVER_PERMISSIONS if p in keys), None)
        if permission:
            held = {h.user_id: h.name for h in people.holders if h.role_code == code}
            roles.append(
                s.ApproverRole(role_code=code, role_name=name, permission_key=permission, people=list(held.values()))
            )
    waiting: dict[str, int] = {}
    for source in SOURCES.values():
        if await active_policy(db, actor.school_id, source.domain) is None:
            count = len(await _unconnected(db, actor.school_id, source.target_type))
            waiting[source.domain] = waiting.get(source.domain, 0) + count
    return s.ApprovalSetupOut(roles=roles, waiting_without_rule={k: v for k, v in waiting.items() if v})


async def takes_part(db: AsyncSession, actor: TenantContext, roles: list[str]) -> bool:
    """Whether this person approves something or has sent something, so the menu can offer Approvals."""
    sent = select(ApprovalRequest.id).where(
        ApprovalRequest.school_id == actor.school_id, ApprovalRequest.requester_user_id == actor.user_id
    )
    if await db.scalar(sent.limit(1)):
        return True
    steps = await db.scalars(
        select(ApprovalPolicy.steps).where(
            ApprovalPolicy.school_id == actor.school_id, ApprovalPolicy.is_active.is_(True)
        )
    )
    return any(step.get("role_code") in roles for policy in steps for step in policy)
