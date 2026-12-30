from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.finance import schemas as s
from app.modules.finance.models import (
    FeeInvoice,
    FeePayment,
    FinancialAccountTransfer,
    FinancialContribution,
    FinancialNumberSequence,
    SchoolPaymentAccount,
)
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Campus

DEFAULT_PREFIXES: dict[str, str] = {
    "receipt": "RCP",
    "challan": "CH",
    "payment_ref": "PAY",
    "funding_ref": "FND",
    "transfer_ref": "TRF",
    "salary_ref": "SAL",
}


async def next_sequence_number(
    db: AsyncSession,
    school_id: uuid.UUID,
    seq_type: str,
    year: int | None = None,
) -> str:
    """Atomically increment and format a school-scoped financial sequence number."""
    target_year = year or date.today().year
    await db.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"fin_seq:{school_id}:{seq_type}:{target_year}", 0)
            )
        )
    )
    seq = await db.scalar(
        select(FinancialNumberSequence)
        .where(
            FinancialNumberSequence.school_id == school_id,
            FinancialNumberSequence.seq_type == seq_type,
            FinancialNumberSequence.period_year == target_year,
        )
        .with_for_update()
    )
    if seq is None:
        prefix = DEFAULT_PREFIXES.get(seq_type, "FIN")
        seq = FinancialNumberSequence(
            school_id=school_id,
            seq_type=seq_type,
            period_year=target_year,
            prefix=prefix,
            last_value=0,
        )
        db.add(seq)
        await db.flush()
    # A manually entered historic number may be ahead of this sequence.
    from app.modules.payroll.models import SalaryPayment

    table, column = {
        "receipt": (FeePayment, FeePayment.receipt_number),
        "challan": (FeeInvoice, FeeInvoice.invoice_number),
        "payment_ref": (FeeInvoice, FeeInvoice.payment_reference),
        "funding_ref": (FinancialContribution, FinancialContribution.reference),
        "transfer_ref": (FinancialAccountTransfer, FinancialAccountTransfer.reference),
        "salary_ref": (SalaryPayment, SalaryPayment.reference),
    }[seq_type]
    while True:
        seq.last_value += 1
        number = f"{seq.prefix}-{target_year}-{seq.last_value:06d}"
        if not await db.scalar(select(table.id).where(table.school_id == school_id, column == number)):
            break
    await db.flush()
    return number


async def list_sequences(
    db: AsyncSession, school_id: uuid.UUID, year: int | None = None
) -> list[s.FinancialSequenceOut]:
    target_year = year or date.today().year
    rows = list(
        await db.scalars(
            select(FinancialNumberSequence)
            .where(
                FinancialNumberSequence.school_id == school_id,
                FinancialNumberSequence.period_year == target_year,
            )
            .order_by(FinancialNumberSequence.seq_type.asc())
        )
    )
    by_type = {r.seq_type: r for r in rows}
    out: list[s.FinancialSequenceOut] = []
    for seq_type in ("receipt", "challan", "payment_ref"):
        r = by_type.get(seq_type)
        out.append(
            s.FinancialSequenceOut(
                seq_type=seq_type,  # type: ignore[arg-type]
                period_year=target_year,
                prefix=r.prefix if r else DEFAULT_PREFIXES[seq_type],
                last_value=r.last_value if r else 0,
            )
        )
    return out


async def update_sequence_prefix(
    db: AsyncSession, actor: TenantContext, body: s.FinancialSequenceUpdate
) -> s.FinancialSequenceOut:
    target_year = body.period_year or date.today().year
    prefix = body.prefix.strip().upper()
    seq = await db.scalar(
        select(FinancialNumberSequence)
        .where(
            FinancialNumberSequence.school_id == actor.school_id,
            FinancialNumberSequence.seq_type == body.seq_type,
            FinancialNumberSequence.period_year == target_year,
        )
        .with_for_update()
    )
    if seq is None:
        seq = FinancialNumberSequence(
            school_id=actor.school_id,
            seq_type=body.seq_type,
            period_year=target_year,
            prefix=prefix,
            last_value=0,
        )
        db.add(seq)
    else:
        seq.prefix = prefix
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.sequence.updated",
        target_type="financial_number_sequence",
        target_id=str(seq.id),
        metadata={"seq_type": body.seq_type, "period_year": target_year, "prefix": prefix},
    )
    return s.FinancialSequenceOut(
        seq_type=seq.seq_type,  # type: ignore[arg-type]
        period_year=seq.period_year,
        prefix=seq.prefix,
        last_value=seq.last_value,
    )


def _account_to_out(acc: SchoolPaymentAccount) -> s.SchoolPaymentAccountOut:
    return s.SchoolPaymentAccountOut(
        id=acc.id,
        school_id=acc.school_id,
        campus_id=acc.campus_id,
        method_type=acc.method_type,
        label=acc.label,
        account_title=acc.account_title,
        bank_name=acc.bank_name,
        account_number=acc.account_number,
        iban=acc.iban,
        mobile_number=acc.mobile_number,
        instructions_en=acc.instructions_en,
        instructions_ur=acc.instructions_ur,
        qr_file_id=acc.qr_file_id,
        is_default=acc.is_default,
        is_active=acc.is_active,
        created_at=acc.created_at,
    )


async def list_payment_accounts(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    active_only: bool = False,
    allowed_campuses: set[uuid.UUID] | None = None,
) -> list[s.SchoolPaymentAccountOut]:
    stmt = select(SchoolPaymentAccount).where(SchoolPaymentAccount.school_id == school_id)
    if active_only:
        stmt = stmt.where(SchoolPaymentAccount.is_active.is_(True))
    if allowed_campuses is not None:
        stmt = stmt.where(
            or_(
                SchoolPaymentAccount.campus_id.is_(None),
                SchoolPaymentAccount.campus_id.in_(allowed_campuses),
            )
        )
    rows = list(
        await db.scalars(
            stmt.order_by(
                SchoolPaymentAccount.is_default.desc(),
                SchoolPaymentAccount.is_active.desc(),
                SchoolPaymentAccount.label.asc(),
            )
        )
    )
    return [_account_to_out(r) for r in rows]


async def create_payment_account(
    db: AsyncSession, actor: TenantContext, body: s.SchoolPaymentAccountCreate
) -> s.SchoolPaymentAccountOut:
    if body.campus_id is not None:
        campus = await db.scalar(
            select(Campus.id).where(
                Campus.school_id == actor.school_id, Campus.id == body.campus_id
            )
        )
        if campus is None:
            raise HTTPException(status_code=404, detail="Campus not found")

    if body.is_default:
        await db.execute(
            update(SchoolPaymentAccount)
            .where(
                SchoolPaymentAccount.school_id == actor.school_id,
                SchoolPaymentAccount.campus_id.is_not_distinct_from(body.campus_id),
            )
            .values(is_default=False)
        )

    acc = SchoolPaymentAccount(
        school_id=actor.school_id,
        campus_id=body.campus_id,
        method_type=body.method_type,
        label=body.label.strip(),
        account_title=body.account_title.strip(),
        bank_name=body.bank_name.strip() if body.bank_name else None,
        account_number=body.account_number.strip() if body.account_number else None,
        iban=body.iban.strip().upper() if body.iban else None,
        mobile_number=body.mobile_number.strip() if body.mobile_number else None,
        instructions_en=body.instructions_en.strip() if body.instructions_en else None,
        instructions_ur=body.instructions_ur.strip() if body.instructions_ur else None,
        qr_file_id=None,
        is_default=body.is_default,
        is_active=body.is_active,
        created_by_user_id=actor.user_id,
    )
    db.add(acc)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.payment_account.created",
        target_type="school_payment_account",
        target_id=str(acc.id),
        metadata={"method_type": acc.method_type, "label": acc.label},
    )
    return _account_to_out(acc)


async def update_payment_account(
    db: AsyncSession,
    actor: TenantContext,
    account_id: uuid.UUID,
    body: s.SchoolPaymentAccountUpdate,
) -> s.SchoolPaymentAccountOut:
    acc = await db.scalar(
        select(SchoolPaymentAccount).where(
            SchoolPaymentAccount.school_id == actor.school_id,
            SchoolPaymentAccount.id == account_id,
        )
    )
    if acc is None:
        raise HTTPException(status_code=404, detail="Payment account not found")

    if body.is_default is True:
        await db.execute(
            update(SchoolPaymentAccount)
            .where(
                SchoolPaymentAccount.school_id == actor.school_id,
                SchoolPaymentAccount.campus_id.is_not_distinct_from(
                    body.campus_id if body.campus_id is not None else acc.campus_id
                ),
                SchoolPaymentAccount.id != acc.id,
            )
            .values(is_default=False)
        )

    for field in (
        "campus_id",
        "label",
        "account_title",
        "bank_name",
        "account_number",
        "iban",
        "mobile_number",
        "instructions_en",
        "instructions_ur",
        "is_default",
        "is_active",
    ):
        val = getattr(body, field)
        if val is not None:
            if isinstance(val, str):
                val = val.strip().upper() if field == "iban" else val.strip()
            setattr(acc, field, val)

    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.payment_account.updated",
        target_type="school_payment_account",
        target_id=str(acc.id),
        metadata={"is_active": acc.is_active, "is_default": acc.is_default},
    )
    return _account_to_out(acc)


async def search_finance_students(
    db: AsyncSession, school_id: uuid.UUID, q: str = "", limit: int = 50, *, allowed=None
) -> list[s.FinanceStudentSearchItem]:
    """Search active students for fee collection/billing without requiring full directory permissions."""
    today = await db.scalar(select(school_day(school_id)))
    stmt = (
        select(Student, Enrolment, Section, ClassLevel)
        .outerjoin(
            Enrolment,
            and_(
                Enrolment.school_id == Student.school_id,
                Enrolment.student_id == Student.id,
                Enrolment.status == "active",
                Enrolment.starts_on <= today,
                or_(Enrolment.ends_on.is_(None), Enrolment.ends_on >= today),
            ),
        )
        .outerjoin(
            Section,
            and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id),
        )
        .outerjoin(
            ClassLevel,
            and_(ClassLevel.school_id == Section.school_id, ClassLevel.id == Section.class_level_id),
        )
        .where(Student.school_id == school_id, Student.current_status == "active")
    )
    if allowed is not None:
        stmt = stmt.where(Section.campus_id.in_(allowed))
    term = q.strip()
    if term:
        like = f"%{term}%"
        stmt = stmt.where(
            or_(Student.full_name.ilike(like), Student.admission_no.ilike(like))
        )
    rows = (
        await db.execute(stmt.order_by(Student.full_name.asc()).limit(min(max(limit, 1), 100)))
    ).all()
    seen: set[uuid.UUID] = set()
    items: list[s.FinanceStudentSearchItem] = []
    for stu, enr, sec, cls in rows:
        if stu.id in seen:
            continue
        seen.add(stu.id)
        sec_label = f"{cls.name} - {sec.name}" if cls and sec else (sec.name if sec else None)
        items.append(
            s.FinanceStudentSearchItem(
                id=stu.id,
                admission_no=stu.admission_no,
                full_name=stu.full_name,
                section_name=sec_label,
                roll_no=enr.roll_no if enr else None,
            )
        )
    return items

async def set_payment_qr(db, actor, account_id, settings, image):
    from app.modules.finance.submissions import store_finance_file

    account = await db.scalar(select(SchoolPaymentAccount).where(
        SchoolPaymentAccount.school_id == actor.school_id, SchoolPaymentAccount.id == account_id
    ).with_for_update())
    if account is None:
        raise HTTPException(404, "Receiving account not found")
    if image is None:
        account.qr_file_id = None
    else:
        stored = await store_finance_file(db, actor, settings, image)
        account.qr_file_id = stored.id
    await record_audit_event(db, school_id=actor.school_id, actor_user_id=actor.user_id,
        actor_context=actor.context_type, action="finance.payment_account.qr_updated",
        target_type="school_payment_account", target_id=str(account.id),
        metadata={"removed": image is None})
    await db.flush()
    return _account_to_out(account)
