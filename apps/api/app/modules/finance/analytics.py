from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance import schemas as s
from app.modules.finance.models import (
    BankSettlementLine,
    FeeAllocation,
    FeeInvoice,
    FeeInvoiceLine,
    FeePayment,
    FeePaymentSubmission,
    FeePaymentSubmissionAllocation,
)
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, school_day


def _prev_month_keys(anchor: str, count: int = 6) -> list[str]:
    try:
        y_s, m_s = anchor.split("-")
        y, m = int(y_s), int(m_s)
    except ValueError:
        today = date.today()
        y, m = today.year, today.month
    keys: list[str] = []
    for _ in range(count):
        keys.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    keys.reverse()
    return keys


async def get_finance_analytics(
    db: AsyncSession,
    school_id: uuid.UUID,
    period_key: str,
    *,
    campus_id: uuid.UUID | None = None,
    allowed_campuses: set[uuid.UUID] | None = None,
) -> s.FinanceAnalyticsOut:
    if campus_id is not None and allowed_campuses is not None and campus_id not in allowed_campuses:
        raise HTTPException(status_code=403, detail="Campus access denied")
    target_campuses: set[uuid.UUID] | None = (
        {campus_id} if campus_id is not None else allowed_campuses
    )
    today = await db.scalar(select(school_day(school_id)))

    enr_rows = (
        await db.execute(
            select(Enrolment.id, Section.campus_id, ClassLevel.name, ClassLevel.sort_order)
            .join(
                Section,
                and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id),
            )
            .join(
                ClassLevel,
                and_(
                    ClassLevel.school_id == Section.school_id,
                    ClassLevel.id == Section.class_level_id,
                ),
            )
            .where(Enrolment.school_id == school_id)
        )
    ).all()
    enr_campus = {eid: cid for eid, cid, _cname, _ord in enr_rows}
    class_by_enr = {eid: (cname, sort_ord) for eid, _cid, cname, sort_ord in enr_rows}

    all_invoices = list(
        await db.scalars(
            select(FeeInvoice).where(
                FeeInvoice.school_id == school_id, FeeInvoice.status != "void"
            )
        )
    )
    if target_campuses is not None:
        all_invoices = [
            inv for inv in all_invoices if enr_campus.get(inv.enrolment_id) in target_campuses
        ]
    invoices = [inv for inv in all_invoices if inv.period_key == period_key]

    all_payments = list(
        await db.scalars(
            select(FeePayment).where(FeePayment.school_id == school_id)
        )
    )
    if target_campuses is not None:
        allocations = await db.execute(
            select(FeeAllocation.payment_id, FeeInvoiceLine.invoice_id, FeeAllocation.amount_paisa)
            .join(FeeInvoiceLine, and_(FeeInvoiceLine.school_id == FeeAllocation.school_id,
                                       FeeInvoiceLine.id == FeeAllocation.invoice_line_id))
            .where(FeeAllocation.school_id == school_id)
        )
        visible = {inv.id for inv in all_invoices}
        scoped_amounts: dict[uuid.UUID, int] = defaultdict(int)
        for pid, iid, amount in allocations:
            if iid in visible:
                scoped_amounts[pid] += amount
        payments = [p for p in all_payments if p.id in scoped_amounts]
    else:
        payments = all_payments

    pending_verif_paisa = int(await db.scalar(
        select(func.sum(FeePaymentSubmissionAllocation.amount_paisa))
        .join(FeePaymentSubmission, and_(
            FeePaymentSubmission.school_id == FeePaymentSubmissionAllocation.school_id,
            FeePaymentSubmission.id == FeePaymentSubmissionAllocation.submission_id,
        ))
        .where(
            FeePaymentSubmissionAllocation.school_id == school_id,
            FeePaymentSubmissionAllocation.invoice_id.in_([inv.id for inv in invoices]),
            FeePaymentSubmission.status == "pending",
        )
    ) or 0)
    # Unassigned bank lines have no reliable campus attribution.
    unmatched_bank = 0 if target_campuses is not None else int(await db.scalar(
        select(func.count()).select_from(BankSettlementLine).where(
            BankSettlementLine.school_id == school_id,
            BankSettlementLine.match_status == "unmatched",
            func.to_char(BankSettlementLine.settlement_date, "YYYY-MM") == period_key,
        )
    ) or 0)

    total_billed = sum(inv.net_amount_paisa for inv in invoices)
    total_paid_on_invoices = sum(inv.paid_paisa for inv in invoices)
    outstanding = sum(max(0, inv.net_amount_paisa - inv.paid_paisa) for inv in invoices)
    overdue = sum(
        max(0, inv.net_amount_paisa - inv.paid_paisa)
        for inv in invoices
        if inv.paid_paisa < inv.net_amount_paisa and inv.due_date < today
    )
    collection_rate = (
        round((total_paid_on_invoices / total_billed) * 100.0, 2) if total_billed > 0 else 0.0
    )

    # Student payment status counts across billed students
    stu_billed: dict[uuid.UUID, int] = defaultdict(int)
    stu_paid: dict[uuid.UUID, int] = defaultdict(int)
    for inv in invoices:
        stu_billed[inv.student_id] += inv.net_amount_paisa
        stu_paid[inv.student_id] += inv.paid_paisa
    fully_paid = partially_paid = unpaid = 0
    for sid, billed_amt in stu_billed.items():
        paid_amt = stu_paid[sid]
        if paid_amt >= billed_amt and billed_amt > 0:
            fully_paid += 1
        elif paid_amt > 0:
            partially_paid += 1
        else:
            unpaid += 1

    # Aging breakdown
    current_p = d1_30 = d31_60 = d60_plus = 0
    for inv in invoices:
        bal = max(0, inv.net_amount_paisa - inv.paid_paisa)
        if bal <= 0:
            continue
        days_late = (today - inv.due_date).days
        if days_late <= 0:
            current_p += bal
        elif days_late <= 30:
            d1_30 += bal
        elif days_late <= 60:
            d31_60 += bal
        else:
            d60_plus += bal

    # Payments metrics
    today_collections = 0
    pending_cheque = 0
    method_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    collected_by_month: dict[str, int] = defaultdict(int)
    for p in payments:
        amount = scoped_amounts[p.id] if target_campuses is not None else p.amount_paisa
        if p.status == "pending_clearance" and p.payment_date.strftime("%Y-%m") == period_key:
            pending_cheque += amount
        elif p.status == "confirmed":
            pm = p.payment_date.strftime("%Y-%m")
            collected_by_month[pm] += amount
            if p.payment_date == today:
                today_collections += amount
            if pm == period_key:
                method_totals[p.payment_method][0] += 1
                method_totals[p.payment_method][1] += amount

    billed_by_month: dict[str, int] = defaultdict(int)
    for inv in all_invoices:
        billed_by_month[inv.period_key] += inv.net_amount_paisa

    trend_keys = _prev_month_keys(period_key, 6)
    monthly_trend = [
        s.MonthlyCollectionPointOut(
            period_key=k,
            billed_paisa=billed_by_month.get(k, 0),
            collected_paisa=collected_by_month.get(k, 0),
        )
        for k in trend_keys
    ]

    # Class-wise collection (for period_key)
    class_buckets: dict[tuple[int, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for inv in invoices:
        cname, sort_ord = class_by_enr.get(inv.enrolment_id, ("Unassigned", 999))
        b = class_buckets[(sort_ord, cname)]
        b[0] += inv.net_amount_paisa
        b[1] += inv.paid_paisa
        b[2] += max(0, inv.net_amount_paisa - inv.paid_paisa)

    class_collection = [
        s.ClassCollectionRowOut(
            class_name=cname,
            billed_paisa=vals[0],
            collected_paisa=vals[1],
            outstanding_paisa=vals[2],
        )
        for (_ord, cname), vals in sorted(class_buckets.items())
    ]

    return s.FinanceAnalyticsOut(
        summary=s.FinanceAnalyticsSummaryOut(
            period_key=period_key,
            total_billed_paisa=total_billed,
            confirmed_collection_paisa=total_paid_on_invoices,
            outstanding_fees_paisa=outstanding,
            pending_verification_paisa=pending_verif_paisa,
            overdue_fees_paisa=overdue,
            collection_rate_pct=collection_rate,
            fully_paid_students=fully_paid,
            partially_paid_students=partially_paid,
            unpaid_students=unpaid,
            today_collections_paisa=today_collections,
            pending_cheque_clearance_paisa=pending_cheque,
            unmatched_bank_lines=unmatched_bank,
        ),
        method_breakdown=[
            s.PaymentMethodBreakdownOut(
                payment_method=m, count=vals[0], amount_paisa=vals[1]
            )
            for m, vals in sorted(method_totals.items())
        ],
        monthly_trend=monthly_trend,
        class_collection=class_collection,
        aging=s.FeeAgingBreakdownOut(
            current_paisa=current_p,
            days_1_30_paisa=d1_30,
            days_31_60_paisa=d31_60,
            days_60_plus_paisa=d60_plus,
        ),
    )
