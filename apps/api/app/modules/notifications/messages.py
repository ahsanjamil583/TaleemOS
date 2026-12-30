"""Messages the school writes in its own words to parents and staff: in the app and, if chosen, by email.

One OutboxEvent holds the message as written. Each parent has one NotificationDelivery for the
portal and, when email was chosen, a second one for the email. Staff have the same two rows in
StaffMessageDelivery.
"""

import asyncio
import re
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import datetime, timedelta, timezone
from typing import Literal, NamedTuple
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.mailer import send_email, smtp_configured
from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db, set_transaction_school_context
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.models import ConsentHistory, GuardianPreference, NotificationDelivery, StaffMessageDelivery
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, School, User
from app.workers.models import OutboxEvent

PORTAL, EMAIL = "message", "message.email"
MESSAGE_PURPOSES = (PORTAL, EMAIL)
ATTENDANCE_PORTAL = ("attendance.portal_absence", "attendance.portal_correction")
# The name dates from when only parents could be written to. Messages already sent carry it.
MESSAGE_EVENT = "guardian.message"
# Written by the platform itself, for example when a circular is published. Shown with the messages.
NOTICE_EVENT = "school.notice"
# An email still waiting after this long was cut off, for example by a server restart.
STUCK_AFTER = timedelta(minutes=10)

router = APIRouter(prefix="/schools/{school_id}", tags=["notifications"])
# "all" means all parents, "staff" all staff, and "everyone" both.
Audience = Literal["everyone", "all", "section", "student", "staff", "teachers", "staff_member"]
TO_PARENTS = ("everyone", "all", "section", "student")
TO_STAFF = ("everyone", "staff", "teachers", "staff_member")
Delivery = NotificationDelivery | StaffMessageDelivery


class SendMessageRequest(BaseModel):
    audience: Audience
    section_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    membership_id: uuid.UUID | None = None
    subject: str | None = Field(default=None, max_length=200)
    body: str = Field(max_length=10_000)
    by_email: bool = False

    @field_validator("body")
    @classmethod
    def _not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Write a message first")
        return value.strip()


class MessageRecipientsOut(BaseModel):
    parents: int
    with_login: int
    staff: int
    with_email: int
    email_available: bool


class StaffRecipientOut(BaseModel):
    membership_id: uuid.UUID
    full_name: str
    job: str | None


class SentMessageOut(BaseModel):
    id: uuid.UUID
    subject: str | None
    body: str
    sent_to: str
    sent_at: datetime
    parents: int
    staff: int
    staff_read: int
    by_email: bool
    emails_sent: int
    emails_failed: int
    emails_waiting: int
    emails_can_retry: bool


class FamilyMessageOut(BaseModel):
    id: uuid.UUID
    subject: str | None
    body: str
    sent_at: datetime


class MyMessageOut(FamilyMessageOut):
    is_new: bool


class ReadMessagesRequest(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=100)


class StaffRecipient(NamedTuple):
    membership_id: uuid.UUID
    name: str
    email: str | None
    job: str | None


def fill_in(text: str, values: dict[str, str]) -> str:
    """Replace the words we know, such as {student_name}. Anything else in brackets stays as typed."""
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]), text)


def active_link(school_id: uuid.UUID):
    return (
        StudentGuardianLink.school_id == school_id,
        StudentGuardianLink.verification_status == "verified",
        StudentGuardianLink.revoked_at.is_(None),
        or_(StudentGuardianLink.expires_at.is_(None), StudentGuardianLink.expires_at > func.now()),
    )


async def _recipients(
    db: AsyncSession,
    school_id: uuid.UUID,
    audience: Audience,
    section_id: uuid.UUID | None,
    student_id: uuid.UUID | None,
) -> tuple[str, list[tuple[Guardian, list[str]]]]:
    """Who the message goes to, in words, and each parent once with their children's names."""
    stmt = (
        select(Guardian, Student.full_name)
        .join(StudentGuardianLink, StudentGuardianLink.guardian_id == Guardian.id)
        .join(Student, Student.id == StudentGuardianLink.student_id)
        .where(
            Guardian.school_id == school_id,
            Student.school_id == school_id,
            StudentGuardianLink.can_receive_alerts.is_(True),
            *active_link(school_id),
        )
        .order_by(Guardian.full_name, Guardian.id, Student.full_name)
    )
    if audience == "section":
        section = await db.scalar(select(Section).where(Section.school_id == school_id, Section.id == section_id))
        if section is None:
            raise HTTPException(status_code=404, detail="Choose a class first")
        label = f"Parents of {section.name} ({section.code})"
        stmt = stmt.where(
            Student.id.in_(
                select(Enrolment.student_id).where(
                    Enrolment.school_id == school_id,
                    Enrolment.section_id == section_id,
                    Enrolment.status == "active",
                    Enrolment.ends_on.is_(None),
                )
            )
        )
    elif audience == "student":
        student = await db.scalar(select(Student).where(Student.school_id == school_id, Student.id == student_id))
        if student is None:
            raise HTTPException(status_code=404, detail="Choose a student first")
        label = f"Parents of {student.full_name}"
        stmt = stmt.where(Student.id == student_id)
    else:
        label = "All parents"
    people: dict[uuid.UUID, tuple[Guardian, list[str]]] = {}
    for guardian, child in await db.execute(stmt):
        people.setdefault(guardian.id, (guardian, []))[1].append(child)
    return label, list(people.values())


async def find_staff(
    db: AsyncSession,
    sid: uuid.UUID,
    audience: Audience,
    membership_id: uuid.UUID | None = None,
    *,
    leave_out: uuid.UUID | None,
    campus_id: uuid.UUID | None = None,
    section_ids: Sequence[uuid.UUID] = (),
) -> tuple[str, list[StaffRecipient]]:
    """Active staff logins, without the user in `leave_out`. A staff record is not needed to be reached.

    With a campus, staff of another campus are left out. With classes, only their teachers are kept.
    """
    today = datetime.now(timezone.utc).astimezone(
        ZoneInfo(await db.scalar(select(School.timezone).where(School.id == sid)))
    ).date()  # fmt: skip
    stmt = (
        select(Membership.id, User.full_name, User.email, StaffProfile.full_name, StaffProfile.designation)
        .join(User, User.id == Membership.user_id)
        .outerjoin(
            StaffProfile, and_(StaffProfile.school_id == sid, StaffProfile.membership_id == Membership.id)
        )
        .where(
            Membership.school_id == sid,
            Membership.context_type == "staff",
            Membership.status == "active",
            User.account_state == "active",
            or_(StaffProfile.id.is_(None), StaffProfile.status == "active"),
        )
    )
    if leave_out is not None:
        stmt = stmt.where(Membership.user_id != leave_out)
    if campus_id is not None:
        stmt = stmt.where(or_(StaffProfile.campus_id.is_(None), StaffProfile.campus_id == campus_id))
    assigned = select(StaffProfile.membership_id).join(
        TeachingAssignment,
        and_(TeachingAssignment.school_id == sid, TeachingAssignment.staff_profile_id == StaffProfile.id),
    ).where(
        StaffProfile.school_id == sid,
        TeachingAssignment.revoked_at.is_(None),
        TeachingAssignment.starts_on <= today,
        or_(TeachingAssignment.ends_on.is_(None), TeachingAssignment.ends_on >= today),
    )  # fmt: skip
    if section_ids:
        stmt = stmt.where(Membership.id.in_(assigned.where(TeachingAssignment.section_id.in_(section_ids))))
    grants = await db.execute(
        select(RoleGrant.membership_id, Role.code, Role.name)
        .join(Role, and_(Role.school_id == sid, Role.id == RoleGrant.role_id))
        .where(
            RoleGrant.school_id == sid,
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
        .order_by(Role.name)
    )
    roles: dict[uuid.UUID, dict[str, str]] = {}
    for member, code, name in grants:
        roles.setdefault(member, {})[code] = name
    label = "All staff"
    if audience == "teachers":
        label = "All teachers"
        by_role = [member for member, held in roles.items() if "teacher" in held]
        stmt = stmt.where(or_(Membership.id.in_(by_role), Membership.id.in_(assigned)))
    elif audience == "staff_member":
        stmt = stmt.where(Membership.id == membership_id)
    people = [
        StaffRecipient(member, staff_name or user_name, email, ", ".join(roles.get(member, {}).values()) or job)
        for member, user_name, email, staff_name, job in await db.execute(stmt)
    ]
    people.sort(key=lambda p: p.name.casefold())
    if audience == "staff_member":
        if not people:
            raise HTTPException(status_code=404, detail="Choose a staff member first")
        label = people[0].name
    return label, people


async def _everyone_chosen(
    db: AsyncSession,
    tenant: TenantContext,
    audience: Audience,
    section_id: uuid.UUID | None,
    student_id: uuid.UUID | None,
    membership_id: uuid.UUID | None,
) -> tuple[str, list[tuple[Guardian, list[str]]], list[StaffRecipient]]:
    label, parents, staff = "", [], []
    if audience in TO_PARENTS:
        label, parents = await _recipients(db, tenant.school_id, audience, section_id, student_id)
    if audience in TO_STAFF:
        label, staff = await find_staff(db, tenant.school_id, audience, membership_id, leave_out=tenant.user_id)
    return "Everyone" if audience == "everyone" else label, parents, staff


async def _refused_email(db: AsyncSession, school_id: uuid.UUID) -> set[uuid.UUID]:
    """Parents whose latest recorded choice was to stop email. No choice on record is not a refusal."""
    history = await db.execute(
        select(ConsentHistory.guardian_id, ConsentHistory.consented)
        .where(ConsentHistory.school_id == school_id, ConsentHistory.channel == "email")
        .order_by(ConsentHistory.created_at)
    )
    latest = {guardian_id: consented for guardian_id, consented in history}
    return {guardian_id for guardian_id, consented in latest.items() if not consented}


async def _deliver_emails(
    app, school_id: uuid.UUID, emails: list[tuple[type[Delivery], uuid.UUID]], subject: str
) -> None:
    """Runs after the reply is sent. Each email's outcome is saved on its own."""
    settings = app.state.settings
    gate = asyncio.Semaphore(3)

    async def in_school(session: AsyncSession) -> None:
        await set_transaction_school_context(session, school_id, use_runtime_role=settings.enforce_runtime_role)

    async def one(table: type[Delivery], delivery_id: uuid.UUID) -> None:
        async with gate:
            async with app.state.db_session_factory() as db, db.begin():
                await in_school(db)
                row = await db.scalar(select(table).where(table.school_id == school_id, table.id == delivery_id))
                to, body = row.recipient_ref, row.rendered_body
            sent = await send_email(settings, to=to, subject=subject, body=body)
            async with app.state.db_session_factory() as db, db.begin():
                await in_school(db)
                row = await db.scalar(select(table).where(table.school_id == school_id, table.id == delivery_id))
                row.attempts += 1
                row.status = "delivered" if sent else "failed"
                row.delivered_at = datetime.now(timezone.utc) if sent else None
                row.last_error = None if sent else "The email could not be sent"

    await asyncio.gather(*(one(*email) for email in emails), return_exceptions=True)


def _email_subject(subject: str | None, school_name: str) -> str:
    # A line break here would be refused as an extra email header.
    return " ".join((subject or f"Message from {school_name}").split())


def _can_retry(row: Delivery) -> bool:
    return row.status == "failed" or (
        row.status == "pending" and row.updated_at < datetime.now(timezone.utc) - STUCK_AFTER
    )


async def _deliveries(
    db: AsyncSession, school_id: uuid.UUID, event_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[Delivery]]:
    rows: dict[uuid.UUID, list[Delivery]] = {event_id: [] for event_id in event_ids}
    for table in (NotificationDelivery, StaffMessageDelivery):
        for row in await db.scalars(
            select(table).where(table.school_id == school_id, table.outbox_event_id.in_(event_ids))
        ):
            rows[row.outbox_event_id].append(row)
    return rows


class ParentNotice(NamedTuple):
    guardian_id: uuid.UUID
    body: str
    # Set when it concerns one child only, so it is not shown under the parent's other children.
    student_id: uuid.UUID | None = None


async def send_notice(
    db: AsyncSession,
    school_id: uuid.UUID,
    about: tuple[str, object],
    subject: str,
    *,
    parents: Iterable[ParentNotice] = (),
    staff: Iterable[uuid.UUID] = (),
    staff_body: str = "",
    at: datetime | None = None,
) -> None:
    """Put an automatic notice among the messages of these parents and staff, in the app only.

    With a later `at` it stays hidden until then; `drop_waiting_notices` takes it back before that.
    """
    parents, staff = list(parents), list(staff)
    if not parents and not staff:
        return
    now = datetime.now(timezone.utc)
    # The database's own clock dates a notice shown at once, so it is never "in the future" when read.
    later = {"created_at": at} if at is not None and at > now else {}
    event = OutboxEvent(
        school_id=school_id, event_type=NOTICE_EVENT, aggregate_type=about[0], aggregate_id=str(about[1]),
        payload={"subject": subject}, status="delivered", delivered_at=now,
    )  # fmt: skip
    db.add(event)
    await db.flush()
    common = {
        "school_id": school_id, "outbox_event_id": event.id, "purpose": PORTAL, "status": "delivered",
        "attempts": 1, "delivered_at": later.get("created_at", now), **later,
    }  # fmt: skip
    for to in parents:
        db.add(
            NotificationDelivery(
                **common, guardian_id=to.guardian_id, student_id=to.student_id, channel="portal",
                recipient_ref="portal", rendered_body=to.body,
            )
        )  # fmt: skip
    for member in staff:
        db.add(StaffMessageDelivery(**common, membership_id=member, recipient_ref="app", rendered_body=staff_body))
    await db.flush()


async def drop_waiting_notices(db: AsyncSession, school_id: uuid.UUID, about: tuple[str, object]) -> None:
    """Take back notices about this record that nobody has been shown yet."""
    events = select(OutboxEvent.id).where(
        OutboxEvent.school_id == school_id,
        OutboxEvent.event_type == NOTICE_EVENT,
        OutboxEvent.aggregate_type == about[0],
        OutboxEvent.aggregate_id == str(about[1]),
    )
    for table in (NotificationDelivery, StaffMessageDelivery):
        await db.execute(
            delete(table).where(
                table.school_id == school_id, table.outbox_event_id.in_(events), table.created_at > func.now()
            )
        )


def _summary(event: OutboxEvent, rows: list[Delivery]) -> SentMessageOut:
    emails = Counter(row.status for row in rows if row.purpose == EMAIL)
    in_app = [row for row in rows if row.purpose == PORTAL]
    staff = [row for row in in_app if isinstance(row, StaffMessageDelivery)]
    return SentMessageOut(
        id=event.id,
        subject=event.payload["subject"],
        body=event.payload["body"],
        sent_to=event.payload["sent_to"],
        sent_at=event.created_at,
        parents=len(in_app) - len(staff),
        staff=len(staff),
        staff_read=sum(row.read_at is not None for row in staff),
        by_email=event.payload["by_email"],
        emails_sent=emails["delivered"],
        emails_failed=emails["failed"],
        emails_waiting=emails["pending"],
        emails_can_retry=any(row.purpose == EMAIL and _can_retry(row) for row in rows),
    )


@router.get("/messages/recipients", response_model=MessageRecipientsOut, operation_id="countMessageRecipients")
async def count_message_recipients(
    request: Request,
    audience: Audience = Query(),
    section_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    membership_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> MessageRecipientsOut:
    db, tenant = tenant_db
    _, people, staff = await _everyone_chosen(db, tenant, audience, section_id, student_id, membership_id)
    refused = await _refused_email(db, tenant.school_id)
    return MessageRecipientsOut(
        parents=len(people),
        with_login=sum(g.user_id is not None for g, _ in people),
        staff=len(staff),
        with_email=sum(bool(g.email) and g.id not in refused for g, _ in people) + sum(bool(p.email) for p in staff),
        email_available=smtp_configured(request.app.state.settings),
    )


@router.get("/messages/staff", response_model=list[StaffRecipientOut], operation_id="listStaffRecipients")
async def list_staff_recipients(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> list[StaffRecipientOut]:
    db, tenant = tenant_db
    _, people = await find_staff(db, tenant.school_id, "staff", leave_out=tenant.user_id)
    return [StaffRecipientOut(membership_id=p.membership_id, full_name=p.name, job=p.job) for p in people]


@router.post("/messages", response_model=SentMessageOut, status_code=201, operation_id="sendMessage")
async def send_message(
    body: SendMessageRequest,
    request: Request,
    background: BackgroundTasks,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SentMessageOut:
    db, tenant = tenant_db
    sid, settings = tenant.school_id, request.app.state.settings
    if body.by_email and not smtp_configured(settings):
        raise HTTPException(status_code=409, detail="Email is not set up on this server. Send it without email")
    label, people, staff = await _everyone_chosen(
        db, tenant, body.audience, body.section_id, body.student_id, body.membership_id
    )
    if not people and not staff:
        raise HTTPException(
            status_code=409,
            detail="No verified parent is linked here yet. Link and verify one on the Guardians page"
            if body.audience in TO_PARENTS
            else "No other staff member has a login here yet",
        )
    school = await db.scalar(select(School).where(School.id == sid))
    now = datetime.now(timezone.utc)
    subject = (body.subject or "").strip() or None
    event = OutboxEvent(
        school_id=sid,
        event_type=MESSAGE_EVENT,
        aggregate_type="school",
        aggregate_id=str(sid),
        payload={
            "subject": subject, "body": body.body, "sent_to": label, "by_email": body.by_email,
            "sender_user_id": str(tenant.user_id),
        },
        status="delivered",
        delivered_at=now,
    )  # fmt: skip
    db.add(event)
    await db.flush()

    refused = await _refused_email(db, sid) if body.by_email else set()
    today = f"{now.astimezone(ZoneInfo(school.timezone)):%d %B %Y}"
    words = {"school_name": school.name, "date": today, "portal_url": settings.public_app_url}
    rows: list[Delivery] = []
    for guardian, children in people:
        text = fill_in(body.body, {**words, "student_name": ", ".join(children)})
        common = {
            "school_id": sid,
            "outbox_event_id": event.id,
            "guardian_id": guardian.id,
            "student_id": body.student_id if body.audience == "student" else None,
        }
        rows.append(
            NotificationDelivery(
                **common, purpose=PORTAL, channel="portal", recipient_ref="portal", rendered_body=text,
                status="delivered", attempts=1, delivered_at=now,
            )
        )  # fmt: skip
        if body.by_email and guardian.email and guardian.id not in refused:
            rows.append(
                NotificationDelivery(
                    **common, purpose=EMAIL, channel="email", recipient_ref=guardian.email,
                    rendered_body=f"{text}\n\n{school.name}", status="pending",
                )
            )  # fmt: skip
    # A saved message for parents can name the student. Staff have no one student to name.
    staff_text = fill_in(body.body, {**words, "student_name": "the student"})
    for person in staff:
        common = {"school_id": sid, "outbox_event_id": event.id, "membership_id": person.membership_id}
        rows.append(
            StaffMessageDelivery(
                **common, purpose=PORTAL, recipient_ref="app", rendered_body=staff_text,
                status="delivered", attempts=1, delivered_at=now,
            )
        )  # fmt: skip
        if body.by_email and person.email:
            rows.append(
                StaffMessageDelivery(
                    **common, purpose=EMAIL, recipient_ref=person.email,
                    rendered_body=f"{staff_text}\n\n{school.name}", status="pending",
                )
            )  # fmt: skip
    db.add_all(rows)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="message.sent",
        target_type="outbox_event",
        target_id=str(event.id),
        metadata={"sent_to": label, "parents": len(people), "staff": len(staff), "by_email": body.by_email},
    )
    out = _summary(event, rows)
    emails = [(type(row), row.id) for row in rows if row.purpose == EMAIL]
    mail_subject = _email_subject(subject, school.name)
    # Saved now, because background work starts before the request's own transaction ends.
    await db.commit()
    if emails:
        background.add_task(_deliver_emails, request.app, sid, emails, mail_subject)
    return out


@router.get("/messages", response_model=list[SentMessageOut], operation_id="listSentMessages")
async def list_sent_messages(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> list[SentMessageOut]:
    db, tenant = tenant_db
    events = list(
        await db.scalars(
            select(OutboxEvent)
            .where(OutboxEvent.school_id == tenant.school_id, OutboxEvent.event_type == MESSAGE_EVENT)
            .order_by(OutboxEvent.created_at.desc())
            .limit(30)
        )
    )
    rows = await _deliveries(db, tenant.school_id, [event.id for event in events])
    return [_summary(event, rows[event.id]) for event in events]


@router.post("/messages/{message_id}/retry-emails", response_model=SentMessageOut, operation_id="retryMessageEmails")
async def retry_message_emails(
    message_id: uuid.UUID,
    request: Request,
    background: BackgroundTasks,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SentMessageOut:
    db, tenant = tenant_db
    sid = tenant.school_id
    # The lock makes a second press wait, and then find nothing left to send.
    event = await db.scalar(
        select(OutboxEvent)
        .where(OutboxEvent.school_id == sid, OutboxEvent.id == message_id, OutboxEvent.event_type == MESSAGE_EVENT)
        .with_for_update()
    )
    if event is None:
        raise HTTPException(status_code=404, detail="Message not found")
    rows = (await _deliveries(db, sid, [event.id]))[event.id]
    again = [row for row in rows if row.purpose == EMAIL and _can_retry(row)]
    if not again:
        raise HTTPException(status_code=409, detail="There is no failed email to send again")
    now = datetime.now(timezone.utc)
    for row in again:
        row.status, row.updated_at = "pending", now
    await db.flush()
    school_name = await db.scalar(select(School.name).where(School.id == sid))
    out = _summary(event, rows)
    emails = [(type(row), row.id) for row in again]
    mail_subject = _email_subject(event.payload["subject"], school_name)
    await db.commit()
    background.add_task(_deliver_emails, request.app, sid, emails, mail_subject)
    return out


def _own(tenant: TenantContext):
    if tenant.context_type != "staff":
        raise HTTPException(status_code=403, detail="Staff only")
    return (
        StaffMessageDelivery.school_id == tenant.school_id,
        StaffMessageDelivery.membership_id == tenant.membership_id,
        StaffMessageDelivery.purpose == PORTAL,
    )


@router.get("/messages/mine", response_model=list[MyMessageOut], operation_id="listMyMessages")
async def list_my_messages(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[MyMessageOut]:
    """What the school wrote to the signed-in staff member."""
    db, tenant = tenant_db
    rows = await db.execute(
        select(StaffMessageDelivery, OutboxEvent.payload)
        .join(OutboxEvent, OutboxEvent.id == StaffMessageDelivery.outbox_event_id)
        .where(*_own(tenant), OutboxEvent.school_id == tenant.school_id, StaffMessageDelivery.created_at <= func.now())
        .order_by(StaffMessageDelivery.created_at.desc())
        .limit(50)
    )
    return [
        MyMessageOut(
            id=row.id, subject=payload["subject"], body=row.rendered_body, sent_at=row.created_at,
            is_new=row.read_at is None,
        )
        for row, payload in rows
    ]  # fmt: skip


@router.post("/messages/mine/read", status_code=204, operation_id="markMyMessagesRead")
async def mark_my_messages_read(
    body: ReadMessagesRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> None:
    db, tenant = tenant_db
    await db.execute(
        update(StaffMessageDelivery)
        .where(*_own(tenant), StaffMessageDelivery.id.in_(body.ids), StaffMessageDelivery.read_at.is_(None))
        .values(read_at=datetime.now(timezone.utc))
    )


@router.get("/family/messages", response_model=list[FamilyMessageOut], operation_id="listFamilyMessages")
async def list_family_messages(
    student_id: uuid.UUID = Query(),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[FamilyMessageOut]:
    """The signed-in parent's own messages: general ones, and those about this child."""
    db, tenant = tenant_db
    guardian_id = await db.scalar(
        select(Guardian.id)
        .join(StudentGuardianLink, StudentGuardianLink.guardian_id == Guardian.id)
        .where(
            Guardian.school_id == tenant.school_id,
            Guardian.user_id == tenant.user_id,
            StudentGuardianLink.student_id == student_id,
            *active_link(tenant.school_id),
        )
    )
    if guardian_id is None:
        raise HTTPException(status_code=403, detail="Verified link required")
    rows = await db.execute(
        select(NotificationDelivery, OutboxEvent.payload)
        .join(OutboxEvent, OutboxEvent.id == NotificationDelivery.outbox_event_id)
        .where(
            NotificationDelivery.school_id == tenant.school_id,
            OutboxEvent.school_id == tenant.school_id,
            NotificationDelivery.guardian_id == guardian_id,
            or_(
                NotificationDelivery.purpose == PORTAL,
                and_(
                    NotificationDelivery.purpose.in_(ATTENDANCE_PORTAL),
                    select(Guardian.id).where(
                        Guardian.school_id == tenant.school_id, Guardian.id == guardian_id, Guardian.status == "active",
                    ).exists(),
                    select(StudentGuardianLink.id).where(
                        *active_link(tenant.school_id), StudentGuardianLink.student_id == student_id,
                        StudentGuardianLink.guardian_id == guardian_id, StudentGuardianLink.can_receive_alerts.is_(True),
                    ).exists(),
                    ~select(GuardianPreference.id).where(
                        GuardianPreference.school_id == tenant.school_id, GuardianPreference.guardian_id == guardian_id,
                        GuardianPreference.consent_portal.is_(False),
                    ).exists(),
                    NotificationDelivery.status == "delivered",
                    NotificationDelivery.channel == "portal",
                ),
            ),
            NotificationDelivery.created_at <= func.now(),
            or_(NotificationDelivery.student_id.is_(None), NotificationDelivery.student_id == student_id),
        )
        .order_by(NotificationDelivery.created_at.desc())
        .limit(20)
    )
    return [
        FamilyMessageOut(
            id=row.id, body=row.rendered_body, sent_at=row.created_at,
            subject=payload.get("subject_ur", payload["subject"]) if row.locale == "ur" else payload["subject"],
        )
        for row, payload in rows
    ]
