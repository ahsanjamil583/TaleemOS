"""The automatic notices of the calendar, circulars, trips and meetings, in the parent's language."""

import uuid
from collections.abc import Iterable
from datetime import date, datetime, time

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext
from app.modules.communications.audience import Parent, Target, parents_for, staff_for
from app.modules.notifications.messages import ParentNotice, send_notice

URDU_MONTHS = (
    "جنوری", "فروری", "مارچ", "اپریل", "مئی", "جون", "جولائی", "اگست", "ستمبر", "اکتوبر", "نومبر", "دسمبر",
)  # fmt: skip

TEXTS = {
    "event_new": ("{when}. See the school calendar.", "{when}۔ اسکول کا کیلنڈر دیکھیں۔"),
    "event_changed": ("This event was changed. It is now {when}.", "یہ پروگرام تبدیل ہو گیا ہے۔ اب {when}۔"),
    "event_cancelled": ("This event was cancelled. It was on {when}.", "یہ پروگرام منسوخ ہو گیا ہے۔ یہ {when} کو تھا۔"),
    "circular_new": ("There is a new circular from the school.", "اسکول کی طرف سے نیا سرکلر آیا ہے۔"),
    "circular_changed": ("This circular was changed. Please read it again.", "یہ سرکلر تبدیل ہوا ہے۔ دوبارہ پڑھ لیں۔"),
    "confirm": ("Please open it and confirm that you have read it.", "اسے کھول کر تصدیق کریں کہ آپ نے پڑھ لیا ہے۔"),
    "trip_new": ("A trip is planned on {when}. Please answer by {by}.", "{when} کو سیر کا پروگرام ہے۔ {by} تک جواب دیں۔"),
    "trip_changed": (
        "The trip details were changed. Please answer again by {by}.",
        "سیر کی تفصیل تبدیل ہوئی ہے۔ {by} تک دوبارہ جواب دیں۔",
    ),
    "trip_remind": ("The school is waiting for your answer. Please answer by {by}.", "اسکول کو آپ کے جواب کا انتظار ہے۔ {by} تک جواب دیں۔"),
    "trip_cancelled": ("This trip was cancelled. It was on {when}.", "یہ سیر منسوخ ہو گئی ہے۔ یہ {when} کو تھی۔"),
    "ptm_new": (
        "Parent-teacher meeting on {when}. Choose your time in the Family Portal.",
        "والدین اور اساتذہ کی ملاقات {when} کو ہے۔ فیملی پورٹل میں اپنا وقت چنیں۔",
    ),
    "ptm_cancelled": (
        "The parent-teacher meeting on {when} was cancelled.",
        "{when} کی والدین اور اساتذہ کی ملاقات منسوخ ہو گئی ہے۔",
    ),
    "slot_booked": ("Meeting for {child} with {teacher}: {when}.", "{child} کے لیے {teacher} سے ملاقات: {when}۔"),
    "slot_cancelled": (
        "The meeting for {child} with {teacher} on {when} was cancelled. Please choose another time.",
        "{child} کے لیے {teacher} سے {when} کی ملاقات منسوخ ہو گئی ہے۔ دوسرا وقت چنیں۔",
    ),
}  # fmt: skip


def _clock(value: time) -> str:
    return f"{value:%I:%M %p}".lstrip("0")


def _value(value: object, urdu: bool) -> str:
    """Dates and times in words. A tuple is (first day, last day, from, to), with None for what is not set."""
    if isinstance(value, date):
        return f"{value.day} {URDU_MONTHS[value.month - 1] if urdu else f'{value:%B}'} {value.year}"
    if isinstance(value, tuple):
        first, last, start, end = value
        day = _value(first, urdu) if last in (None, first) else f"{_value(first, urdu)} – {_value(last, urdu)}"
        return f"{day}, {_clock(start)}{f' – {_clock(end)}' if end else ''}" if start else day
    return str(value)


def text(key: str, language: str = "en", **values: object) -> str:
    urdu = language == "ur"
    return TEXTS[key][urdu].format(**{name: _value(value, urdu) for name, value in values.items()})


def to_parents(
    people: Iterable[Parent], *keys: str, student_id: uuid.UUID | None = None, **values: object
) -> list[ParentNotice]:
    return [
        ParentNotice(
            p.guardian.id,
            " ".join(text(key, p.guardian.preferred_language, **values) for key in keys),
            student_id,
        )
        for p in people
        if p.wants_messages
    ]


async def tell(
    db: AsyncSession,
    actor: TenantContext,
    about: tuple[str, object],
    subject: str,
    target: Target,
    audience: str,
    *keys: str,
    at: datetime | None = None,
    leave_out: uuid.UUID | None = None,
    **values: object,
) -> None:
    """Tell everyone a record is for. The person doing it is not told, unless `leave_out` names another."""
    sid = actor.school_id
    parents = await parents_for(db, sid, target) if audience in ("everyone", "parents") else []
    staff = await staff_for(db, sid, target, audience, leave_out or actor.user_id)
    await send_notice(
        db, sid, about, subject,
        parents=to_parents(parents, *keys, **values), staff=[p.membership_id for p in staff],
        staff_body=" ".join(text(key, **values) for key in keys), at=at,
    )  # fmt: skip
