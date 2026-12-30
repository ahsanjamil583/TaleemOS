import csv
import hashlib
import hmac
import io
import uuid
from datetime import UTC, date, datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.audit import record_audit_event
from app.core.policy import campuses_in_scope, has_permission, writable
from app.modules.finance.scope import campus_enrolments
from app.core.tenancy import TenantContext
from app.modules.approvals.service import active_policy, ask_approval
from app.modules.documents import designs
from app.modules.documents.service import _resolve_template_snapshot, build_letterhead, load_people
from app.modules.finance import schemas as s
from app.modules.finance.accounts_and_sequences import (
    list_payment_accounts,
    next_sequence_number,
)
from app.modules.finance.models import (
    BankSettlementLine,
    CashbookEntry,
    FeeAllocation,
    FeeConcession,
    FeeInvoice,
    FeeInvoiceLine,
    FeePayment,
    FeePaymentSubmission,
    FeePaymentSubmissionAllocation,
    FeeRule,
    FinancePeriod,
    PaymentIntent,
    PaymentProviderBinding,
    PaymentProviderEvent,
    SchoolPaymentAccount,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.imports.parser import sanitize_csv_cell
from app.modules.operations.models import TransportRoute
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Campus, School

EXPENSE_APPROVAL_THRESHOLD_PAISA = 500_000
PAKISTAN = timezone(timedelta(hours=5))


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _build_simple_pdf(title: str, lines: list[str]) -> bytes:
    """Render a multi-page PDF 1.4 document with zero external dependencies (BUG-06)."""
    lines_per_page = 42
    chunks = [lines[i : i + lines_per_page] for i in range(0, len(lines), lines_per_page)] or [[]]

    # Object numbering:
    # 1: Catalog, 2: Pages, 3: Font (/Helvetica)
    # Per page p (0-indexed): page_obj_id = 4 + p * 2, content_obj_id = 5 + p * 2
    font_obj_id = 3
    page_ids: list[int] = []
    page_objs: list[bytes] = []

    for page_idx, chunk in enumerate(chunks):
        page_obj_id = 4 + page_idx * 2
        content_obj_id = 5 + page_idx * 2
        page_ids.append(page_obj_id)

        ops = ["BT"]
        if page_idx == 0:
            ops.extend(["/F1 14 Tf", "40 780 Td", f"({_pdf_escape(title)}) Tj", "/F1 10 Tf", "0 -24 Td"])
        else:
            ops.extend(
                [
                    "/F1 10 Tf",
                    "40 780 Td",
                    f"({_pdf_escape(f'{title} (Page {page_idx + 1})')}) Tj",
                    "0 -20 Td",
                ]
            )
        for line in chunk:
            ops.append(f"({_pdf_escape(line)}) Tj")
            ops.append("0 -16 Td")
        ops.append("ET")
        stream = "\n".join(ops).encode("latin-1", errors="replace")

        page_objs.append(
            f"{page_obj_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Contents {content_obj_id} 0 R /Resources << /Font << /F1 {font_obj_id} 0 R >> >> >> endobj".encode(
                "ascii"
            )
        )
        page_objs.append(
            f"{content_obj_id} 0 obj << /Length {len(stream)} >> stream\n".encode("ascii")
            + stream
            + b"\nendstream endobj"
        )

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj",
        f"2 0 obj << /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >> endobj".encode("ascii"),
        b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj",
        *page_objs,
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj + b"\n")
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)


def _format_pkr(paisa: int) -> str:
    rupees = paisa // 100
    rem = abs(paisa) % 100
    return f"PKR {rupees:,}.{rem:02d}"


async def assert_period_open(db: AsyncSession, school_id: uuid.UUID, period_key: str) -> FinancePeriod:
    """Return the FinancePeriod row (creating if missing), raising 409 if closed."""
    row = await db.scalar(
        select(FinancePeriod).where(
            FinancePeriod.school_id == school_id,
            FinancePeriod.period_key == period_key,
        )
    )
    if row is None:
        row = FinancePeriod(
            school_id=school_id,
            period_key=period_key,
            opening_balance_paisa=0,
            status="open",
        )
        db.add(row)
        await db.flush()
    if row.status == "closed":
        raise HTTPException(
            status_code=409,
            detail=f"Finance period {period_key} is closed; reopen with authority and reason before editing",
        )
    return row


def compute_cashbook_totals(
    opening_balance_paisa: int, entries: list[CashbookEntry]
) -> tuple[int, int, int, int, int]:
    """Compute (receipts, other_income, expenses, refunds, closing) using integer paisa only."""
    receipts = sum(e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "receipt")
    other_income = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "other_income"
    )
    contributions = sum(
        e.amount_paisa
        for e in entries
        if e.status == "posted"
        and e.entry_type in ("opening_balance", "owner_contribution", "owner_loan")
    )
    transfers_in = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "transfer_in"
    )
    salary_reversals = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "salary_reversal"
    )
    expenses = sum(e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "expense")
    refunds = sum(e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "refund")
    transfers_out = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "transfer_out"
    )
    closing = (
        opening_balance_paisa
        + receipts
        + other_income
        + contributions
        + transfers_in
        + salary_reversals
        - expenses
        - refunds
        - transfers_out
    )
    return receipts, other_income, expenses, refunds, closing


def _ranges_overlap(a_from: date, a_to: date | None, b_from: date, b_to: date | None) -> bool:
    if a_to is not None and b_from > a_to:
        return False
    if b_to is not None and a_from > b_to:
        return False
    return True


def _format_period_label(period_key: str) -> str:
    try:
        yr, mo = period_key.split("-", 1)
        return date(int(yr), int(mo), 1).strftime("%B %Y")
    except Exception:
        return period_key


async def _check_rule_duplicates_and_overlaps(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    name: str,
    category: str,
    billing_frequency: str,
    class_level_id: uuid.UUID | None,
    student_id: uuid.UUID | None,
    amount_paisa: int,
    effective_from: date,
    effective_to: date | None,
    exclude_rule_id: uuid.UUID | None = None,
) -> list[str]:
    """Block exact duplicate active rules (409) and return overlap warning strings for similar rules."""
    stmt = select(FeeRule).where(FeeRule.school_id == school_id, FeeRule.is_active.is_(True))
    if exclude_rule_id is not None:
        stmt = stmt.where(FeeRule.id != exclude_rule_id)
    active_rules = list(await db.scalars(stmt))
    norm_name = name.strip().lower()
    warnings: list[str] = []
    for other in active_rules:
        if (
            other.category != category
            or other.class_level_id != class_level_id
            or other.student_id != student_id
        ):
            continue
        if not _ranges_overlap(effective_from, effective_to, other.effective_from, other.effective_to):
            continue
        if (
            other.name.strip().lower() == norm_name
            and other.billing_frequency == billing_frequency
            and other.amount_paisa == amount_paisa
        ):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"An active duplicate fee rule '{other.name}' with the same category, frequency, "
                    f"amount, and overlapping dates already exists."
                ),
            )
        warnings.append(
            f"Overlaps with active rule '{other.name}' ({other.category}, PKR {other.amount_paisa / 100:,.2f})."
        )
    return warnings


async def _fee_rule_reference_counts(
    db: AsyncSession, school_id: uuid.UUID, rule_ids: list[uuid.UUID]
) -> dict[uuid.UUID, dict[str, int]]:
    if not rule_ids:
        return {}
    out: dict[uuid.UUID, dict[str, int]] = {
        rid: {"invoice_lines": 0, "concessions": 0, "transport_routes": 0} for rid in rule_ids
    }
    for model, key in (
        (FeeInvoiceLine, "invoice_lines"),
        (FeeConcession, "concessions"),
        (TransportRoute, "transport_routes"),
    ):
        rows = (
            await db.execute(
                select(model.fee_rule_id, func.count(model.id))
                .where(model.school_id == school_id, model.fee_rule_id.in_(rule_ids))
                .group_by(model.fee_rule_id)
            )
        ).all()
        for rid, cnt in rows:
            if rid is not None and rid in out:
                out[rid][key] = int(cnt)
    return out


async def _hydrate_fee_rules(
    db: AsyncSession, school_id: uuid.UUID, rules: list[FeeRule]
) -> list[s.FeeRuleOut]:
    if not rules:
        return []
    rule_ids = [r.id for r in rules]
    class_ids = {r.class_level_id for r in rules if r.class_level_id is not None}
    student_ids = {r.student_id for r in rules if r.student_id is not None}
    class_map = (
        {
            cid: cname
            for cid, cname in (
                await db.execute(
                    select(ClassLevel.id, ClassLevel.name).where(
                        ClassLevel.school_id == school_id, ClassLevel.id.in_(class_ids)
                    )
                )
            ).all()
        }
        if class_ids
        else {}
    )
    stu_map = (
        {
            sid: sname
            for sid, sname in (
                await db.execute(
                    select(Student.id, Student.full_name).where(
                        Student.school_id == school_id, Student.id.in_(student_ids)
                    )
                )
            ).all()
        }
        if student_ids
        else {}
    )
    refs = await _fee_rule_reference_counts(db, school_id, rule_ids)
    active_all = [r for r in rules if r.is_active]

    out: list[s.FeeRuleOut] = []
    for r in rules:
        rc = refs.get(r.id, {})
        total_refs = sum(rc.values())
        overlaps: list[str] = []
        if r.is_active:
            for other in active_all:
                if other.id == r.id:
                    continue
                if (
                    other.category == r.category
                    and other.class_level_id == r.class_level_id
                    and other.student_id == r.student_id
                    and _ranges_overlap(r.effective_from, r.effective_to, other.effective_from, other.effective_to)
                ):
                    overlaps.append(
                        f"Overlaps with '{other.name}' (PKR {other.amount_paisa / 100:,.2f})"
                    )
        out.append(
            s.FeeRuleOut(
                id=r.id,
                school_id=r.school_id,
                name=r.name,
                category=r.category,
                billing_frequency=r.billing_frequency,
                class_level_id=r.class_level_id,
                class_level_name=class_map.get(r.class_level_id) if r.class_level_id else None,
                student_id=r.student_id,
                student_name=stu_map.get(r.student_id) if r.student_id else None,
                amount_paisa=r.amount_paisa,
                late_fee_paisa=r.late_fee_paisa,
                effective_from=r.effective_from,
                effective_to=r.effective_to,
                is_active=r.is_active,
                reference_count=total_refs,
                can_delete=(total_refs == 0),
                overlap_warnings=overlaps,
            )
        )
    return out


async def _lock_fee_rules(db: AsyncSession, school_id: uuid.UUID) -> None:
    """Serialize fee rule mutations per school to prevent concurrent duplicate active rules."""
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"fee_rules:{school_id}", 0)))
    )


async def create_fee_rule(db: AsyncSession, actor: TenantContext, body: s.FeeRuleCreate) -> s.FeeRuleOut:
    await writable(db, actor.school_id)
    await _lock_fee_rules(db, actor.school_id)
    if body.effective_to is not None and body.effective_to < body.effective_from:
        raise HTTPException(status_code=422, detail="Charge until date cannot precede charge from date")
    warnings: list[str] = []
    if body.is_active:
        warnings = await _check_rule_duplicates_and_overlaps(
            db,
            actor.school_id,
            name=body.name,
            category=body.category,
            billing_frequency=body.billing_frequency,
            class_level_id=body.class_level_id,
            student_id=body.student_id,
            amount_paisa=body.amount_paisa,
            effective_from=body.effective_from,
            effective_to=body.effective_to,
        )
    rule = FeeRule(school_id=actor.school_id, **{**body.model_dump(), "name": body.name.strip()})
    db.add(rule)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.fee_rule.created",
        target_type="fee_rule",
        target_id=str(rule.id),
        metadata={"name": rule.name, "amount_paisa": rule.amount_paisa, "category": rule.category},
    )
    out = (await _hydrate_fee_rules(db, actor.school_id, [rule]))[0]
    if warnings and not out.overlap_warnings:
        out.overlap_warnings = warnings
    return out


async def update_fee_rule(
    db: AsyncSession, actor: TenantContext, rule_id: uuid.UUID, body: s.FeeRuleUpdate
) -> s.FeeRuleOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_fee_rules(db, sid)
    rule = await db.scalar(
        select(FeeRule).where(FeeRule.school_id == sid, FeeRule.id == rule_id).with_for_update()
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Fee rule not found")

    prev = {
        "name": rule.name,
        "category": rule.category,
        "billing_frequency": rule.billing_frequency,
        "amount_paisa": rule.amount_paisa,
        "effective_from": str(rule.effective_from),
        "effective_to": str(rule.effective_to) if rule.effective_to else None,
    }
    new_name = body.name.strip() if body.name is not None else rule.name
    new_cat = body.category if body.category is not None else rule.category
    new_freq = body.billing_frequency if body.billing_frequency is not None else rule.billing_frequency
    new_amt = body.amount_paisa if body.amount_paisa is not None else rule.amount_paisa
    new_late = body.late_fee_paisa if body.late_fee_paisa is not None else rule.late_fee_paisa
    new_from = body.effective_from if body.effective_from is not None else rule.effective_from
    new_to = None if body.clear_effective_to else (body.effective_to if body.effective_to is not None else rule.effective_to)
    new_cls = None if body.clear_class_level else (body.class_level_id if body.class_level_id is not None else rule.class_level_id)
    new_stu = None if body.clear_student else (body.student_id if body.student_id is not None else rule.student_id)

    if new_to is not None and new_to < new_from:
        raise HTTPException(status_code=422, detail="Charge until date cannot precede charge from date")
    warnings: list[str] = []
    if rule.is_active:
        warnings = await _check_rule_duplicates_and_overlaps(
            db,
            sid,
            name=new_name,
            category=new_cat,
            billing_frequency=new_freq,
            class_level_id=new_cls,
            student_id=new_stu,
            amount_paisa=new_amt,
            effective_from=new_from,
            effective_to=new_to,
            exclude_rule_id=rule.id,
        )

    rule.name = new_name
    rule.category = new_cat
    rule.billing_frequency = new_freq
    rule.amount_paisa = new_amt
    rule.late_fee_paisa = new_late
    rule.effective_from = new_from
    rule.effective_to = new_to
    rule.class_level_id = new_cls
    rule.student_id = new_stu
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.fee_rule.updated",
        target_type="fee_rule",
        target_id=str(rule.id),
        metadata={
            "previous": prev,
            "updated": {
                "name": rule.name,
                "category": rule.category,
                "billing_frequency": rule.billing_frequency,
                "amount_paisa": rule.amount_paisa,
                "effective_from": str(rule.effective_from),
                "effective_to": str(rule.effective_to) if rule.effective_to else None,
            },
        },
    )
    out = (await _hydrate_fee_rules(db, sid, [rule]))[0]
    if warnings and not out.overlap_warnings:
        out.overlap_warnings = warnings
    return out


async def set_fee_rule_active(
    db: AsyncSession, actor: TenantContext, rule_id: uuid.UUID, is_active: bool
) -> s.FeeRuleOut:
    await writable(db, actor.school_id)
    sid = actor.school_id
    await _lock_fee_rules(db, sid)
    rule = await db.scalar(
        select(FeeRule).where(FeeRule.school_id == sid, FeeRule.id == rule_id).with_for_update()
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Fee rule not found")
    warnings: list[str] = []
    if is_active and not rule.is_active:
        warnings = await _check_rule_duplicates_and_overlaps(
            db,
            sid,
            name=rule.name,
            category=rule.category,
            billing_frequency=rule.billing_frequency,
            class_level_id=rule.class_level_id,
            student_id=rule.student_id,
            amount_paisa=rule.amount_paisa,
            effective_from=rule.effective_from,
            effective_to=rule.effective_to,
            exclude_rule_id=rule.id,
        )
    rule.is_active = is_active
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.fee_rule.activated" if is_active else "finance.fee_rule.deactivated",
        target_type="fee_rule",
        target_id=str(rule.id),
        metadata={"name": rule.name, "is_active": is_active},
    )
    out = (await _hydrate_fee_rules(db, sid, [rule]))[0]
    if warnings and not out.overlap_warnings:
        out.overlap_warnings = warnings
    return out


async def delete_fee_rule(db: AsyncSession, actor: TenantContext, rule_id: uuid.UUID) -> None:
    await writable(db, actor.school_id)
    sid = actor.school_id
    rule = await db.scalar(
        select(FeeRule).where(FeeRule.school_id == sid, FeeRule.id == rule_id).with_for_update()
    )
    if rule is None:
        raise HTTPException(status_code=404, detail="Fee rule not found")
    refs = (await _fee_rule_reference_counts(db, sid, [rule.id])).get(rule.id, {})
    total = sum(refs.values())
    if total > 0:
        parts = [f"{cnt} {k.replace('_', ' ')}" for k, cnt in refs.items() if cnt > 0]
        raise HTTPException(
            status_code=409,
            detail=(
                f"Cannot delete '{rule.name}' because it is referenced by {', '.join(parts)}. "
                f"Deactivate this rule instead to preserve historical records."
            ),
        )
    name = rule.name
    await db.delete(rule)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.fee_rule.deleted",
        target_type="fee_rule",
        target_id=str(rule_id),
        metadata={"name": name},
    )


async def list_fee_rules(
    db: AsyncSession, school_id: uuid.UUID, *, status_filter: str = "all"
) -> list[s.FeeRuleOut]:
    stmt = select(FeeRule).where(FeeRule.school_id == school_id)
    if status_filter == "active":
        stmt = stmt.where(FeeRule.is_active.is_(True))
    elif status_filter == "inactive":
        stmt = stmt.where(FeeRule.is_active.is_(False))
    rows = list(await db.scalars(stmt.order_by(FeeRule.is_active.desc(), FeeRule.effective_from.desc(), FeeRule.name.asc())))
    return await _hydrate_fee_rules(db, school_id, rows)


async def create_concession(
    db: AsyncSession, actor: TenantContext, body: s.FeeConcessionCreate
) -> FeeConcession:
    # With an approval rule nobody can grant a discount alone: it waits, and bills use it once approved.
    needs_approval = await active_policy(db, actor.school_id, "discount") is not None
    status = "pending" if needs_approval else body.status
    student = await db.scalar(
        select(Student.id)
        .where(Student.school_id == actor.school_id, Student.id == body.student_id)
        .with_for_update()
    )
    if student is None:
        raise HTTPException(404, "Student not found")
    if status == "pending":
        same = await db.scalar(
            select(FeeConcession.id)
            .where(
                FeeConcession.school_id == actor.school_id,
                FeeConcession.student_id == body.student_id,
                FeeConcession.fee_rule_id == body.fee_rule_id
                if body.fee_rule_id
                else FeeConcession.fee_rule_id.is_(None),
                FeeConcession.concession_type == body.concession_type,
                FeeConcession.amount_paisa == body.amount_paisa,
                FeeConcession.status == "pending",
            )
            .limit(1)
        )
        if same is not None:
            raise HTTPException(409, "The same discount is already waiting for approval")
    row = FeeConcession(
        school_id=actor.school_id,
        student_id=body.student_id,
        fee_rule_id=body.fee_rule_id,
        concession_type=body.concession_type,
        amount_paisa=body.amount_paisa,
        reason=body.reason,
        status=status,
        approved_by_user_id=actor.user_id if status == "approved" else None,
        created_by_user_id=actor.user_id,
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.concession.created",
        target_type="fee_concession",
        target_id=str(row.id),
    )
    if needs_approval:
        await ask_approval(db, actor, "discount", "fee_concession", row.id)
    return row


async def decide_concession(
    db: AsyncSession, actor: TenantContext, concession_id: uuid.UUID, approved: bool
) -> FeeConcession:
    row = await db.scalar(
        select(FeeConcession)
        .where(FeeConcession.school_id == actor.school_id, FeeConcession.id == concession_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Discount not found")
    if row.status != "pending":
        raise HTTPException(status_code=409, detail=f"This discount is already {row.status}")
    row.status = "approved" if approved else "rejected"
    row.approved_by_user_id = actor.user_id if approved else None
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"finance.concession.{row.status}",
        target_type="fee_concession",
        target_id=str(row.id),
    )
    return row


async def list_concessions(db: AsyncSession, school_id: uuid.UUID) -> list[FeeConcession]:
    rows = await db.scalars(
        select(FeeConcession)
        .where(FeeConcession.school_id == school_id)
        .order_by(FeeConcession.created_at.desc())
    )
    return list(rows)


def _select_applicable_rules(
    rules: list[FeeRule], student_id: uuid.UUID, class_level_id: uuid.UUID, target_date: date, include_admission: bool
) -> list[FeeRule]:
    matched = []
    for r in rules:
        if not r.is_active:
            continue
        if r.category == "admission" and not include_admission:
            continue
        if r.category != "admission" and include_admission:
            continue
        if r.effective_from > target_date:
            continue
        if r.effective_to is not None and r.effective_to < target_date:
            continue
        if r.student_id is not None and r.student_id != student_id:
            continue
        if r.class_level_id is not None and r.class_level_id != class_level_id:
            continue
        matched.append(r)
    return matched


async def preview_and_issue_billing_run(
    db: AsyncSession, actor: TenantContext, body: s.BillingRunRequest
) -> s.BillingRunResponse:
    sid = actor.school_id
    today = await db.scalar(select(school_day(sid)))
    stmt = (
        select(Enrolment, Student, Section, ClassLevel.name)
        .join(Student, and_(Student.school_id == Enrolment.school_id, Student.id == Enrolment.student_id))
        .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
        .join(ClassLevel, and_(ClassLevel.school_id == Enrolment.school_id, ClassLevel.id == Section.class_level_id))
        .where(
            Enrolment.school_id == sid,
            Enrolment.status == "active",
            Enrolment.starts_on <= today,
            or_(Enrolment.ends_on.is_(None), Enrolment.ends_on >= today),
            Student.current_status == "active",
        )
    )
    allowed = await campuses_in_scope(db, actor, "fees.collect")
    if allowed is not None:
        stmt = stmt.where(Section.campus_id.in_(allowed))
    if body.class_level_id:
        stmt = stmt.where(Section.class_level_id == body.class_level_id)
    if body.enrolment_id:
        stmt = stmt.where(Enrolment.id == body.enrolment_id)

    enrolments = (await db.execute(stmt)).all()
    all_rules = list(await db.scalars(select(FeeRule).where(FeeRule.school_id == sid)))
    all_concessions = list(
        await db.scalars(
            select(FeeConcession).where(FeeConcession.school_id == sid, FeeConcession.status == "approved")
        )
    )

    items: list[s.BillingPreviewItem] = []
    created_count = 0
    skipped_count = 0
    no_rule_count = 0
    total_subtotal = 0
    total_discount_sum = 0
    total_net = 0
    total_arrears_sum = 0
    period_label = _format_period_label(body.period_key)

    for enr, student, section, class_name in enrolments:
        existing_inv = await db.scalar(
            select(FeeInvoice).where(
                FeeInvoice.school_id == sid,
                FeeInvoice.enrolment_id == enr.id,
                FeeInvoice.period_key == body.period_key,
            )
        )
        if existing_inv is not None:
            skipped_count += 1
            frozen_lines = list(
                await db.scalars(
                    select(FeeInvoiceLine).where(
                        FeeInvoiceLine.school_id == sid,
                        FeeInvoiceLine.invoice_id == existing_inv.id,
                    )
                )
            )
            items.append(
                s.BillingPreviewItem(
                    student_id=student.id,
                    student_name=student.full_name,
                    enrolment_id=enr.id,
                    class_name=class_name,
                    section_name=section.name,
                    subtotal_paisa=existing_inv.subtotal_paisa,
                    discount_paisa=existing_inv.discount_paisa,
                    net_amount_paisa=existing_inv.net_amount_paisa,
                    prior_arrears_paisa=existing_inv.prior_arrears_paisa,
                    total_payable_paisa=existing_inv.net_amount_paisa + existing_inv.prior_arrears_paisa,
                    already_billed=True,
                    skip_reason=f"Already issued for {period_label}",
                    lines=[
                        s.BillingPreviewLineItem(
                            fee_rule_id=ln.fee_rule_id,
                            description=ln.description,
                            gross_paisa=ln.gross_paisa,
                            discount_paisa=ln.discount_paisa,
                            net_paisa=ln.net_paisa,
                        )
                        for ln in frozen_lines
                    ],
                )
            )
            continue

        rules = _select_applicable_rules(all_rules, student.id, section.class_level_id, body.due_date, False)
        if not rules:
            no_rule_count += 1
            items.append(
                s.BillingPreviewItem(
                    student_id=student.id,
                    student_name=student.full_name,
                    enrolment_id=enr.id,
                    class_name=class_name,
                    section_name=section.name,
                    subtotal_paisa=0,
                    discount_paisa=0,
                    net_amount_paisa=0,
                    prior_arrears_paisa=0,
                    total_payable_paisa=0,
                    already_billed=False,
                    skip_reason="No active fee rule applies for this date",
                    lines=[],
                )
            )
            continue

        prior_invoices = list(
            await db.scalars(
                select(FeeInvoice).where(
                    FeeInvoice.school_id == sid,
                    FeeInvoice.student_id == student.id,
                    FeeInvoice.period_key < body.period_key,
                    FeeInvoice.status.in_(["issued", "partial"]),
                )
            )
        )
        prior_arrears = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in prior_invoices)

        student_concessions = [c for c in all_concessions if c.student_id == student.id]
        used_concession_ids: set[uuid.UUID] = set()

        line_specs = []
        subtotal = 0
        total_discount = 0
        for rule in rules:
            gross = rule.amount_paisa
            discount = 0
            applied_conc_id: uuid.UUID | None = None
            for conc in student_concessions:
                if conc.id in used_concession_ids:
                    continue
                if conc.fee_rule_id is None or conc.fee_rule_id == rule.id:
                    discount = min(gross, conc.amount_paisa)
                    applied_conc_id = conc.id
                    used_concession_ids.add(conc.id)
                    break
            net = gross - discount
            subtotal += gross
            total_discount += discount
            line_specs.append((rule, gross, discount, net, applied_conc_id))

        net_amount = subtotal - total_discount
        already_billed = False

        if not body.dry_run:
            bill_year = body.due_date.year
            inv_num = await next_sequence_number(db, sid, "challan", bill_year)
            pay_ref = await next_sequence_number(db, sid, "payment_ref", bill_year)
            existing_inv = FeeInvoice(
                school_id=sid,
                student_id=student.id,
                enrolment_id=enr.id,
                invoice_number=inv_num,
                period_key=body.period_key,
                due_date=body.due_date,
                subtotal_paisa=subtotal,
                discount_paisa=total_discount,
                net_amount_paisa=net_amount,
                paid_paisa=0,
                prior_arrears_paisa=prior_arrears,
                payment_reference=pay_ref,
                status="issued",
            )
            db.add(existing_inv)
            await db.flush()
            for rule, gross, discount, net, conc_id in line_specs:
                db.add(
                    FeeInvoiceLine(
                        school_id=sid,
                        invoice_id=existing_inv.id,
                        enrolment_id=enr.id,
                        fee_rule_id=rule.id,
                        period_key=body.period_key,
                        description=rule.name,
                        concession_id=conc_id,
                        gross_paisa=gross,
                        discount_paisa=discount,
                        net_paisa=net,
                        paid_paisa=0,
                    )
                )
            await db.flush()
            if body.reminder_days_before is not None or body.reminder_days_after is not None:
                from app.modules.finance.notices import schedule_reminders

                await schedule_reminders(db, existing_inv, body, today)
            created_count += 1

        if not already_billed:
            total_subtotal += subtotal
            total_discount_sum += total_discount
            total_net += net_amount
            total_arrears_sum += prior_arrears
        items.append(
            s.BillingPreviewItem(
                student_id=student.id,
                student_name=student.full_name,
                enrolment_id=enr.id,
                class_name=class_name,
                section_name=section.name,
                subtotal_paisa=subtotal,
                discount_paisa=total_discount,
                net_amount_paisa=net_amount,
                prior_arrears_paisa=prior_arrears,
                total_payable_paisa=net_amount + prior_arrears,
                already_billed=already_billed,
                skip_reason=f"Already issued for {period_label}" if already_billed else None,
                lines=[
                    s.BillingPreviewLineItem(
                        fee_rule_id=rule.id,
                        description=rule.name,
                        gross_paisa=gross,
                        discount_paisa=discount,
                        net_paisa=net,
                    )
                    for rule, gross, discount, net, _ in line_specs
                ],
            )
        )

    if body.dry_run:
        to_issue = sum(1 for it in items if not it.already_billed and not it.skip_reason)
        if to_issue == 0 and skipped_count > 0:
            msg = f"All {skipped_count} eligible student(s) already have challans for {period_label}. No new challans will be created."
        elif to_issue == 0 and no_rule_count > 0:
            msg = f"No active fee rules apply to any eligible student for {period_label}."
        else:
            parts = [f"Ready to issue {to_issue} challan(s) for {period_label}"]
            if skipped_count > 0:
                parts.append(f"{skipped_count} already issued")
            if no_rule_count > 0:
                parts.append(f"{no_rule_count} without applicable fee rule")
            msg = ". ".join(parts) + "."
    else:
        if created_count == 0 and skipped_count > 0 and no_rule_count == 0:
            msg = f"All {skipped_count} student(s) already have challans for {period_label}. No duplicate challans were created."
        elif created_count == 0 and skipped_count == 0 and no_rule_count > 0:
            msg = f"No challans were issued for {period_label}: no active fee rules apply to {no_rule_count} eligible student(s)."
        else:
            parts = [f"Issued {created_count} challan(s) for {period_label}"]
            if skipped_count > 0:
                parts.append(f"{skipped_count} skipped (already issued)")
            if no_rule_count > 0:
                parts.append(f"{no_rule_count} skipped (no applicable fee rule)")
            msg = "; ".join(parts) + "."

    if not body.dry_run:
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor.user_id,
            actor_context=actor.context_type,
            action="finance.billing_run.issued",
            target_type="billing_run",
            target_id=body.period_key,
            metadata={"created": created_count, "skipped": skipped_count, "no_rule": no_rule_count},
        )

    return s.BillingRunResponse(
        period_key=body.period_key,
        dry_run=body.dry_run,
        invoices_created=created_count,
        invoices_skipped=skipped_count + no_rule_count,
        total_subtotal_paisa=total_subtotal,
        total_discount_paisa=total_discount_sum,
        total_net_paisa=total_net,
        total_prior_arrears_paisa=total_arrears_sum,
        total_payable_paisa=total_net + total_arrears_sum,
        message=msg,
        items=items,
    )


async def issue_admission_fee_hook(
    db: AsyncSession,
    actor: TenantContext,
    student_id: uuid.UUID,
    enrolment_id: uuid.UUID,
    section_id: uuid.UUID,
    admission_date: date,
) -> FeeInvoice | None:
    """Issue admission one-off charge on application conversion if an active admission rule exists."""
    sid = actor.school_id
    section = await db.scalar(
        select(Section).where(Section.school_id == sid, Section.id == section_id)
    )
    if section is None:
        return None
    rules = list(await db.scalars(select(FeeRule).where(FeeRule.school_id == sid)))
    adm_rules = _select_applicable_rules(rules, student_id, section.class_level_id, admission_date, True)
    if not adm_rules:
        return None

    period_key = f"ADM-{admission_date.strftime('%Y-%m')}"
    existing = await db.scalar(
        select(FeeInvoice).where(
            FeeInvoice.school_id == sid,
            FeeInvoice.enrolment_id == enrolment_id,
            FeeInvoice.period_key == period_key,
        )
    )
    if existing is not None:
        return existing

    subtotal = sum(r.amount_paisa for r in adm_rules)
    inv = FeeInvoice(
        school_id=sid,
        student_id=student_id,
        enrolment_id=enrolment_id,
        invoice_number=f"ADM-{str(enrolment_id)[:8].upper()}",
        period_key=period_key,
        due_date=admission_date,
        subtotal_paisa=subtotal,
        discount_paisa=0,
        net_amount_paisa=subtotal,
        paid_paisa=0,
        prior_arrears_paisa=0,
        status="issued",
    )
    db.add(inv)
    await db.flush()
    for r in adm_rules:
        db.add(
            FeeInvoiceLine(
                school_id=sid,
                invoice_id=inv.id,
                enrolment_id=enrolment_id,
                fee_rule_id=r.id,
                period_key=period_key,
                description=r.name,
                gross_paisa=r.amount_paisa,
                discount_paisa=0,
                net_paisa=r.amount_paisa,
                paid_paisa=0,
            )
        )
    await db.flush()
    return inv


async def list_invoices(
    db: AsyncSession,
    school_id: uuid.UUID,
    student_id: uuid.UUID | None = None,
    *,
    period_key: str | None = None,
    status_filter: str | None = None,
    q: str = "",
    allowed=None,
) -> list[s.FeeInvoiceOut]:
    stmt = (
        select(FeeInvoice, Student.full_name, Student.admission_no, ClassLevel.name, Section.name)
        .join(Student, and_(Student.school_id == school_id, Student.id == FeeInvoice.student_id))
        .outerjoin(Enrolment, and_(Enrolment.school_id == school_id, Enrolment.id == FeeInvoice.enrolment_id))
        .outerjoin(Section, and_(Section.school_id == school_id, Section.id == Enrolment.section_id))
        .outerjoin(ClassLevel, and_(ClassLevel.school_id == school_id, ClassLevel.id == Section.class_level_id))
        .where(FeeInvoice.school_id == school_id)
    )
    if allowed is not None:
        stmt = stmt.where(FeeInvoice.enrolment_id.in_(campus_enrolments(school_id, allowed)))
    if student_id:
        stmt = stmt.where(FeeInvoice.student_id == student_id)
    if period_key and period_key.strip() and period_key != "all":
        stmt = stmt.where(FeeInvoice.period_key == period_key.strip())
    if status_filter and status_filter.strip() and status_filter != "all":
        stmt = stmt.where(FeeInvoice.status == status_filter.strip())
    if q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Student.full_name.ilike(pat),
                Student.admission_no.ilike(pat),
                FeeInvoice.invoice_number.ilike(pat),
            )
        )
    inv_rows = (
        await db.execute(stmt.order_by(FeeInvoice.due_date.desc(), FeeInvoice.created_at.desc()))
    ).all()
    if not inv_rows:
        return []
    inv_ids = [inv.id for inv, *_ in inv_rows]
    lines = list(
        await db.scalars(
            select(FeeInvoiceLine).where(
                FeeInvoiceLine.school_id == school_id, FeeInvoiceLine.invoice_id.in_(inv_ids)
            )
        )
    )
    lines_by_inv: dict[uuid.UUID, list[s.FeeInvoiceLineOut]] = {}
    for ln in lines:
        lines_by_inv.setdefault(ln.invoice_id, []).append(
            s.FeeInvoiceLineOut(
                id=ln.id,
                fee_rule_id=ln.fee_rule_id,
                description=ln.description,
                gross_paisa=ln.gross_paisa,
                discount_paisa=ln.discount_paisa,
                net_paisa=ln.net_paisa,
                paid_paisa=ln.paid_paisa,
            )
        )
    return [
        s.FeeInvoiceOut(
            id=inv.id,
            school_id=inv.school_id,
            student_id=inv.student_id,
            student_name=sname or "",
            admission_no=adm or "",
            class_name=cname or "",
            section_name=sec_name or "",
            enrolment_id=inv.enrolment_id,
            invoice_number=inv.invoice_number,
            period_key=inv.period_key,
            due_date=inv.due_date,
            subtotal_paisa=inv.subtotal_paisa,
            discount_paisa=inv.discount_paisa,
            net_amount_paisa=inv.net_amount_paisa,
            paid_paisa=inv.paid_paisa,
            prior_arrears_paisa=inv.prior_arrears_paisa,
            payment_reference=inv.payment_reference,
            status=inv.status,
            lines=lines_by_inv.get(inv.id, []),
        )
        for inv, sname, adm, cname, sec_name in inv_rows
    ]


async def list_overdue_reminders(
    db: AsyncSession, school_id: uuid.UUID, as_of: date, *, allowed=None
) -> list[s.FeeReminderOut]:
    rows = (
        await db.execute(
            select(FeeInvoice, Student)
            .join(Student, and_(Student.school_id == FeeInvoice.school_id, Student.id == FeeInvoice.student_id))
            .where(
                FeeInvoice.school_id == school_id,
                FeeInvoice.status.in_(["issued", "partial"]),
                FeeInvoice.due_date < as_of,
                FeeInvoice.enrolment_id.in_(campus_enrolments(school_id, allowed)) if allowed is not None else True,
            )
            .order_by(FeeInvoice.due_date.asc())
        )
    ).all()
    out: list[s.FeeReminderOut] = []
    for inv, st in rows:
        bal = inv.net_amount_paisa - inv.paid_paisa
        if bal > 0:
            out.append(
                s.FeeReminderOut(
                    invoice_id=inv.id,
                    invoice_number=inv.invoice_number,
                    student_id=st.id,
                    student_name=st.full_name,
                    period_key=inv.period_key,
                    due_date=inv.due_date,
                    balance_due_paisa=bal,
                    days_overdue=(as_of - inv.due_date).days,
                )
            )
    return out


def _month_name(period_key: str) -> str:
    """'2027-04' reads as 'April 2027'; other periods are shown as they are."""
    try:
        return f"{datetime.strptime(period_key, '%Y-%m'):%B %Y}"
    except ValueError:
        return period_key


async def render_challan_pdf(db: AsyncSession, school_id: uuid.UUID, invoice_id: uuid.UUID) -> bytes:
    inv = await db.scalar(
        select(FeeInvoice).where(FeeInvoice.school_id == school_id, FeeInvoice.id == invoice_id)
    )
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    student = await db.scalar(select(Student).where(Student.school_id == school_id, Student.id == inv.student_id))
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    lines = await db.scalars(
        select(FeeInvoiceLine)
        .where(FeeInvoiceLine.school_id == school_id, FeeInvoiceLine.invoice_id == inv.id)
        .order_by(FeeInvoiceLine.gross_paisa.desc(), FeeInvoiceLine.description, FeeInvoiceLine.id)
    )
    # Earlier challans may have been paid since this one was issued; never ask for that money again.
    still_open = await db.scalar(
        select(func.coalesce(func.sum(FeeInvoice.net_amount_paisa - FeeInvoice.paid_paisa), 0)).where(
            FeeInvoice.school_id == school_id,
            FeeInvoice.student_id == inv.student_id,
            FeeInvoice.id != inv.id,
            FeeInvoice.created_at <= inv.created_at,
            FeeInvoice.status.in_(["issued", "partial"]),
        )
    )
    bill = designs.Challan(
        month=_month_name(inv.period_key),
        due=inv.due_date,
        lines=[(line.description, line.gross_paisa) for line in lines],
        discount=inv.discount_paisa,
        arrears=0 if inv.status == "void" else min(inv.prior_arrears_paisa, int(still_open)),
        paid=inv.paid_paisa,
        status=inv.status,
    )
    _, _, logo_url, header, signer, wording = await _resolve_template_snapshot(db, school_id, "challan")
    head = await build_letterhead(db, school_id, "challan", header, signer, logo_url, wording)
    head.number = (
        f"{inv.invoice_number} (Ref: {inv.payment_reference})"
        if inv.payment_reference
        else inv.invoice_number
    )
    campus = await db.scalar(select(Section.campus_id).join(Enrolment, Enrolment.section_id == Section.id)
                             .where(Enrolment.id == inv.enrolment_id, Enrolment.school_id == school_id,
                                    Section.school_id == school_id))
    active_accounts = await list_payment_accounts(db, school_id, active_only=True,
                                                   allowed_campuses={campus} if campus else set())
    if active_accounts:
        acc_notes = " | ".join(
            f"{a.label}: {a.account_number or a.iban or a.mobile_number or a.account_title}"
            for a in active_accounts[:2]
        )
        head.wording = f"Pay via: {acc_notes}" + (f" • {head.wording}" if head.wording else "")
    head.issued = inv.created_at.astimezone(PAKISTAN).date()
    person = (await load_people(db, school_id, [student]))[student.id]
    return await run_in_threadpool(designs.challan, head, person, bill)


def allocate_amount_to_lines(
    open_lines: list[tuple[FeeInvoice, FeeInvoiceLine]], amount_paisa: int
) -> list[tuple[FeeInvoice, FeeInvoiceLine, int]]:
    """Deterministic allocation: oldest due date / arrears first using integer paisa."""
    total_open = sum(max(0, ln.net_paisa - ln.paid_paisa) for _, ln in open_lines)
    if amount_paisa > total_open:
        raise HTTPException(
            status_code=409,
            detail=f"Over-allocation rejected: payment {amount_paisa} exceeds open balance {total_open}",
        )
    remaining = amount_paisa
    allocs: list[tuple[FeeInvoice, FeeInvoiceLine, int]] = []
    for inv, ln in open_lines:
        if remaining <= 0:
            break
        line_open = max(0, ln.net_paisa - ln.paid_paisa)
        if line_open <= 0:
            continue
        take = min(remaining, line_open)
        allocs.append((inv, ln, take))
        remaining -= take
    return allocs


async def reserve_reference(db, sid, account, reference, *, exclude=None):
    ref = (reference or "").strip().upper()
    if not ref:
        raise HTTPException(422, "Enter a transaction reference or cheque number")
    # An unassigned account must not be usable to repeat an already identified transfer.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"fee:{sid}:{ref}", 0))))
    stmt = select(FeePayment.id).where(
        FeePayment.school_id == sid, FeePayment.status.in_(("confirmed", "pending_clearance")),
        func.upper(func.trim(func.coalesce(FeePayment.reference, FeePayment.cheque_number))) == ref,
    )
    if account:
        stmt = stmt.where(or_(FeePayment.receiving_account_id == account, FeePayment.receiving_account_id.is_(None)))
    if exclude:
        stmt = stmt.where(FeePayment.id != exclude)
    if await db.scalar(stmt.limit(1)):
        raise HTTPException(409, "This transaction is already recorded")
    return ref


async def collect_payment_with_lock(
    db: AsyncSession, actor: TenantContext, body: s.PaymentCreateRequest
) -> s.FeePaymentOut:
    sid = actor.school_id
    period_key = body.payment_date.strftime("%Y-%m")
    await assert_period_open(db, sid, period_key)

    allowed = await campuses_in_scope(db, actor, "fees.collect") if actor.context_type == "staff" else None
    if body.campus_id is not None:
        if allowed is not None and body.campus_id not in allowed:
            raise HTTPException(403, "Campus access denied")
        allowed = {body.campus_id}
    if body.receiving_account_id is not None:
        acc = await db.scalar(
            select(SchoolPaymentAccount).where(
                SchoolPaymentAccount.school_id == sid,
                SchoolPaymentAccount.id == body.receiving_account_id,
            )
        )
        if acc is None or not acc.is_active:
            raise HTTPException(404, "Active receiving account not found")
        if acc.campus_id is not None:
            if allowed is not None and acc.campus_id not in allowed:
                raise HTTPException(403, "Campus access denied")
            allowed = {acc.campus_id}
    if allowed is not None:
        if not await db.scalar(select(Enrolment.id).where(
            Enrolment.id.in_(campus_enrolments(sid, allowed)), Enrolment.student_id == body.student_id
        )):
            raise HTTPException(403, "Student outside payment scope")
        if len(allowed) == 1:
            body.campus_id = next(iter(allowed))
    if body.payment_method != "cash":
        body.reference = (body.reference or body.cheque_number or "").strip().upper()

    raw_receipt = (body.receipt_number or "").strip()
    if raw_receipt and raw_receipt.upper() != "AUTO":
        receipt_no = raw_receipt
        existing = await db.scalar(
            select(FeePayment).where(
                FeePayment.school_id == sid, FeePayment.receipt_number == receipt_no
            )
        )
        if existing is not None:
            if (
                existing.student_id != body.student_id
                or existing.receiving_account_id != body.receiving_account_id
                or (existing.reference or "").strip().upper() != (body.reference or "").strip().upper()
                or existing.amount_paisa != body.amount_paisa
                or existing.payment_date != body.payment_date
                or existing.payment_method != body.payment_method
            ):
                raise HTTPException(
                    status_code=409,
                    detail=f"Receipt number '{receipt_no}' already exists for another payment.",
                )
            allocs = list(
                await db.scalars(
                    select(FeeAllocation).where(
                        FeeAllocation.school_id == sid, FeeAllocation.payment_id == existing.id
                    )
                )
            )
            return _payment_to_out(existing, allocs)

    is_pending_cheque = (
        body.payment_method == "cheque" and body.clearance_status == "pending_clearance"
    )
    if body.payment_method != "cash":
        body.reference = await reserve_reference(db, sid, body.receiving_account_id, body.reference)
    if not raw_receipt or raw_receipt.upper() == "AUTO":
        receipt_no = await next_sequence_number(db, sid, "receipt", body.payment_date.year)
    if is_pending_cheque and body.invoice_ids:
        raise HTTPException(422, "Pending cheques are allocated to the oldest open bills at clearance")
    if is_pending_cheque:
        payment = FeePayment(
            school_id=sid,
            student_id=body.student_id,
            receipt_number=receipt_no,
            payment_method=body.payment_method,
            amount_paisa=body.amount_paisa,
            payment_date=body.payment_date,
            reference=body.reference,
            receiving_account_id=body.receiving_account_id,
            cheque_number=body.cheque_number,
            cheque_date=body.cheque_date,
            bank_name=body.bank_name,
            status="pending_clearance",
            created_by_user_id=actor.user_id,
        )
        db.add(payment)
        await db.flush()
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor.user_id,
            actor_context=actor.context_type,
            action="finance.payment.pending_clearance",
            target_type="fee_payment",
            target_id=str(payment.id),
            metadata={"receipt_number": receipt_no, "amount_paisa": body.amount_paisa},
        )
        return _payment_to_out(payment, [])

    stmt = (
        select(FeeInvoice, FeeInvoiceLine)
        .join(
            FeeInvoiceLine,
            and_(
                FeeInvoiceLine.school_id == FeeInvoice.school_id,
                FeeInvoiceLine.invoice_id == FeeInvoice.id,
            ),
        )
        .where(
            FeeInvoice.school_id == sid,
            FeeInvoice.student_id == body.student_id,
            FeeInvoice.status.in_(["issued", "partial"]),
        )
        .order_by(FeeInvoice.due_date.asc(), FeeInvoice.created_at.asc(), FeeInvoiceLine.id.asc())
        .with_for_update()
    )
    if allowed is not None:
        stmt = stmt.where(FeeInvoice.enrolment_id.in_(campus_enrolments(sid, allowed)))
    if body.invoice_ids:
        stmt = stmt.where(FeeInvoice.id.in_(body.invoice_ids))

    rows = (await db.execute(stmt)).all()
    if body.invoice_ids and set(body.invoice_ids) != {inv.id for inv, _ in rows}:
        raise HTTPException(409, "A selected invoice is no longer payable in this scope")
    plan = allocate_amount_to_lines(rows, body.amount_paisa)
    if body.campus_id is None:
        campuses = set(await db.scalars(select(Section.campus_id).join(
            Enrolment, Enrolment.section_id == Section.id
        ).where(Section.school_id == sid, Enrolment.school_id == sid,
                Enrolment.id.in_([inv.enrolment_id for inv, _, _ in plan]))))
        if len(campuses) == 1:
            body.campus_id = next(iter(campuses))

    now_utc = datetime.now(UTC)
    payment = FeePayment(
        school_id=sid,
        student_id=body.student_id,
        receipt_number=receipt_no,
        payment_method=body.payment_method,
        amount_paisa=body.amount_paisa,
        payment_date=body.payment_date,
        reference=body.reference,
        receiving_account_id=body.receiving_account_id,
        cheque_number=body.cheque_number,
        cheque_date=body.cheque_date,
        bank_name=body.bank_name,
        cleared_at=now_utc if body.payment_method == "cheque" else None,
        status="confirmed",
        created_by_user_id=actor.user_id,
    )
    db.add(payment)
    await db.flush()

    alloc_rows: list[FeeAllocation] = []
    touched_invoices: set[FeeInvoice] = set()
    for inv, ln, take in plan:
        ln.paid_paisa += take
        inv.paid_paisa += take
        touched_invoices.add(inv)
        fa = FeeAllocation(
            school_id=sid,
            payment_id=payment.id,
            invoice_line_id=ln.id,
            amount_paisa=take,
        )
        db.add(fa)
        alloc_rows.append(fa)

    for inv in touched_invoices:
        inv.status = "paid" if inv.paid_paisa >= inv.net_amount_paisa else "partial"

    from app.modules.finance.funding_accounts import resolve_financial_account_for_receiving

    fin_acc_id = await resolve_financial_account_for_receiving(
        db, sid, body.receiving_account_id, body.payment_method
    )
    db.add(
        CashbookEntry(
            school_id=sid,
            campus_id=body.campus_id,
            financial_account_id=fin_acc_id,
            entry_date=body.payment_date,
            entry_type="receipt",
            category="fee_receipt",
            amount_paisa=body.amount_paisa,
            description=f"Fee receipt {receipt_no}",
            source_payment_id=payment.id,
            status="posted",
            created_by_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.payment.collected",
        target_type="fee_payment",
        target_id=str(payment.id),
        metadata={"receipt_number": receipt_no, "amount_paisa": body.amount_paisa},
    )
    return _payment_to_out(payment, alloc_rows)


async def clear_pending_payment(
    db: AsyncSession,
    actor: TenantContext,
    payment_id: uuid.UUID,
    campus_id: uuid.UUID | None = None,
) -> s.FeePaymentOut:
    """Confirm a pending-clearance cheque, allocate to open invoices, and post to cashbook."""
    sid = actor.school_id
    payment = await db.scalar(
        select(FeePayment)
        .where(FeePayment.school_id == sid, FeePayment.id == payment_id)
        .with_for_update()
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status != "pending_clearance":
        raise HTTPException(
            status_code=409,
            detail=f"Payment cannot be cleared from status '{payment.status}'",
        )
    await assert_period_open(db, sid, payment.payment_date.strftime("%Y-%m"))
    allowed = await campuses_in_scope(db, actor, "fees.collect")
    if campus_id is not None:
        if allowed is not None and campus_id not in allowed:
            raise HTTPException(403, "Campus access denied")
        allowed = {campus_id}
    if payment.receiving_account_id:
        account_campus = await db.scalar(select(SchoolPaymentAccount.campus_id).where(
            SchoolPaymentAccount.school_id == sid, SchoolPaymentAccount.id == payment.receiving_account_id))
        if account_campus:
            if allowed is not None and account_campus not in allowed:
                raise HTTPException(403, "Campus access denied")
            allowed = {account_campus}
    if allowed is not None and len(allowed) == 1:
        campus_id = next(iter(allowed))
    payment.reference = await reserve_reference(db, sid, payment.receiving_account_id,
                                               payment.reference or payment.cheque_number, exclude=payment.id)
    rows = (
        await db.execute(
            select(FeeInvoice, FeeInvoiceLine)
            .join(
                FeeInvoiceLine,
                and_(
                    FeeInvoiceLine.school_id == FeeInvoice.school_id,
                    FeeInvoiceLine.invoice_id == FeeInvoice.id,
                ),
            )
            .where(
                FeeInvoice.school_id == sid,
                FeeInvoice.student_id == payment.student_id,
                FeeInvoice.enrolment_id.in_(campus_enrolments(sid, allowed)) if allowed is not None else True,
                FeeInvoice.status.in_(["issued", "partial"]),
            )
            .order_by(FeeInvoice.due_date.asc(), FeeInvoice.created_at.asc(), FeeInvoiceLine.id.asc())
            .with_for_update()
        )
    ).all()
    plan = allocate_amount_to_lines(rows, payment.amount_paisa)

    alloc_rows: list[FeeAllocation] = []
    touched_invoices: set[FeeInvoice] = set()
    for inv, ln, take in plan:
        ln.paid_paisa += take
        inv.paid_paisa += take
        touched_invoices.add(inv)
        fa = FeeAllocation(
            school_id=sid,
            payment_id=payment.id,
            invoice_line_id=ln.id,
            amount_paisa=take,
        )
        db.add(fa)
        alloc_rows.append(fa)

    for inv in touched_invoices:
        inv.status = "paid" if inv.paid_paisa >= inv.net_amount_paisa else "partial"

    payment.status = "confirmed"
    payment.cleared_at = datetime.now(UTC)

    from app.modules.finance.funding_accounts import resolve_financial_account_for_receiving

    fin_acc_id = await resolve_financial_account_for_receiving(
        db, sid, payment.receiving_account_id, payment.payment_method
    )
    db.add(
        CashbookEntry(
            school_id=sid,
            campus_id=campus_id,
            financial_account_id=fin_acc_id,
            entry_date=payment.payment_date,
            entry_type="receipt",
            category="fee_receipt",
            amount_paisa=payment.amount_paisa,
            description=f"Cleared cheque receipt {payment.receipt_number}",
            source_payment_id=payment.id,
            status="posted",
            created_by_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.payment.cleared",
        target_type="fee_payment",
        target_id=str(payment.id),
        metadata={"receipt_number": payment.receipt_number, "amount_paisa": payment.amount_paisa},
    )
    return _payment_to_out(payment, alloc_rows)


def _payment_to_out(payment: FeePayment, allocs: list[FeeAllocation]) -> s.FeePaymentOut:
    return s.FeePaymentOut(
        id=payment.id,
        school_id=payment.school_id,
        student_id=payment.student_id,
        receipt_number=payment.receipt_number,
        payment_method=payment.payment_method,
        amount_paisa=payment.amount_paisa,
        payment_date=payment.payment_date,
        reference=payment.reference,
        receiving_account_id=payment.receiving_account_id,
        cheque_number=payment.cheque_number,
        cheque_date=payment.cheque_date,
        bank_name=payment.bank_name,
        cleared_at=payment.cleared_at,
        status=payment.status,
        created_at=payment.created_at,
        allocations=[
            s.FeeAllocationOut(
                id=a.id,
                invoice_line_id=a.invoice_line_id,
                amount_paisa=a.amount_paisa,
                reversed_at=a.reversed_at,
            )
            for a in allocs
        ],
    )


async def list_payments(
    db: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID | None = None, *, allowed=None
) -> list[s.FeePaymentOut]:
    stmt = select(FeePayment).where(FeePayment.school_id == school_id)
    if allowed is not None:
        coverage = select(FeeAllocation.payment_id).join(
            FeeInvoiceLine, FeeInvoiceLine.id == FeeAllocation.invoice_line_id
        ).join(FeeInvoice, FeeInvoice.id == FeeInvoiceLine.invoice_id).where(
            FeeAllocation.school_id == school_id, FeeInvoiceLine.school_id == school_id,
            FeeInvoice.school_id == school_id,
        ).group_by(FeeAllocation.payment_id).having(func.bool_and(
            FeeInvoice.enrolment_id.in_(campus_enrolments(school_id, allowed))))
        pending_students = select(Enrolment.student_id).where(
            Enrolment.id.in_(campus_enrolments(school_id, allowed)), Enrolment.status == "active")
        stmt = stmt.where(or_(FeePayment.id.in_(coverage), and_(
            FeePayment.status == "pending_clearance", FeePayment.student_id.in_(pending_students))))
    if student_id:
        stmt = stmt.where(FeePayment.student_id == student_id)
    payments = list(await db.scalars(stmt.order_by(FeePayment.payment_date.desc(), FeePayment.created_at.desc())))
    if not payments:
        return []
    pids = [p.id for p in payments]
    allocs = list(
        await db.scalars(
            select(FeeAllocation).where(FeeAllocation.school_id == school_id, FeeAllocation.payment_id.in_(pids))
        )
    )
    by_pid: dict[uuid.UUID, list[FeeAllocation]] = {}
    for a in allocs:
        by_pid.setdefault(a.payment_id, []).append(a)
    return [_payment_to_out(p, by_pid.get(p.id, [])) for p in payments]


async def render_receipt_pdf(db: AsyncSession, school_id: uuid.UUID, payment_id: uuid.UUID) -> bytes:
    payment = await db.scalar(
        select(FeePayment).where(FeePayment.school_id == school_id, FeePayment.id == payment_id)
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment receipt not found")
    school = await db.scalar(select(School).where(School.id == school_id))
    student = await db.scalar(select(Student).where(Student.school_id == school_id, Student.id == payment.student_id))
    alloc_rows = (
        await db.execute(
            select(FeeAllocation, FeeInvoiceLine.description, FeeInvoiceLine.period_key)
            .outerjoin(
                FeeInvoiceLine,
                and_(
                    FeeInvoiceLine.school_id == FeeAllocation.school_id,
                    FeeInvoiceLine.id == FeeAllocation.invoice_line_id,
                ),
            )
            .where(FeeAllocation.school_id == school_id, FeeAllocation.payment_id == payment.id)
        )
    ).all()
    lines = [
        f"Receipt No: {payment.receipt_number}   Status: {payment.status.upper()}",
        f"Date: {payment.payment_date.isoformat()}   Method: {payment.payment_method}",
        f"Student: {student.full_name if student else payment.student_id}"
        + (f" ({student.admission_no})" if student else ""),
        f"Amount Paid: {_format_pkr(payment.amount_paisa)}",
    ]
    if payment.reference:
        lines.append(f"Reference: {payment.reference}")
    if payment.cheque_number:
        lines.append(f"Cheque No: {payment.cheque_number}")
    lines.append("------------------------------------------------------------------")
    for al, desc, pkey in alloc_rows:
        label = f"{desc} ({pkey})" if desc and pkey else (desc or f"Fee line {al.invoice_line_id}")
        lines.append(f"{label}: {_format_pkr(al.amount_paisa)}")
    title = f"{school.name if school else 'TaleemOS'} - Official Fee Receipt"
    return _build_simple_pdf(title, lines)


async def assert_guardian_can_view_fees(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> None:
    if actor.context_type == "staff":
        for perm in ("fees.collect", "fees.refund", "students.read"):
            if await has_permission(db, actor, perm):
                return
        raise HTTPException(status_code=403, detail="Insufficient permissions to view student fees")

    if actor.context_type != "guardian":
        raise HTTPException(status_code=403, detail="Insufficient permissions to view student fees")

    link = await db.scalar(
        select(StudentGuardianLink)
        .join(
            Guardian,
            and_(
                Guardian.school_id == StudentGuardianLink.school_id,
                Guardian.id == StudentGuardianLink.guardian_id,
            ),
        )
        .where(
            StudentGuardianLink.school_id == actor.school_id,
            Guardian.user_id == actor.user_id,
            Guardian.status == "active",
            StudentGuardianLink.student_id == student_id,
            StudentGuardianLink.verification_status == "verified",
            StudentGuardianLink.revoked_at.is_(None),
            StudentGuardianLink.can_view_fees.is_(True),
            or_(
                StudentGuardianLink.expires_at.is_(None),
                StudentGuardianLink.expires_at > datetime.now(UTC),
            ),
        )
    )
    if link is None:
        raise HTTPException(status_code=403, detail="Guardian is not authorized to view fees for this student")


async def get_family_billing_summary(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> s.FamilyBillingSummaryOut:
    await assert_guardian_can_view_fees(db, actor, student_id)
    allowed = await campuses_in_scope(db, actor, "fees.collect") if actor.context_type == "staff" else None
    invoices = await list_invoices(db, actor.school_id, student_id=student_id, allowed=allowed)
    payments = await list_payments(db, actor.school_id, student_id=student_id, allowed=allowed)
    total_billed = sum(inv.net_amount_paisa for inv in invoices if inv.status != "void")
    total_paid = sum(inv.paid_paisa for inv in invoices if inv.status != "void")
    pending_verif = int(
        (
            await db.scalar(
                select(func.coalesce(func.sum(FeePaymentSubmissionAllocation.amount_paisa), 0))
                .join(
                    FeePaymentSubmission,
                    and_(
                        FeePaymentSubmission.school_id == FeePaymentSubmissionAllocation.school_id,
                        FeePaymentSubmission.id == FeePaymentSubmissionAllocation.submission_id,
                    ),
                )
                .where(
                    FeePaymentSubmissionAllocation.school_id == actor.school_id,
                    FeePaymentSubmissionAllocation.student_id == student_id,
                    FeePaymentSubmissionAllocation.invoice_id.in_([inv.id for inv in invoices]),
                    FeePaymentSubmission.status == "pending",
                )
            )
        )
        or 0
    )
    return s.FamilyBillingSummaryOut(
        student_id=student_id,
        total_billed_paisa=total_billed,
        total_paid_paisa=total_paid,
        balance_due_paisa=max(0, total_billed - total_paid),
        pending_verification_paisa=pending_verif,
        invoices=invoices,
        payments=payments,
    )


async def create_cashbook_entry(
    db: AsyncSession, actor: TenantContext, body: s.CashbookEntryCreate
) -> CashbookEntry:
    sid = actor.school_id
    await assert_period_open(db, sid, body.entry_date.strftime("%Y-%m"))
    from app.modules.finance.funding_accounts import (
        _lock_account,
        assert_account_in_scope,
        assert_sufficient_funds,
    )

    acc = await _lock_account(db, sid, body.financial_account_id)
    await assert_account_in_scope(db, actor, "fees.collect", acc)
    if acc.campus_id:
        if body.campus_id and body.campus_id != acc.campus_id:
            raise HTTPException(422, "The campus must match the funding account")
        body.campus_id = acc.campus_id
    if not acc.is_active:
        raise HTTPException(status_code=409, detail=f"Funding account '{acc.name}' is inactive")

    status = (
        "pending_approval"
        if body.entry_type == "expense" and body.amount_paisa > EXPENSE_APPROVAL_THRESHOLD_PAISA
        else "posted"
    )
    if body.entry_type == "expense" and status == "posted":
        await assert_sufficient_funds(
            db,
            actor,
            body.amount_paisa,
            financial_account_id=acc.id,
            entry_date=body.entry_date,
            campus_perm="fees.collect",
        )
    row = CashbookEntry(
        school_id=sid,
        campus_id=body.campus_id if body.campus_id is not None else acc.campus_id,
        financial_account_id=acc.id,
        entry_date=body.entry_date,
        entry_type=body.entry_type,
        category=body.category,
        amount_paisa=body.amount_paisa,
        description=body.description,
        status=status,
        created_by_user_id=actor.user_id,
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.cashbook.created",
        target_type="cashbook_entry",
        target_id=str(row.id),
        metadata={"status": status, "amount_paisa": body.amount_paisa},
    )
    if status == "pending_approval":
        await ask_approval(db, actor, "expense", "cashbook_entry", row.id)
    return row


async def _waiting_expense(db: AsyncSession, actor: TenantContext, entry_id: uuid.UUID) -> CashbookEntry:
    row = await db.scalar(
        select(CashbookEntry)
        .where(CashbookEntry.school_id == actor.school_id, CashbookEntry.id == entry_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Cashbook entry not found")
    if row.status != "pending_approval":
        raise HTTPException(status_code=409, detail="This expense is not waiting for approval")
    return row


async def reject_cashbook_expense(
    db: AsyncSession, actor: TenantContext, entry_id: uuid.UUID
) -> CashbookEntry:
    row = await _waiting_expense(db, actor, entry_id)
    row.status = "rejected"
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.cashbook.rejected",
        target_type="cashbook_entry",
        target_id=str(row.id),
    )
    return row


async def get_cashbook_entry(db: AsyncSession, school_id: uuid.UUID, entry_id: uuid.UUID) -> CashbookEntry:
    row = await db.scalar(
        select(CashbookEntry)
        .where(CashbookEntry.school_id == school_id, CashbookEntry.id == entry_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Cashbook entry not found")
    return row


async def approve_cashbook_expense(
    db: AsyncSession, actor: TenantContext, entry_id: uuid.UUID
) -> CashbookEntry:
    row = await _waiting_expense(db, actor, entry_id)
    await assert_period_open(db, actor.school_id, row.entry_date.strftime("%Y-%m"))
    from app.modules.finance.funding_accounts import assert_sufficient_funds

    await assert_sufficient_funds(
        db,
        actor,
        row.amount_paisa,
        financial_account_id=row.financial_account_id,
        entry_date=row.entry_date,
    )
    row.status = "posted"
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.cashbook.approved",
        target_type="cashbook_entry",
        target_id=str(row.id),
    )
    return row


async def _brought_forward(db: AsyncSession, school_id: uuid.UUID, period: FinancePeriod | None, period_key: str, allowed=None) -> int:
    """What earlier months left over. A closed month keeps the opening balance it was closed with."""
    if allowed is None and period is not None and period.status == "closed":
        return period.opening_balance_paisa
    try:
        first_day = datetime.strptime(period_key, "%Y-%m").date()
    except ValueError:
        return 0
    from app.modules.finance.funding_accounts import INFLOW_ENTRY_TYPES

    signed = case(
        (CashbookEntry.entry_type.in_(INFLOW_ENTRY_TYPES), CashbookEntry.amount_paisa),
        else_=-CashbookEntry.amount_paisa,
    )
    return int(
        await db.scalar(
            select(func.coalesce(func.sum(signed), 0)).where(
                CashbookEntry.school_id == school_id,
                CashbookEntry.status == "posted",
                CashbookEntry.entry_date < first_day,
                CashbookEntry.campus_id.in_(allowed) if allowed is not None else True,
            )
        )
    )


async def payroll_obligations(db, school_id, allowed=None) -> tuple[int, int]:
    from app.modules.payroll.models import PayrollRun, Payslip
    from app.modules.staff.models import StaffProfile

    if allowed is None:
        source = select(PayrollRun.id, PayrollRun.status,
                        (PayrollRun.total_net_paisa - PayrollRun.paid_paisa).label("due")).where(
            PayrollRun.school_id == school_id
        )
    else:
        source = (
            select(PayrollRun.id, PayrollRun.status, (Payslip.net_pay_paisa - Payslip.paid_paisa).label("due"))
            .join(Payslip, (Payslip.payroll_run_id == PayrollRun.id) & (Payslip.school_id == school_id))
            .join(StaffProfile, (StaffProfile.id == Payslip.staff_id) & (StaffProfile.school_id == school_id))
            .where(PayrollRun.school_id == school_id, StaffProfile.campus_id.in_(allowed))
        )
    rows = source.subquery()
    due, pending = (await db.execute(select(
        func.sum(rows.c.due).filter(rows.c.status == "approved", rows.c.due > 0),
        func.count(rows.c.id.distinct()).filter(rows.c.status == "prepared"),
    ))).one()
    return int(due or 0), int(pending)


async def get_daily_cashbook_summary(
    db: AsyncSession, school_id: uuid.UUID, period_key: str, *, allowed=None
) -> s.DailyCashbookSummaryOut:
    period = await db.scalar(
        select(FinancePeriod).where(FinancePeriod.school_id == school_id, FinancePeriod.period_key == period_key)
    )
    opening = await _brought_forward(db, school_id, period, period_key, allowed)
    all_entries = list(
        await db.scalars(
            select(CashbookEntry)
            .where(CashbookEntry.school_id == school_id,
                   CashbookEntry.campus_id.in_(allowed) if allowed is not None else True)
            .order_by(CashbookEntry.entry_date.desc(), CashbookEntry.created_at.desc())
        )
    )
    entries = [e for e in all_entries if e.entry_date.strftime("%Y-%m") == period_key]
    receipts, other_inc, expenses, refunds, closing = compute_cashbook_totals(opening, entries)
    contributions = sum(
        e.amount_paisa
        for e in entries
        if e.status == "posted"
        and e.entry_type in ("opening_balance", "owner_contribution", "owner_loan")
    )
    salary_reversals = sum(
        e.amount_paisa for e in entries if e.status == "posted" and e.entry_type == "salary_reversal"
    )
    salaries_paid = (
        sum(
            e.amount_paisa
            for e in entries
            if e.status == "posted" and e.entry_type == "expense" and e.category == "salaries"
        )
        - salary_reversals
    )
    other_expenses = sum(
        e.amount_paisa
        for e in entries
        if e.status == "posted" and e.entry_type == "expense" and e.category != "salaries"
    )
    outstanding_salaries, _ = await payroll_obligations(db, school_id, allowed)
    return s.DailyCashbookSummaryOut(
        period_key=period_key,
        opening_balance_paisa=opening,
        total_receipts_paisa=receipts,
        total_other_income_paisa=other_inc,
        total_contributions_paisa=contributions,
        total_expenses_paisa=expenses,
        total_salaries_paid_paisa=salaries_paid,
        total_other_expenses_paisa=other_expenses,
        total_refunds_paisa=refunds,
        pending_expenses_paisa=sum(e.amount_paisa for e in entries if e.status == "pending_approval"),
        outstanding_salaries_paisa=outstanding_salaries,
        projected_balance_after_salaries_paisa=closing - outstanding_salaries,
        status=period.status if period else "open",
        closing_balance_paisa=closing,
        entries=[
            s.CashbookEntryOut(
                id=e.id,
                school_id=e.school_id,
                campus_id=e.campus_id,
                financial_account_id=e.financial_account_id,
                entry_date=e.entry_date,
                entry_type=e.entry_type,
                category=e.category,
                amount_paisa=e.amount_paisa,
                description=e.description,
                source_payment_id=e.source_payment_id,
                status=e.status,
                created_at=e.created_at,
            )
            for e in entries
        ],
    )


async def list_bank_settlements(db: AsyncSession, school_id: uuid.UUID) -> list[BankSettlementLine]:
    rows = await db.scalars(
        select(BankSettlementLine)
        .where(BankSettlementLine.school_id == school_id)
        .order_by(BankSettlementLine.settlement_date.desc())
    )
    lines = list(rows)
    receipts = {}
    for lid, number in await db.execute(select(FeePayment.settlement_id, FeePayment.receipt_number).where(
        FeePayment.school_id == school_id, FeePayment.settlement_id.is_not(None)
    ).order_by(FeePayment.receipt_number)):
        receipts.setdefault(lid, []).append(number)
    for line in lines:
        line.receipt_numbers = receipts.get(line.id, [])
    return lines


async def refund_payment(
    db: AsyncSession, actor: TenantContext, payment_id: uuid.UUID, body: s.RefundRequest
) -> s.FeePaymentOut:
    sid = actor.school_id
    await assert_period_open(db, sid, body.refund_date.strftime("%Y-%m"))
    payment = await db.scalar(
        select(FeePayment).where(FeePayment.school_id == sid, FeePayment.id == payment_id).with_for_update()
    )
    if payment is None:
        raise HTTPException(status_code=404, detail="Payment not found")
    if payment.status == "reversed":
        raise HTTPException(status_code=409, detail="Payment has already been reversed")
    if payment.status == "pending_clearance":
        raise HTTPException(
            status_code=409,
            detail="Pending clearance cheque has not been posted yet and cannot be refunded",
        )

    allocs = list(
        await db.scalars(
            select(FeeAllocation)
            .where(FeeAllocation.school_id == sid, FeeAllocation.payment_id == payment.id)
            .with_for_update()
        )
    )
    now = datetime.now(UTC)
    for al in allocs:
        ln = await db.scalar(
            select(FeeInvoiceLine)
            .where(FeeInvoiceLine.school_id == sid, FeeInvoiceLine.id == al.invoice_line_id)
            .with_for_update()
        )
        if ln:
            ln.paid_paisa = max(0, ln.paid_paisa - al.amount_paisa)
            inv = await db.scalar(
                select(FeeInvoice)
                .where(FeeInvoice.school_id == sid, FeeInvoice.id == ln.invoice_id)
                .with_for_update()
            )
            if inv:
                inv.paid_paisa = max(0, inv.paid_paisa - al.amount_paisa)
                inv.status = "issued" if inv.paid_paisa == 0 else "partial"
        al.reversed_at = now

    from app.modules.finance.funding_accounts import assert_sufficient_funds

    fin_acc_id = body.financial_account_id or await db.scalar(
        select(CashbookEntry.financial_account_id).where(
            CashbookEntry.school_id == sid,
            CashbookEntry.source_payment_id == payment.id,
            CashbookEntry.entry_type == "receipt",
            CashbookEntry.status == "posted",
        )
    )
    await assert_sufficient_funds(
        db,
        actor,
        payment.amount_paisa,
        financial_account_id=fin_acc_id,
        entry_date=body.refund_date,
        campus_perm="fees.refund",
    )

    payment.status = "reversed"
    db.add(
        CashbookEntry(
            school_id=sid,
            campus_id=body.campus_id,
            financial_account_id=fin_acc_id,
            entry_date=body.refund_date,
            entry_type="refund",
            category="fee_refund",
            amount_paisa=payment.amount_paisa,
            description=f"Refund for {payment.receipt_number}: {body.reason}",
            source_payment_id=payment.id,
            status="posted",
            created_by_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.payment.refunded",
        target_type="fee_payment",
        target_id=str(payment.id),
        metadata={"receipt_number": payment.receipt_number, "reason": body.reason},
    )
    return _payment_to_out(payment, allocs)


async def close_finance_period(
    db: AsyncSession, actor: TenantContext, period_key: str
) -> FinancePeriod:
    sid = actor.school_id
    period = await assert_period_open(db, sid, period_key)
    summary = await get_daily_cashbook_summary(db, sid, period_key)
    period.opening_balance_paisa = summary.opening_balance_paisa
    period.closing_balance_paisa = summary.closing_balance_paisa
    period.status = "closed"
    period.closed_by_user_id = actor.user_id
    period.closed_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.period.closed",
        target_type="finance_period",
        target_id=period_key,
        metadata={"closing_balance_paisa": summary.closing_balance_paisa},
    )
    return period


async def reopen_finance_period(
    db: AsyncSession, actor: TenantContext, body: s.PeriodReopenRequest
) -> FinancePeriod:
    sid = actor.school_id
    period = await db.scalar(
        select(FinancePeriod).where(FinancePeriod.school_id == sid, FinancePeriod.period_key == body.period_key)
    )
    if period is None:
        raise HTTPException(status_code=404, detail="Finance period not found")
    period.status = "open"
    period.reopened_by_user_id = actor.user_id
    period.reopened_at = datetime.now(UTC)
    period.reopen_reason = body.reason
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.period.reopened",
        target_type="finance_period",
        target_id=body.period_key,
        metadata={"reason": body.reason},
    )
    return period


async def campus_financial_report(
    db: AsyncSession, school_id: uuid.UUID, period_key: str
) -> s.CampusFinancialReportOut:
    campuses = {
        c.id: c.name for c in await db.scalars(select(Campus).where(Campus.school_id == school_id))
    }
    entries = [
        e
        for e in await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == school_id))
        if e.status == "posted" and e.entry_date.strftime("%Y-%m") == period_key
    ]
    grouped: dict[uuid.UUID | None, list[CashbookEntry]] = {}
    for e in entries:
        grouped.setdefault(e.campus_id, []).append(e)
    rows = []
    for cid, items in grouped.items():
        rec, inc, exp, ref, net = compute_cashbook_totals(0, items)
        rows.append(
            s.CampusFinancialRow(
                campus_id=cid,
                campus_name=campuses.get(cid, "Unassigned") if cid else "School-Wide",
                receipts_paisa=rec,
                other_income_paisa=inc,
                expenses_paisa=exp,
                refunds_paisa=ref,
                net_paisa=net,
            )
        )
    return s.CampusFinancialReportOut(period_key=period_key, rows=rows)


async def export_finance_csv(db: AsyncSession, school_id: uuid.UUID, period_key: str) -> str:
    summary = await get_daily_cashbook_summary(db, school_id, period_key)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Type", "Category", "Status", "Amount_Paisa", "Description"])
    for e in summary.entries:
        writer.writerow(
            [
                e.entry_date.isoformat(),
                sanitize_csv_cell(e.entry_type),
                sanitize_csv_cell(e.category),
                sanitize_csv_cell(e.status),
                e.amount_paisa,
                sanitize_csv_cell(e.description),
            ]
        )
    return buf.getvalue()


def verify_webhook_signature(
    secret: str,
    timestamp_header: str | None,
    raw_body: bytes,
    signature_hex: str,
    *,
    max_skew_seconds: int = 300,
) -> bool:
    """Verify HMAC-SHA256(secret, '<unix_ts>.<raw_body>') within a 5-minute replay window."""
    import time

    if not timestamp_header or not signature_hex:
        return False
    try:
        ts = int(timestamp_header.strip())
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > max_skew_seconds:
        return False
    signed_payload = f"{ts}.".encode("utf-8") + raw_body
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_hex.strip().lower())


async def upsert_provider_binding(
    db: AsyncSession, actor: TenantContext, body: s.ProviderBindingCreate
) -> PaymentProviderBinding:
    import secrets

    existing = await db.scalar(
        select(PaymentProviderBinding).where(
            PaymentProviderBinding.school_id == actor.school_id,
            PaymentProviderBinding.provider_code == body.provider_code,
        )
    )
    if existing is None:
        existing = PaymentProviderBinding(
            school_id=actor.school_id,
            provider_code=body.provider_code,
            account_ref=body.account_ref,
            webhook_secret=secrets.token_urlsafe(32),
            sandbox_mode=True,
            is_enabled=body.is_enabled,
        )
        db.add(existing)
    else:
        existing.account_ref = body.account_ref
        existing.is_enabled = body.is_enabled
    await db.flush()
    return existing


async def list_provider_bindings(db: AsyncSession, school_id: uuid.UUID) -> list[s.ProviderBindingOut]:
    rows = list(
        await db.scalars(
            select(PaymentProviderBinding).where(PaymentProviderBinding.school_id == school_id)
        )
    )
    return [
        s.ProviderBindingOut(
            id=r.id,
            school_id=r.school_id,
            provider_code=r.provider_code,
            account_ref=s.ProviderBindingOut.mask_ref(r.account_ref),
            sandbox_mode=r.sandbox_mode,
            is_enabled=r.is_enabled,
        )
        for r in rows
    ]


async def create_online_payment_intent(
    db: AsyncSession, actor: TenantContext, body: s.OnlineIntentCreate
) -> PaymentIntent:
    await assert_guardian_can_view_fees(db, actor, body.student_id)
    binding = await db.scalar(
        select(PaymentProviderBinding).where(
            PaymentProviderBinding.school_id == actor.school_id,
            PaymentProviderBinding.provider_code == body.provider_code,
        )
    )
    if binding is None or not binding.is_enabled:
        raise HTTPException(
            status_code=403,
            detail=f"Online payment provider '{body.provider_code}' is disabled or not configured",
        )
    intent = PaymentIntent(
        school_id=actor.school_id,
        student_id=body.student_id,
        invoice_id=body.invoice_id,
        provider_code=body.provider_code,
        intent_ref=f"INT-{uuid.uuid4().hex[:12].upper()}",
        amount_paisa=body.amount_paisa,
        status="pending",
        created_by_user_id=actor.user_id,
    )
    db.add(intent)
    await db.flush()
    return intent


async def get_redirect_intent_status(
    db: AsyncSession, actor: TenantContext, intent_ref: str
) -> PaymentIntent:
    """Browser redirect read-only check; never posts money or alters invoice balances."""
    intent = await db.scalar(
        select(PaymentIntent).where(
            PaymentIntent.school_id == actor.school_id, PaymentIntent.intent_ref == intent_ref
        )
    )
    if intent is None:
        raise HTTPException(status_code=404, detail="Payment intent not found")
    await assert_guardian_can_view_fees(db, actor, intent.student_id)
    return intent


async def process_verified_provider_webhook(
    db: AsyncSession,
    provider_code: str,
    body: s.ProviderWebhookPayload,
    *,
    raw_body: bytes,
    timestamp_header: str | None,
    signature_header: str | None = None,
) -> dict:
    """Validate raw-body HMAC + replay window using server-held secret, then allocate once."""
    binding = await db.scalar(
        select(PaymentProviderBinding).where(
            PaymentProviderBinding.provider_code == provider_code,
            PaymentProviderBinding.account_ref == body.account_ref,
        )
    )
    sig = signature_header or body.signature_hex
    if (
        binding is None
        or not binding.is_enabled
        or not verify_webhook_signature(binding.webhook_secret, timestamp_header, raw_body, sig)
    ):
        raise HTTPException(status_code=403, detail="Invalid provider webhook signature")

    sid = binding.school_id
    dup_event = await db.scalar(
        select(PaymentProviderEvent).where(
            PaymentProviderEvent.school_id == sid,
            PaymentProviderEvent.provider_code == provider_code,
            PaymentProviderEvent.provider_event_id == body.provider_event_id,
        )
    )
    if dup_event is not None:
        return {"status": "duplicate_ignored", "provider_event_id": body.provider_event_id}

    intent = await db.scalar(
        select(PaymentIntent)
        .where(PaymentIntent.school_id == sid, PaymentIntent.intent_ref == body.intent_ref)
        .with_for_update()
    )
    if intent is None:
        raise HTTPException(status_code=404, detail="Unknown payment intent")

    db.add(
        PaymentProviderEvent(
            school_id=sid,
            provider_code=provider_code,
            provider_event_id=body.provider_event_id,
            intent_ref=body.intent_ref,
            event_type=body.event_type,
            amount_paisa=body.amount_paisa,
            verified=True,
        )
    )

    if body.event_type == "payment.pending":
        intent.status = "pending"
    elif body.event_type == "payment.failed":
        intent.status = "failed"
    elif body.event_type == "payment.succeeded":
        if intent.status != "succeeded":
            sys_actor = TenantContext(
                user_id=intent.created_by_user_id,
                school_id=sid,
                membership_id=intent.created_by_user_id,
                context_type="staff",
            )
            pay_out = await collect_payment_with_lock(
                db,
                sys_actor,
                s.PaymentCreateRequest(
                    student_id=intent.student_id,
                    receipt_number=f"ONL-{intent.intent_ref}",
                    payment_method="online",
                    amount_paisa=body.amount_paisa,
                    payment_date=date.today(),
                    reference=body.provider_event_id,
                ),
            )
            intent.payment_id = pay_out.id
            intent.status = "succeeded"
    elif body.event_type == "payment.reversed" and intent.payment_id:
        sys_actor = TenantContext(
            user_id=intent.created_by_user_id,
            school_id=sid,
            membership_id=intent.created_by_user_id,
            context_type="staff",
        )
        await refund_payment(
            db,
            sys_actor,
            intent.payment_id,
            s.RefundRequest(refund_date=date.today(), reason=f"Provider reversal {body.provider_event_id}"),
        )
        intent.status = "reversed"

    await db.flush()
    return {"status": intent.status, "intent_ref": intent.intent_ref}
