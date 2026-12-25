import hashlib
import hmac
import string
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.models import GuardianPreference, NotificationDelivery
from app.modules.setup.schemas import NotificationPolicyValue
from app.modules.students.models import Student
from app.workers.models import OutboxEvent

SENSITIVE_FIELDS = frozenset({"student_name", "marks", "balance", "medical_notes"})
ALLOWED_PLACEHOLDERS = frozenset(
    {
        "school_name",
        "student_name",
        "section_name",
        "date",
        "due_date",
        "amount",
        "balance",
        "marks",
        "status",
        "portal_url",
        "medical_notes",
    }
)


def extract_placeholders(text: str | None) -> set[str]:
    if not text:
        return set()
    fields: set[str] = set()
    try:
        for _, field_name, _, _ in string.Formatter().parse(text):
            if field_name is not None:
                cleaned = field_name.strip()
                if not cleaned or not cleaned.isidentifier():
                    raise ValueError(f"Invalid placeholder syntax: {{{field_name}}}")
                fields.add(cleaned)
    except ValueError:
        raise
    return fields


def validate_template_placeholders(
    subject: str | None, body: str, required_placeholders: list[str]
) -> list[str]:
    """Return list of validation errors; empty list means valid."""
    errors: list[str] = []
    try:
        used = extract_placeholders(subject) | extract_placeholders(body)
    except ValueError as exc:
        return [str(exc)]

    unknown = sorted(used - ALLOWED_PLACEHOLDERS)
    if unknown:
        errors.append(f"Unsupported placeholders: {', '.join(unknown)}")

    missing_required = sorted(set(required_placeholders) - used)
    if missing_required:
        errors.append(f"Missing required placeholders: {', '.join(missing_required)}")
    return errors


def is_channel_consented(prefs: GuardianPreference, channel: str) -> bool:
    return {
        "portal": prefs.consent_portal,
        "email": prefs.consent_email,
        "whatsapp": prefs.consent_whatsapp,
        "sms": prefs.consent_sms,
    }.get(channel, False)


def resolve_eligible_channel(
    prefs: GuardianPreference | None,
    policy: NotificationPolicyValue,
    requested_channel: str,
) -> tuple[str | None, str | None]:
    """Resolve an approved & consented channel, skipping opted-out channels even on fallback."""
    approved = set(policy.approved_channels)
    if prefs is None:
        if requested_channel in approved:
            return requested_channel, None
        return None, "channel_not_approved"

    candidates = [prefs.preferred_channel]
    if prefs.fallback_channel and prefs.fallback_channel not in candidates:
        candidates.append(prefs.fallback_channel)

    for ch in candidates:
        if ch in approved and is_channel_consented(prefs, ch):
            return ch, None

    return None, "opted_out_or_unapproved"


def is_within_quiet_hours(
    policy: NotificationPolicyValue,
    *,
    timezone_name: str = "Asia/Karachi",
    override_hhmm: str | None = None,
) -> bool:
    if override_hhmm:
        now_hhmm = override_hhmm
    else:
        now_hhmm = datetime.now(ZoneInfo(timezone_name)).strftime("%H:%M")

    start = policy.quiet_hours_start
    end = policy.quiet_hours_end
    if start <= end:
        return start <= now_hhmm < end
    return now_hhmm >= start or now_hhmm < end


def render_safe_text(
    text: str,
    variables: dict[str, str],
    *,
    locale: str,
    conceal_sensitive: bool,
) -> str:
    safe_vars = dict(variables)
    if conceal_sensitive:
        for field in SENSITIVE_FIELDS:
            if field in safe_vars:
                if field == "student_name":
                    safe_vars[field] = "اپنے بچے" if locale == "ur" else "your child"
                else:
                    safe_vars[field] = (
                        "[پورٹل میں دیکھیں]" if locale == "ur" else "[view in portal]"
                    )
    return text.format_map(safe_vars)


def compute_callback_signature(
    secret: str, provider_event_id: str, provider_ref: str, event_status: str
) -> str:
    msg = f"{provider_event_id}:{provider_ref}:{event_status}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_callback_signature(
    secret: str,
    signature: str | None,
    provider_event_id: str,
    provider_ref: str,
    event_status: str,
) -> bool:
    if not signature:
        return False
    expected = compute_callback_signature(secret, provider_event_id, provider_ref, event_status)
    return hmac.compare_digest(expected, signature.strip())


async def dispatch_pending_attendance_events(
    session: AsyncSession,
    school_id: uuid.UUID,
    policy: NotificationPolicyValue,
    *,
    timezone_name: str = "Asia/Karachi",
) -> dict[str, int]:
    """Process confirmed attendance outbox events into sandbox deliveries or cancellations."""
    now = datetime.now(timezone.utc)
    events = (
        await session.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.school_id == school_id,
                OutboxEvent.status == "pending",
                OutboxEvent.event_type.in_(
                    ("attendance.absence_detected", "attendance.absence_cancelled")
                ),
            )
            .order_by(OutboxEvent.created_at.asc())
        )
    ).all()

    processed = 0
    accepted = 0
    cancelled = 0
    corrections = 0

    for ev in events:
        payload = ev.payload or {}
        stu_id_raw = payload.get("student_id")
        if not stu_id_raw:
            ev.status = "delivered"
            ev.delivered_at = now
            processed += 1
            continue

        student_id = uuid.UUID(str(stu_id_raw))
        student = await session.scalar(
            select(Student).where(Student.school_id == school_id, Student.id == student_id)
        )
        # Training/rehearsal records (TS-088) must never trigger external messages
        if student is None or student.admission_no.startswith("TRAIN-"):
            ev.status = "delivered"
            ev.delivered_at = now
            processed += 1
            continue

        if ev.event_type == "attendance.absence_detected":
            if is_within_quiet_hours(policy, timezone_name=timezone_name):
                continue

            links = (
                await session.execute(
                    select(StudentGuardianLink, Guardian)
                    .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
                    .where(
                        StudentGuardianLink.school_id == school_id,
                        StudentGuardianLink.student_id == student_id,
                        StudentGuardianLink.verification_status == "verified",
                        StudentGuardianLink.revoked_at.is_(None),
                        StudentGuardianLink.can_receive_alerts.is_(True),
                        Guardian.school_id == school_id,
                    )
                )
            ).all()

            for link, guardian in links:
                if link.expires_at is not None and link.expires_at <= now:
                    continue
                prefs = await session.scalar(
                    select(GuardianPreference).where(
                        GuardianPreference.school_id == school_id,
                        GuardianPreference.guardian_id == guardian.id,
                    )
                )
                channel, _ = resolve_eligible_channel(prefs, policy, "portal")
                if channel is None:
                    continue

                existing_del = await session.scalar(
                    select(NotificationDelivery).where(
                        NotificationDelivery.school_id == school_id,
                        NotificationDelivery.outbox_event_id == ev.id,
                        NotificationDelivery.guardian_id == guardian.id,
                        NotificationDelivery.purpose == "attendance.absence",
                    )
                )
                if existing_del is not None:
                    continue

                locale = prefs.preferred_language if prefs else guardian.preferred_language
                body = (
                    "اسکول میں حاضری کی اطلاع درج ہوئی ہے۔ براہ کرم فیملی پورٹل دیکھیں۔"
                    if locale == "ur"
                    else "The school has recorded an attendance update. Please check the parent portal."
                )
                recipient = (
                    "SIMULATED_RECIPIENT"
                    if policy.use_simulated_recipients
                    else (guardian.phone or guardian.email or str(guardian.id))
                )
                delivery = NotificationDelivery(
                    school_id=school_id,
                    outbox_event_id=ev.id,
                    guardian_id=guardian.id,
                    student_id=student_id,
                    purpose="attendance.absence",
                    channel=channel,
                    locale=locale,
                    recipient_ref=recipient,
                    rendered_body=body,
                    status="accepted",
                    attempts=1,
                    max_attempts=3,
                )
                session.add(delivery)
                await session.flush()
                delivery.provider_ref = f"sbx-{delivery.id}"
                accepted += 1

            ev.status = "delivered"
            ev.delivered_at = now
            processed += 1

        elif ev.event_type == "attendance.absence_cancelled":
            prior = (
                await session.scalars(
                    select(NotificationDelivery).where(
                        NotificationDelivery.school_id == school_id,
                        NotificationDelivery.student_id == student_id,
                        NotificationDelivery.purpose == "attendance.absence",
                    )
                )
            ).all()
            for deliv in prior:
                if deliv.status == "pending":
                    deliv.status = "cancelled"
                    deliv.cancelled_at = now
                    cancelled += 1
                elif deliv.status in ("accepted", "delivered"):
                    corr_body = (
                        "اسکول نے حاضری کا اندراج اپ ڈیٹ کر دیا ہے۔ براہ کرم فیملی پورٹل دیکھیں۔"
                        if deliv.locale == "ur"
                        else "The school has updated an attendance entry. Please check the parent portal or contact the office."
                    )
                    corr = NotificationDelivery(
                        school_id=school_id,
                        outbox_event_id=ev.id,
                        guardian_id=deliv.guardian_id,
                        student_id=student_id,
                        purpose="attendance.correction",
                        channel=deliv.channel,
                        locale=deliv.locale,
                        recipient_ref=deliv.recipient_ref,
                        rendered_body=corr_body,
                        status="accepted",
                        attempts=1,
                        max_attempts=3,
                    )
                    session.add(corr)
                    await session.flush()
                    corr.provider_ref = f"sbx-{corr.id}"
                    corrections += 1

            ev.status = "delivered"
            ev.delivered_at = now
            processed += 1

    await session.flush()
    return {
        "processed_events": processed,
        "deliveries_accepted": accepted,
        "deliveries_cancelled": cancelled,
        "corrections_queued": corrections,
    }
