"""Circulars: writing, publishing now or later, attachments, and who has confirmed reading them."""

import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.models import ApprovalRequest
from app.modules.approvals.service import active_policy, open_request, withdraw_request
from app.modules.communications.audience import (
    Places,
    Writer,
    parents_for,
    reader_of,
    require_writer,
    staff_for,
    writer_of,
)
from app.modules.communications.models import Circular, CircularAcknowledgement
from app.modules.communications.notices import tell, text, to_parents
from app.modules.communications.schemas import (
    AttachmentOut,
    CircularCreateRequest,
    CircularRecipientOut,
    CircularSummary,
    CircularUpdateRequest,
    RemindedOut,
)
from app.modules.files.download import file_response
from app.modules.files.models import StoredFile
from app.modules.guardians.models import Guardian
from app.modules.notifications.messages import drop_waiting_notices, send_notice

router = APIRouter()
Pair = tuple[AsyncSession, TenantContext]
NOBODY = Writer(False, set())
CONTENT = (
    "title", "body", "locale", "priority", "requires_acknowledgement", "audience", "campus_id", "section_ids",
    "attachment_ids", "publish_at",
)  # fmt: skip


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_shown(circ: Circular) -> bool:
    return circ.status == "published" and (circ.publish_at is None or circ.publish_at <= _now())


def _plain(value: Any) -> Any:
    """As it is kept inside an approval request."""
    if isinstance(value, list):
        return [str(v) for v in value]
    return value.isoformat() if isinstance(value, datetime) else str(value) if isinstance(value, uuid.UUID) else value


def fill(circ: Circular, values: dict[str, Any]) -> None:
    """Write new content on a circular, from a request or from what an approval request kept."""
    for name, value in values.items():
        if name in ("section_ids", "attachment_ids"):
            value = [uuid.UUID(str(v)) for v in dict.fromkeys(value)]
        elif name == "campus_id" and value:
            value = uuid.UUID(str(value))
        elif name == "publish_at" and isinstance(value, str):
            value = datetime.fromisoformat(value)
        setattr(circ, name, value)


async def publish(db: AsyncSession, actor: TenantContext, circ: Circular, *, changed: bool = False) -> None:
    """Show it to its readers, now or at its chosen time, and tell them. `changed` means they had it before."""
    circ.status = "published"
    if not changed and (circ.publish_at is None or circ.publish_at < _now()):
        circ.publish_at = _now()
    await db.flush()
    about = ("circular", circ.id)
    await drop_waiting_notices(db, circ.school_id, about)
    keys = ["circular_changed" if changed else "circular_new"]
    if circ.requires_acknowledgement:
        keys.append("confirm")
    await tell(
        db, actor, about, f"Urgent: {circ.title}" if circ.priority == "urgent" else circ.title, circ, circ.audience,
        *keys, at=circ.publish_at, leave_out=circ.created_by_user_id,
    )  # fmt: skip


async def _summaries(
    db: AsyncSession, actor: TenantContext, rows: list[Circular], student_id: uuid.UUID | None = None
) -> list[CircularSummary]:
    """Each circular as the signed-in person sees it. Whoever writes them also gets the counts."""
    sid = actor.school_id
    places, writer = await Places.load(db, sid), await writer_of(db, actor) if student_id is None else NOBODY
    reader = await reader_of(db, actor, student_id)
    file_ids = {f for c in rows for f in c.attachment_ids}
    files = {
        f.id: AttachmentOut(
            id=f.id, name=f.original_filename, content_type=f.detected_content_type, size_bytes=f.size_bytes
        )
        for f in await db.scalars(select(StoredFile).where(StoredFile.school_id == sid, StoredFile.id.in_(file_ids)))
    }  # fmt: skip
    versions = {c.id: c.version for c in rows}
    acks: dict[uuid.UUID, set[uuid.UUID]] = {c.id: set() for c in rows}
    for ack in await db.scalars(
        select(CircularAcknowledgement).where(
            CircularAcknowledgement.school_id == sid, CircularAcknowledgement.circular_id.in_(versions)
        )
    ):
        if ack.circular_version == versions[ack.circular_id]:
            acks[ack.circular_id].add(ack.guardian_id or ack.membership_id)
    me = await _me(db, actor, student_id)
    changing = set()
    if writer:
        changing = set(
            await db.scalars(
                select(ApprovalRequest.target_id).where(
                    ApprovalRequest.school_id == sid,
                    ApprovalRequest.target_type == "circular",
                    ApprovalRequest.status == "pending",
                    ApprovalRequest.expires_at > func.now(),
                )
            )
        )
    reached: dict[tuple, set[uuid.UUID]] = {}
    out = []
    for c in rows:
        people: set[uuid.UUID] = set()
        if writer and c.status != "cancelled":
            key = (c.audience, c.campus_id, tuple(c.section_ids), c.created_by_user_id)
            if key not in reached:
                parents, staff = await _recipients(db, c)
                reached[key] = {p.guardian.id for p in parents} | {p.membership_id for p in staff}
            people = reached[key]
        out.append(
            CircularSummary(
                id=c.id, school_id=sid, audience=c.audience, campus_id=c.campus_id, section_ids=c.section_ids,
                goes_to=places.label(c, c.audience), title=c.title, body=c.body, locale=c.locale,
                priority=c.priority, attachments=[files[f] for f in c.attachment_ids if f in files],
                requires_acknowledgement=c.requires_acknowledgement, version=c.version, status=c.status,
                published_at=(c.publish_at or c.created_at) if c.status == "published" else c.publish_at,
                scheduled=c.status == "published" and not is_shown(c),
                acknowledgement_count=len(acks[c.id] & people), recipient_count=len(people),
                acknowledged_by_me=bool(acks[c.id] & me),
                for_me=is_shown(c) and c.created_by_user_id != actor.user_id and reader.sees(c, c.audience),
                can_manage=writer.may(places, c),
                change_waiting=c.status == "published" and str(c.id) in changing, created_at=c.created_at,
            )
        )  # fmt: skip
    return out


async def _one(
    db: AsyncSession, actor: TenantContext, circ: Circular, student_id: uuid.UUID | None = None
) -> CircularSummary:
    await db.flush()
    await db.refresh(circ)
    return (await _summaries(db, actor, [circ], student_id))[0]


async def _me(db: AsyncSession, actor: TenantContext, student_id: uuid.UUID | None) -> set[uuid.UUID]:
    """The id a confirmation is kept under: the staff login, or the parent's record."""
    if actor.context_type == "staff" and student_id is None:
        return {actor.membership_id}
    return set(
        await db.scalars(
            select(Guardian.id).where(Guardian.school_id == actor.school_id, Guardian.user_id == actor.user_id)
        )
    )


async def _recipients(db: AsyncSession, circ: Circular):
    sid = circ.school_id
    parents = await parents_for(db, sid, circ) if circ.audience in ("everyone", "parents") else []
    return parents, await staff_for(db, sid, circ, circ.audience, circ.created_by_user_id)


@router.get("/circulars", response_model=list[CircularSummary], operation_id="listCirculars")
async def list_circulars(
    student_id: uuid.UUID | None = Query(default=None), pair: Pair = Depends(get_tenant_db)
) -> list[CircularSummary]:
    """A parent sees those for their children, or for one of them. Whoever writes circulars sees all."""
    db, actor = pair
    writes = student_id is None and bool(await writer_of(db, actor))
    stmt = select(Circular).where(Circular.school_id == actor.school_id)
    if not writes:
        stmt = stmt.where(
            Circular.status == "published", or_(Circular.publish_at.is_(None), Circular.publish_at <= func.now())
        )
    rows = list(await db.scalars(stmt.order_by(func.coalesce(Circular.publish_at, Circular.created_at).desc())))
    if not writes:
        reader = await reader_of(db, actor, student_id)
        rows = [c for c in rows if reader.sees(c, c.audience)]
    return await _summaries(db, actor, rows[:200], student_id)


async def _check_files(
    db: AsyncSession, actor: TenantContext, wanted: list[uuid.UUID], already: list[uuid.UUID]
) -> None:
    new = set(wanted) - set(already)
    if not new:
        return
    stmt = select(StoredFile.id).where(
        StoredFile.school_id == actor.school_id, StoredFile.id.in_(new), StoredFile.scan_status == "approved"
    )
    if not await has_permission(db, actor, "files.read") and not await has_permission(db, actor, "setup.manage"):
        # Attaching must not open a file this person could not read themselves.
        stmt = stmt.where(StoredFile.uploaded_by_user_id == actor.user_id)
    if len(set(await db.scalars(stmt))) != len(new):
        raise HTTPException(404, "An attached file was not found. Upload it again")


async def _audit(db: AsyncSession, actor: TenantContext, circ: Circular, action: str, **extra: Any) -> None:
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action=f"circular.{action}", target_type="circular", target_id=str(circ.id), revision=circ.version,
        metadata={"title": circ.title, **extra},
    )  # fmt: skip


async def _review_route(db, actor, places, *targets):
    from app.modules.planning.service import leadership_for_audiences

    policy = await active_policy(db, actor.school_id, "announcement")
    if policy is None:
        return None, {}
    role = await leadership_for_audiences(db, actor, {places.campus_of(t) for t in targets})
    if role == "owner":
        return None, {}
    if role == "principal":
        if not policy.steps[0].get("principal_requires_owner", True):
            return None, {}
        return policy, {"_circular_owner_review": True}
    return policy, {}


@router.post("/circulars", response_model=CircularSummary, status_code=201, operation_id="createCircular")
async def create_circular(body: CircularCreateRequest, pair: Pair = Depends(get_tenant_db)) -> CircularSummary:
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    places.check(body)
    writer.require(places, body)
    await _check_files(db, actor, body.attachment_ids, [])
    circ = Circular(school_id=actor.school_id, version=1, status="draft", created_by_user_id=actor.user_id)
    fill(circ, body.model_dump(include=set(CONTENT)))
    circ.title, circ.body = circ.title.strip(), circ.body.strip()
    db.add(circ)
    await db.flush()
    if not body.draft:
        policy, route = await _review_route(db, actor, places, circ)
        if policy is not None:
            circ.status = "pending_approval"  # nobody sees it until it is approved
            await open_request(db, actor, policy, "circular", circ.id, payload=route)
        else:
            await publish(db, actor, circ)
    await _audit(db, actor, circ, "created", status=circ.status)
    return await _one(db, actor, circ)


async def _find(db: AsyncSession, actor: TenantContext, circular_id: uuid.UUID) -> Circular:
    circ = await db.scalar(
        select(Circular)
        .where(Circular.school_id == actor.school_id, Circular.id == circular_id)
        .with_for_update()
    )
    if circ is None:
        raise HTTPException(404, "Circular not found")
    return circ


@router.patch("/circulars/{circular_id}", response_model=CircularSummary, operation_id="updateCircular")
async def update_circular(
    circular_id: uuid.UUID, body: CircularUpdateRequest, pair: Pair = Depends(get_tenant_db)
) -> CircularSummary:
    """Change a circular, or publish a draft. A change to a published one asks for a new confirmation."""
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    circ = await _find(db, actor, circular_id)
    writer.require(places, circ)
    if circ.status == "cancelled":
        raise HTTPException(409, "This circular was withdrawn. Write a new one")
    optional = ("campus_id", "publish_at")
    sent = body.model_dump(include=set(CONTENT), exclude_unset=True)
    sent = {k: v.strip() if k in ("title", "body") and v else v for k, v in sent.items() if v is not None or k in optional}
    if is_shown(circ):
        sent.pop("publish_at", None)  # it is already out
    changed = {k: v for k, v in sent.items() if v != getattr(circ, k)}
    after = CircularCreateRequest.model_construct(
        campus_id=changed.get("campus_id", circ.campus_id), section_ids=changed.get("section_ids", circ.section_ids)
    )
    places.check(after)
    writer.require(places, after)
    await _check_files(db, actor, changed.get("attachment_ids", []), circ.attachment_ids)

    policy, route = await _review_route(db, actor, places, circ, after)
    if circ.status == "published":
        if not changed:
            raise HTTPException(409, "Nothing was changed")
        if policy is not None:
            # Readers keep the old wording until the new one is approved.
            await open_request(
                db, actor, policy, "circular", circ.id, version=circ.version,
                payload=route | {k: _plain(v) for k, v in changed.items()},
            )  # fmt: skip
        else:
            await withdraw_request(db, actor, "circular", circ.id, "Replaced by direct publication")
            shown = is_shown(circ)
            fill(circ, changed)
            circ.version += 1
            await publish(db, actor, circ, changed=shown)
    else:
        await withdraw_request(db, actor, "circular", circ.id, "The announcement was changed")
        fill(circ, changed)
        if circ.status != "draft":
            circ.version += 1
        if body.draft:
            circ.status = "draft"
        elif policy is not None:
            circ.status = "pending_approval"
            await db.flush()
            await open_request(db, actor, policy, "circular", circ.id, version=circ.version, payload=route)
        else:
            await publish(db, actor, circ)
    await _audit(db, actor, circ, "changed", status=circ.status, fields=sorted(changed))
    return await _one(db, actor, circ)


@router.post("/circulars/{circular_id}/withdraw", response_model=CircularSummary, operation_id="withdrawCircular")
async def withdraw_circular(circular_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> CircularSummary:
    """Take it away from its readers. It stays in the list of whoever writes circulars."""
    db, actor = pair
    writer, places = await require_writer(db, actor), await Places.load(db, actor.school_id)
    circ = await _find(db, actor, circular_id)
    writer.require(places, circ)
    if circ.status == "cancelled":
        raise HTTPException(409, "This circular is already withdrawn")
    await withdraw_request(db, actor, "circular", circ.id, "The announcement was withdrawn")
    circ.status = "cancelled"
    await drop_waiting_notices(db, actor.school_id, ("circular", circ.id))
    await _audit(db, actor, circ, "withdrawn")
    return await _one(db, actor, circ)


async def _readable(
    db: AsyncSession, actor: TenantContext, circular_id: uuid.UUID, student_id: uuid.UUID | None
) -> Circular:
    """A circular the signed-in person has in front of them."""
    circ = await db.scalar(
        select(Circular).where(Circular.school_id == actor.school_id, Circular.id == circular_id)
    )
    if circ is None or not is_shown(circ) or not (await reader_of(db, actor, student_id)).sees(circ, circ.audience):
        raise HTTPException(404, "Circular not found")
    return circ


@router.post(
    "/circulars/{circular_id}/acknowledge", response_model=CircularSummary, operation_id="acknowledgeCircular"
)
async def acknowledge_circular(
    circular_id: uuid.UUID, student_id: uuid.UUID | None = Query(default=None), pair: Pair = Depends(get_tenant_db)
) -> CircularSummary:
    db, actor = pair
    circ = await _readable(db, actor, circular_id, student_id)
    kind = "membership_id" if actor.context_type == "staff" and student_id is None else "guardian_id"
    who = {kind: next(iter(await _me(db, actor, student_id)))}
    try:
        async with db.begin_nested():
            db.add(
                CircularAcknowledgement(
                    school_id=actor.school_id, circular_id=circ.id, circular_version=circ.version, **who
                )
            )
            await db.flush()
    except IntegrityError:
        pass  # confirmed before
    return await _one(db, actor, circ, student_id)


@router.get(
    "/circulars/{circular_id}/recipients",
    response_model=list[CircularRecipientOut],
    operation_id="listCircularRecipients",
)
async def list_circular_recipients(
    circular_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)
) -> list[CircularRecipientOut]:
    """Everyone it is for, with when they confirmed it. Those who have not come first."""
    db, actor = pair
    circ = await _managed(db, actor, circular_id)
    parents, staff = await _recipients(db, circ)
    at = await _confirmed(db, circ)
    out = [
        CircularRecipientOut(
            name=p.guardian.full_name, kind="parent", detail=", ".join(c.name for c in p.children),
            has_login=p.guardian.user_id is not None, acknowledged_at=at.get(p.guardian.id),
        )
        for p in parents
    ] + [
        CircularRecipientOut(
            name=p.name, kind="staff", detail=p.job or "Staff", has_login=True, acknowledged_at=at.get(p.membership_id)
        )
        for p in staff
    ]  # fmt: skip
    return sorted(out, key=lambda r: (r.acknowledged_at is not None, r.kind, r.name.casefold()))


async def _managed(db: AsyncSession, actor: TenantContext, circular_id: uuid.UUID) -> Circular:
    writer = await writer_of(db, actor)
    if not writer:
        raise HTTPException(403, "Permission denied")
    circ = await _find(db, actor, circular_id)
    writer.require(await Places.load(db, actor.school_id), circ)
    return circ


async def _confirmed(db: AsyncSession, circ: Circular) -> dict[uuid.UUID, datetime]:
    rows = await db.scalars(
        select(CircularAcknowledgement).where(
            CircularAcknowledgement.school_id == circ.school_id,
            CircularAcknowledgement.circular_id == circ.id,
            CircularAcknowledgement.circular_version == circ.version,
        )
    )
    return {row.guardian_id or row.membership_id: row.acknowledged_at for row in rows}


@router.post("/circulars/{circular_id}/remind", response_model=RemindedOut, operation_id="remindCircular")
async def remind_circular(circular_id: uuid.UUID, pair: Pair = Depends(get_tenant_db)) -> RemindedOut:
    """Write again to those who have not confirmed it."""
    db, actor = pair
    await require_writer(db, actor)
    circ = await _managed(db, actor, circular_id)
    if not is_shown(circ) or not circ.requires_acknowledgement:
        raise HTTPException(409, "Only a published circular that asks for confirmation can be reminded")
    parents, staff = await _recipients(db, circ)
    done = await _confirmed(db, circ)
    waiting = to_parents([p for p in parents if p.guardian.id not in done], "confirm")
    members = [p.membership_id for p in staff if p.membership_id not in done]
    await send_notice(
        db, actor.school_id, ("circular", circ.id), f"Reminder: {circ.title}",
        parents=waiting, staff=members, staff_body=text("confirm"),
    )  # fmt: skip
    await _audit(db, actor, circ, "reminded", people=len(waiting) + len(members))
    return RemindedOut(reminded=len(waiting) + len(members))


@router.get("/circulars/{circular_id}/attachments/{file_id}", operation_id="downloadCircularAttachment")
async def download_circular_attachment(
    circular_id: uuid.UUID,
    file_id: uuid.UUID,
    request: Request,
    student_id: uuid.UUID | None = Query(default=None),
    pair: Pair = Depends(get_tenant_db),
) -> Response:
    """Opens for everyone the circular is for, without any right to the school's other files."""
    db, actor = pair
    if student_id is None and await writer_of(db, actor):
        circ = await _managed(db, actor, circular_id)
    else:
        circ = await _readable(db, actor, circular_id, student_id)
    record = await db.scalar(
        select(StoredFile).where(
            StoredFile.school_id == actor.school_id, StoredFile.id == file_id, StoredFile.scan_status == "approved"
        )
    )
    if record is None or file_id not in circ.attachment_ids:
        raise HTTPException(404, "File not found")
    return file_response(record, request.app.state.settings)
