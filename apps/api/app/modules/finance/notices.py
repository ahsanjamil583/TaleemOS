"""Transactional fee notices. Delivery rechecks current access and preferences."""

import logging
import uuid
from collections import defaultdict
from datetime import date, datetime, UTC, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, or_

from app.core.mailer import send_email, smtp_configured
from app.core.outbox import enqueue_outbox_event
from app.core.tenancy import set_transaction_school_context
from app.modules.finance.models import FeePayment, FeeInvoice, FeePaymentSubmission
from app.modules.finance.schemas import PaymentSubmissionOut
from app.modules.finance.scope import fee_links, submission_campuses
from app.modules.guardians.models import Guardian, StudentGuardianLink as Link
from app.modules.notifications.messages import ParentNotice, send_notice
from app.modules.notifications.models import GuardianPreference
from app.modules.tenancy.models import Membership, RoleGrant, RolePermission, School
from app.workers.models import OutboxEvent

logger = logging.getLogger(__name__)


async def reviewers(db, sid, submission_id):
    campuses = (await submission_campuses(db, sid, [submission_id])).get(submission_id)
    grants = await db.execute(
        select(Membership.id, RoleGrant.campus_id)
        .join(RoleGrant, RoleGrant.membership_id == Membership.id)
        .join(RolePermission, RolePermission.role_id == RoleGrant.role_id)
        .where(
            Membership.school_id == sid,
            RoleGrant.school_id == sid,
            RolePermission.school_id == sid,
            Membership.status == "active",
            Membership.context_type == "staff",
            RolePermission.permission_key == "fees.collect",
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= date.today()),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= date.today()),
        )
    )
    by_member = defaultdict(set)
    for member, campus in grants:
        by_member[member].add(campus)
    return [mid for mid, allowed in by_member.items() if None in allowed or (campuses and campuses <= allowed)]


async def prepare(db, settings, row):
    sid = row.school_id
    submission = isinstance(row, PaymentSubmissionOut)
    if not submission and row.status != "confirmed":
        return []
    kind = "fee_submission" if submission else "fee_payment"
    if await db.scalar(
        select(OutboxEvent.id).where(
            OutboxEvent.school_id == sid,
            OutboxEvent.aggregate_type == kind,
            OutboxEvent.aggregate_id == str(row.id),
            or_(
                OutboxEvent.payload["fee_status"].as_string() == row.status,
                (OutboxEvent.payload["subject"].as_string() == "Fee payment confirmed") if not submission else False,
            ),
        )
    ):
        return []
    students = {a.student_id for a in row.allocations} if submission else {row.student_id}
    staff = []
    amount = f"PKR {row.amount_paisa // 100:,}.{row.amount_paisa % 100:02d}"
    if submission and row.status == "pending":
        subject = "Payment proof received"
        body = f"Your {amount} payment is awaiting verification."
        staff = await reviewers(db, sid, row.id)
    elif submission and row.status == "rejected":
        subject = "Payment proof needs attention"
        body = f"Your {amount} payment was not verified. {row.rejection_reason} Please check the Family Portal."
    else:
        receipts = (
            list(
                await db.scalars(
                    select(FeePayment.receipt_number).where(
                        FeePayment.school_id == sid, FeePayment.submission_id == row.id
                    )
                )
            )
            if submission
            else [row.receipt_number]
        )
        subject = "Fee payment confirmed"
        body = f"Payment of {amount} confirmed. Receipt: {', '.join(receipts)}. Download from the Family Portal."
    authorized = (
        fee_links(sid)
        .where(Link.student_id.in_(students))
        .with_only_columns(Link.guardian_id, Link.student_id, maintain_column_froms=True)
    )
    if submission:
        authorized = authorized.where(Link.guardian_id == row.guardian_id)
    recipients = defaultdict(set)
    for gid, student in await db.execute(authorized):
        recipients[gid].add(student)
    prefs = {
        pref.guardian_id: pref
        for pref in await db.scalars(
            select(GuardianPreference).where(
                GuardianPreference.school_id == sid, GuardianPreference.guardian_id.in_(list(recipients))
            )
        )
    }
    parents, ids = [], []
    for gid, linked in recipients.items():
        if linked != students:
            continue
        pref = prefs.get(gid)
        if not pref or pref.consent_portal:
            parents.append(
                ParentNotice(
                    gid,
                    "Check Fees in the Family Portal for details.",
                    next(iter(students)) if len(students) == 1 else None,
                )
            )
        if smtp_configured(settings) and (not pref or pref.consent_email):
            event = await enqueue_outbox_event(
                db,
                school_id=sid,
                event_type="finance.receipt_email",
                aggregate_type=kind,
                aggregate_id=str(row.id),
                payload={
                    "guardian": str(gid),
                    "students": [str(x) for x in students],
                    "subject": subject,
                    "body": body,
                    "fee_status": row.status,
                },
            )
            ids.append(event.id)
    await send_notice(
        db,
        sid,
        (kind, row.id),
        subject,
        parents=parents,
        staff=staff,
        staff_body="A new payment proof is waiting in Fees & Finance → Payment Verification.",
    )
    return ids


async def deliver(db, event, settings):
    sid, payload = event.school_id, event.payload
    gid = uuid.UUID(payload["guardian"])
    students = {uuid.UUID(x) for x in payload["students"]}
    if event.aggregate_type == "fee_submission":
        latest = await db.scalar(
            select(FeePaymentSubmission.status).where(
                FeePaymentSubmission.school_id == sid, FeePaymentSubmission.id == uuid.UUID(event.aggregate_id)
            )
        )
        if latest != payload["fee_status"]:
            return True
    elif event.aggregate_type == "fee_payment":
        latest = await db.scalar(
            select(FeePayment.status).where(FeePayment.school_id == sid, FeePayment.id == uuid.UUID(event.aggregate_id))
        )
        if latest != payload["fee_status"]:
            return True
    elif event.aggregate_type == "fee_invoice" and not await outstanding(db, event):
        return True
    current = set(await db.scalars(fee_links(sid).where(Link.guardian_id == gid, Link.student_id.in_(students))))
    if not students or current != students:
        return True
    consent = await db.scalar(
        select(GuardianPreference.consent_email).where(
            GuardianPreference.school_id == sid, GuardianPreference.guardian_id == gid
        )
    )
    email = await db.scalar(select(Guardian.email).where(Guardian.school_id == sid, Guardian.id == gid))
    if not email or consent is False:
        return True
    school = await db.scalar(select(School.name).where(School.id == sid))
    return smtp_configured(settings) and await send_email(
        settings, to=email, subject=f"{payload['subject']} — {school}", body=payload["body"]
    )


async def finish(db, request, row):
    settings = request.app.state.settings
    ids = await prepare(db, settings, row)
    await db.commit()
    # Try immediately after commit. The normal worker retries any pending email.
    for eid in ids:
        try:
            async with request.app.state.db_session_factory() as delivery_db:
                async with delivery_db.begin():
                    await set_transaction_school_context(delivery_db, row.school_id)
                    event = await delivery_db.scalar(
                        select(OutboxEvent)
                        .where(
                            OutboxEvent.id == eid,
                            OutboxEvent.school_id == row.school_id,
                            OutboxEvent.status == "pending",
                        )
                        .with_for_update(skip_locked=True)
                    )
                    if event and await deliver(delivery_db, event, settings):
                        event.status = "delivered"
                        event.delivered_at = datetime.now(UTC)
        except Exception as exc:
            logger.warning("Fee email awaiting retry (%s)", type(exc).__name__)


async def schedule_reminders(db, invoice, options, today):
    zone = ZoneInfo(await db.scalar(select(School.timezone).where(School.id == invoice.school_id)))
    for days, sign in ((options.reminder_days_before, -1), (options.reminder_days_after, 1)):
        if days is None:
            continue
        when = invoice.due_date + timedelta(days=sign * days)
        if when < today:
            continue
        event = await enqueue_outbox_event(
            db,
            school_id=invoice.school_id,
            event_type="finance.fee_reminder",
            aggregate_type="fee_invoice",
            aggregate_id=str(invoice.id),
            payload={},
        )
        event.next_attempt_at = datetime.combine(when, time(9), tzinfo=zone).astimezone(UTC)


async def outstanding(db, event):
    return await db.scalar(
        select(FeeInvoice).where(
            FeeInvoice.school_id == event.school_id,
            FeeInvoice.id == uuid.UUID(event.aggregate_id),
            FeeInvoice.status.in_(("issued", "partial")),
            FeeInvoice.paid_paisa < FeeInvoice.net_amount_paisa,
        )
    )


async def remind(db, event, settings):
    invoice = await outstanding(db, event)
    if not invoice:
        return
    sid = event.school_id
    authorized = (
        fee_links(sid)
        .where(Link.student_id == invoice.student_id)
        .with_only_columns(Link.guardian_id, maintain_column_froms=True)
    )
    rows = await db.execute(
        select(Guardian.id, GuardianPreference.consent_portal, GuardianPreference.consent_email)
        .outerjoin(
            GuardianPreference, (GuardianPreference.school_id == sid) & (GuardianPreference.guardian_id == Guardian.id)
        )
        .where(Guardian.school_id == sid, Guardian.id.in_(authorized))
    )
    parents = []
    message = f"A school fee due on {invoice.due_date} has an outstanding balance. Check Fees in the Family Portal."
    for gid, portal, email in rows:
        if portal is not False:
            parents.append(ParentNotice(gid, message, invoice.student_id))
        if email and smtp_configured(settings):
            await enqueue_outbox_event(
                db,
                school_id=sid,
                event_type="finance.receipt_email",
                aggregate_type="fee_invoice",
                aggregate_id=event.aggregate_id,
                payload={
                    "guardian": str(gid),
                    "students": [str(invoice.student_id)],
                    "subject": "Fee reminder",
                    "body": message,
                },
            )
    await send_notice(db, sid, ("fee_invoice", invoice.id), "Fee reminder", parents=parents)
