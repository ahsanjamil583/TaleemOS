from collections import defaultdict
from datetime import timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import school_grants, writable
from app.core.idempotency import compute_request_hash, check_idempotency_receipt, store_idempotency_receipt
from app.core.tenancy import TenantContext, set_transaction_school_context
from app.modules.tenancy.models import Membership, School
from . import schemas as s
from .models import Enquiry, Intake, Website


async def public(slug: str, request: Request):
    async with request.app.state.db_session_factory() as db, db.begin():
        school = await db.scalar(select(School).where(School.slug == slug, School.status == "active"))
        if school:
            await set_transaction_school_context(db, school.id,
                use_runtime_role=request.app.state.settings.enforce_runtime_role)
            site = await db.get(Website, school.id)
            if site and site.published:
                if request.method != "GET":
                    await writable(db, school.id)
                yield db, school, site.published
                return
        raise HTTPException(404, "Page unavailable")


async def audit(db, school_id, actor: TenantContext | None, action, target):
    await record_audit_event(db, school_id=school_id, actor_user_id=actor.user_id if actor else None,
        actor_context="staff" if actor else "public", action=action,
        target_type=action.split(".")[0], target_id=str(target))


async def lock(db, value):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:value))"), {"value": str(value)})


def editor(site):
    return s.Editor(version=site.version, draft=site.draft, published=bool(site.published)) if site else s.Editor(
        version=0, draft=None, published=False)


async def save_site(db, actor, body):
    await lock(db, actor.school_id)
    site = await db.get(Website, actor.school_id)
    if body.expected_version != (site.version if site else 0):
        raise HTTPException(409, "Page changed. Reload before saving.")
    if isinstance(body, s.Draft):
        if not site:
            site = Website(school_id=actor.school_id, version=0)
            db.add(site)
        site.draft = body.content.model_dump()
        action = "website.draft"
    elif site:
        site.published = site.draft
        action = "website.publish"
    else:
        raise HTTPException(409, "Save a draft first")
    site.version += 1
    await audit(db, actor.school_id, actor, action, actor.school_id)
    return editor(site)


async def receipt(db: AsyncSession, sid: UUID, actor, request, key, body, operation):
    identity = str(actor.user_id) if actor else "public"
    digest = compute_request_hash(body)
    await lock(db, f"{sid}:{identity}:{operation}:{key}")
    prior = await db.scalar(select(Intake).where(Intake.school_id == sid, Intake.key == key,
                         Intake.operation == operation, Intake.actor == identity))
    if prior:
        if prior.digest != digest:
            raise HTTPException(409, "Submission key already used")
        return prior, True
    origin = None
    if not actor:
        host = request.client.host if request.client else "unknown"
        origin = sha256(f"{sid}:{host}:{request.app.state.settings.app_secret_key}".encode()).hexdigest()
        await lock(db, origin)
        count = await db.scalar(select(func.count()).select_from(Intake).where(
            Intake.school_id == sid, Intake.origin == origin,
            Intake.created_at >= func.now() - timedelta(minutes=1)))
        if count >= 10:
            raise HTTPException(429, "Please wait before submitting again")
    item = Intake(school_id=sid, actor=identity, key=key, digest=digest, operation=operation,
                  origin=origin, source=getattr(body, "source", "reception" if actor else "web"))
    db.add(item)
    await db.flush()
    return item, False


async def contact(db, sid, actor, request, key, body):
    item, replay = await receipt(db, sid, actor, request, key, body, "enquiry")
    if not replay:
        identity = compute_request_hash({"name": " ".join(body.name.casefold().split()),
                                         "phone": "".join(c for c in body.phone if c.isdigit())})
        await lock(db, f"{sid}:{identity}")
        lead = await db.scalar(select(Enquiry).where(Enquiry.school_id == sid,
                               Enquiry.identity_key == identity).with_for_update())
        if not lead:
            lead = Enquiry(school_id=sid, identity_key=identity, name=body.name, phone=body.phone)
            db.add(lead)
        else:
            lead.version += 1
        lead.consent = body.consent
        if not lead.consent:
            lead.follow_up = None
        await db.flush()
        item.enquiry_id, item.message = lead.id, body.message
        await audit(db, sid, actor, "enquiry.recorded", lead.id)
    return s.Reference(reference=item.id)


async def assign(db, actor, uid, body):
    lead = await db.scalar(select(Enquiry).where(Enquiry.school_id == actor.school_id,
                           Enquiry.id == uid).with_for_update())
    if not lead:
        raise HTTPException(404, "Enquiry unavailable")
    if lead.version != body.expected_version:
        raise HTTPException(409, "Enquiry changed. Reload first.")
    if body.owner_id and not await db.scalar(school_grants(("students.manage",)).where(
            Membership.school_id == actor.school_id, Membership.id == body.owner_id)):
        raise HTTPException(422, "Select an eligible officer")
    if body.follow_up and (not body.owner_id or not lead.consent or lead.stage == "enrolled"):
        raise HTTPException(422, "A callback requires an owner and consent before enrolment")
    lead.owner_id, lead.follow_up = body.owner_id, body.follow_up
    lead.version += 1
    await audit(db, actor.school_id, actor, "enquiry.assigned", uid)


async def queue(db, actor, mine, cursor):
    sid = actor.school_id
    officers = await db.execute(school_grants(("students.manage",)).where(Membership.school_id == sid))
    stmt = select(Enquiry).where(Enquiry.school_id == sid)
    if mine:
        stmt = stmt.where(Enquiry.owner_id == actor.membership_id, Enquiry.follow_up.is_not(None))
    if cursor:
        stmt = stmt.where(Enquiry.id > cursor)
    rows = (await db.scalars(stmt.order_by(Enquiry.id).limit(51))).all()
    notes = defaultdict(list)
    for r in await db.scalars(select(Intake).where(Intake.school_id == sid, Intake.operation == "enquiry",
            Intake.enquiry_id.in_([e.id for e in rows[:50]])).order_by(Intake.created_at)):
        notes[r.enquiry_id].append(s.Note(source=r.source, message=r.message, reference=r.id))
    total, applied, enrolled = (await db.execute(select(func.count(Enquiry.id),
        func.count().filter(Enquiry.stage.in_(["applied", "enrolled"])),
        func.count().filter(Enquiry.stage == "enrolled")).where(Enquiry.school_id == sid))).one()
    return s.Queue(officers=[s.Officer(id=i, name=n) for i,n in officers], total=total,
        applied=applied, enrolled=enrolled, next_cursor=rows[49].id if len(rows)>50 else None,
        items=[s.Lead(id=e.id, name=e.name, phone=e.phone, consent=e.consent, owner_id=e.owner_id,
               follow_up=e.follow_up, version=e.version, stage=e.stage, notes=notes[e.id]) for e in rows[:50]])


async def publish(db, actor, body, key):
    params = dict(school_id=actor.school_id, actor_user_id=actor.user_id, operation="website.publish",
                  idempotency_key=str(key), request_hash=compute_request_hash(body))
    prior = await check_idempotency_receipt(db, **params)
    if prior:
        return s.Editor.model_validate(prior.response_body)
    result = await save_site(db, actor, body)
    await store_idempotency_receipt(db, **params, response_status=200, response_body=result.model_dump())
    return result
