from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import Settings
from app.core.mailer import send_email, smtp_configured
from app.core.tenancy import TenantContext
from app.modules.finance import schemas as s
from app.modules.finance.accounts_and_sequences import next_sequence_number
from app.modules.finance.models import (
    CashbookEntry,
    FeeAllocation,
    FeeInvoice,
    FeeInvoiceLine,
    FeePayment,
    FeePaymentReviewHistory,
    FeePaymentSubmission,
    FeePaymentSubmissionAllocation,
)
from app.modules.finance.scope import submission_campuses, authorized_submissions
from app.modules.finance.service import allocate_amount_to_lines, assert_period_open, reserve_reference
from app.modules.finance.submissions import _build_submission_out
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import School




async def _find_duplicate_refs(
    db: AsyncSession, school_id: uuid.UUID, submissions: list[FeePaymentSubmission]
) -> set[uuid.UUID]:
    """Identify submissions whose (receiving_account_id, transaction_reference) matches another record."""
    refs = {
        sub.transaction_reference.strip().upper()
        for sub in submissions
        if sub.transaction_reference and sub.transaction_reference.strip()
    }
    if not refs:
        return set()

    confirmed_pairs = set(
        (
            await db.execute(
                select(FeePayment.receiving_account_id, func.upper(func.trim(FeePayment.reference))).where(
                    FeePayment.school_id == school_id,
                    FeePayment.status == "confirmed",
                    func.upper(func.trim(FeePayment.reference)).in_(list(refs)),
                )
            )
        ).all()
    )

    other_subs = (
        await db.execute(
            select(
                FeePaymentSubmission.id,
                FeePaymentSubmission.receiving_account_id,
                FeePaymentSubmission.transaction_reference,
            ).where(
                FeePaymentSubmission.school_id == school_id,
                FeePaymentSubmission.status.in_(["pending", "approved"]),
                func.upper(func.trim(FeePaymentSubmission.transaction_reference)).in_(list(refs)),
            )
        )
    ).all()

    sub_counts: dict[tuple[uuid.UUID | None, str], set[uuid.UUID]] = defaultdict(set)
    for sid, acc_id, ref in other_subs:
        if ref:
            sub_counts[(acc_id, ref.strip().upper())].add(sid)

    flagged: set[uuid.UUID] = set()
    for sub in submissions:
        if not sub.transaction_reference:
            continue
        key = (sub.receiving_account_id, sub.transaction_reference.strip().upper())
        if key in confirmed_pairs and sub.status == "pending":
            flagged.add(sub.id)
        elif len(sub_counts.get(key, set())) > 1:
            flagged.add(sub.id)
    return flagged


async def list_verification_queue(
    db: AsyncSession,
    school_id: uuid.UUID,
    *,
    class_id: uuid.UUID | None = None,
    section_id: uuid.UUID | None = None,
    status_filter: str = "pending",
    payment_method: str | None = None,
    receiving_account_id: uuid.UUID | None = None,
    campus_id: uuid.UUID | None = None,
    allowed_campuses: set[uuid.UUID] | None = None,
    min_amount_paisa: int | None = None,
    max_amount_paisa: int | None = None,
    q: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
) -> s.PaymentVerificationQueueOut:
    if campus_id is not None and allowed_campuses is not None and campus_id not in allowed_campuses:
        raise HTTPException(status_code=403, detail="Campus access denied")
    target_campuses: set[uuid.UUID] | None = (
        {campus_id} if campus_id is not None else allowed_campuses
    )
    today = await db.scalar(select(school_day(school_id)))
    all_subs = list(
        await db.scalars(
            select(FeePaymentSubmission)
            .where(FeePaymentSubmission.school_id == school_id)
            .order_by(FeePaymentSubmission.created_at.desc())
        )
    )
    if target_campuses is not None and all_subs:
        sub_campuses = await submission_campuses(db, school_id, [sub.id for sub in all_subs])
        all_subs = [
            sub
            for sub in all_subs
            if sub_campuses.get(sub.id) and sub_campuses[sub.id] <= target_campuses
        ]
    if class_id or section_id:
        matches = select(FeePaymentSubmissionAllocation.submission_id).join(
            FeeInvoice, FeeInvoice.id == FeePaymentSubmissionAllocation.invoice_id
        ).join(Enrolment, Enrolment.id == FeeInvoice.enrolment_id).join(
            Section, Section.id == Enrolment.section_id
        ).where(FeePaymentSubmissionAllocation.school_id == school_id, FeeInvoice.school_id == school_id,
                Enrolment.school_id == school_id, Section.school_id == school_id)
        if class_id:
            matches = matches.where(Section.class_level_id == class_id)
        if section_id:
            matches = matches.where(Section.id == section_id)
        matching = set(await db.scalars(matches))
        all_subs = [sub for sub in all_subs if sub.id in matching]
    dup_ids = await _find_duplicate_refs(db, school_id, all_subs)

    pending_cnt = 0
    pending_amt = 0
    approved_today = 0
    rejected_today = 0
    for sub in all_subs:
        if sub.status == "pending":
            pending_cnt += 1
            pending_amt += sub.amount_paisa
        elif sub.status == "approved" and sub.reviewed_at and sub.reviewed_at.date() == today:
            approved_today += 1
        elif sub.status == "rejected" and sub.reviewed_at and sub.reviewed_at.date() == today:
            rejected_today += 1

    filtered = [
        sub
        for sub in all_subs
        if (status_filter == "all" or sub.status == status_filter)
        and (not payment_method or sub.payment_method == payment_method)
        and (not receiving_account_id or sub.receiving_account_id == receiving_account_id)
        and (min_amount_paisa is None or sub.amount_paisa >= min_amount_paisa)
        and (max_amount_paisa is None or sub.amount_paisa <= max_amount_paisa)
        and (not date_from or sub.payment_date >= date_from)
        and (not date_to or sub.payment_date <= date_to)
    ]

    built = await _build_submission_out(db, school_id, filtered)
    term = q.strip().lower()
    items: list[s.PaymentSubmissionOut] = []
    for item in built:
        item.possible_duplicate = item.id in dup_ids
        if term:
            haystack = " ".join(
                [
                    item.guardian_name,
                    item.transaction_reference or "",
                    *(a.student_name for a in item.allocations),
                    *(a.invoice_number for a in item.allocations),
                ]
            ).lower()
            if term not in haystack:
                continue
        items.append(item)

    return s.PaymentVerificationQueueOut(
        summary=s.VerificationQueueSummaryOut(
            pending_count=pending_cnt,
            pending_amount_paisa=pending_amt,
            approved_today_count=approved_today,
            rejected_today_count=rejected_today,
            possible_duplicates_count=sum(
                1 for sub in all_subs if sub.status == "pending" and sub.id in dup_ids
            ),
        ),
        items=items,
    )


async def approve_submission(
    db: AsyncSession,
    actor: TenantContext,
    submission_id: uuid.UUID,
    body: s.SubmissionApproveRequest,
    *,
    allowed_campuses: set[uuid.UUID] | None = None,
) -> s.PaymentSubmissionOut:
    sid = actor.school_id
    await db.execute(
        select(
            func.pg_advisory_xact_lock(
                func.hashtextextended(f"sub_approve:{sid}:{submission_id}", 0)
            )
        )
    )
    sub = await db.scalar(
        select(FeePaymentSubmission)
        .where(
            FeePaymentSubmission.school_id == sid,
            FeePaymentSubmission.id == submission_id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Payment submission not found")
    if allowed_campuses is not None:
        sub_c = (await submission_campuses(db, sid, [sub.id])).get(sub.id, set())
        if not sub_c or not sub_c <= allowed_campuses:
            raise HTTPException(status_code=403, detail="Campus access denied for this submission")
    if sub.status != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"Submission is already '{sub.status}' and cannot be approved",
        )

    await assert_period_open(db, sid, sub.payment_date.strftime("%Y-%m"))

    if sub.payment_method == "other":
        raise HTTPException(422, "Please resubmit with a supported payment method")
    sub.transaction_reference = await reserve_reference(
        db, sid, sub.receiving_account_id, sub.transaction_reference
    )
    campuses = (await submission_campuses(db, sid, [sub.id])).get(sub.id, set())
    if body.campus_id and campuses != {body.campus_id}:
        raise HTTPException(403, "Submission does not belong to this campus")

    alloc_rows = list(
        await db.scalars(
            select(FeePaymentSubmissionAllocation).where(
                FeePaymentSubmissionAllocation.school_id == sid,
                FeePaymentSubmissionAllocation.submission_id == sub.id,
            )
        )
    )
    if not alloc_rows:
        raise HTTPException(status_code=422, detail="Submission has no invoice allocations")

    by_student: dict[uuid.UUID, list[FeePaymentSubmissionAllocation]] = defaultdict(list)
    for al in alloc_rows:
        by_student[al.student_id].append(al)

    now_utc = datetime.now(UTC)
    receipt_numbers: list[str] = []
    first_payment_id: uuid.UUID | None = None

    campus_by_invoice = dict((await db.execute(
        select(FeeInvoice.id, Section.campus_id).join(Enrolment, Enrolment.id == FeeInvoice.enrolment_id)
        .join(Section, Section.id == Enrolment.section_id)
        .where(FeeInvoice.school_id == sid, Section.school_id == sid, Enrolment.school_id == sid,
               FeeInvoice.id.in_([a.invoice_id for a in alloc_rows]))
    )).all())
    for student_id, stu_allocs in by_student.items():
        student_campuses = {campus_by_invoice.get(a.invoice_id) for a in stu_allocs}
        stu_total = sum(a.amount_paisa for a in stu_allocs)
        receipt_no = await next_sequence_number(db, sid, "receipt", sub.payment_date.year)
        receipt_numbers.append(receipt_no)

        payment = FeePayment(
            school_id=sid,
            student_id=student_id,
            receipt_number=receipt_no,
            payment_method=sub.payment_method,
            amount_paisa=stu_total,
            payment_date=sub.payment_date,
            reference=sub.transaction_reference,
            submission_id=sub.id,
            receiving_account_id=sub.receiving_account_id,
            status="confirmed",
            created_by_user_id=actor.user_id,
        )
        db.add(payment)
        await db.flush()
        if first_payment_id is None:
            first_payment_id = payment.id

        for al in stu_allocs:
            line_rows = (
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
                        FeeInvoice.id == al.invoice_id,
                        FeeInvoice.student_id == student_id,
                        FeeInvoice.status.in_(["issued", "partial"]),
                    )
                    .order_by(FeeInvoiceLine.id.asc())
                    .with_for_update()
                )
            ).all()
            plan = allocate_amount_to_lines(line_rows, al.amount_paisa)
            touched_invoices: set[FeeInvoice] = set()
            for inv, ln, take in plan:
                ln.paid_paisa += take
                inv.paid_paisa += take
                touched_invoices.add(inv)
                db.add(
                    FeeAllocation(
                        school_id=sid,
                        payment_id=payment.id,
                        invoice_line_id=ln.id,
                        amount_paisa=take,
                    )
                )
            for inv in touched_invoices:
                inv.status = "paid" if inv.paid_paisa >= inv.net_amount_paisa else "partial"

        from app.modules.finance.funding_accounts import resolve_financial_account_for_receiving

        fin_acc_id = await resolve_financial_account_for_receiving(
            db, sid, sub.receiving_account_id, sub.payment_method
        )
        db.add(
            CashbookEntry(
                school_id=sid,
                campus_id=next(iter(student_campuses)) if len(student_campuses) == 1 else None,
                financial_account_id=fin_acc_id,
                entry_date=sub.payment_date,
                entry_type="receipt",
                category="fee_receipt",
                amount_paisa=stu_total,
                description=f"Verified submission {receipt_no}",
                source_payment_id=payment.id,
                status="posted",
                created_by_user_id=actor.user_id,
            )
        )

    sub.status = "approved"
    sub.approved_payment_id = first_payment_id
    sub.reviewed_by_user_id = actor.user_id
    sub.reviewed_at = now_utc
    sub.review_notes = body.notes.strip() if body.notes else None

    db.add(
        FeePaymentReviewHistory(
            school_id=sid,
            submission_id=sub.id,
            action="approved",
            actor_user_id=actor.user_id,
            notes=sub.review_notes,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.submission.approved",
        target_type="fee_payment_submission",
        target_id=str(sub.id),
        metadata={"receipt_numbers": receipt_numbers, "amount_paisa": sub.amount_paisa},
    )

    return (await _build_submission_out(db, sid, [sub]))[0]


async def reject_submission(
    db: AsyncSession,
    actor: TenantContext,
    submission_id: uuid.UUID,
    body: s.SubmissionRejectRequest,
    *,
    allowed_campuses: set[uuid.UUID] | None = None,
) -> s.PaymentSubmissionOut:
    sid = actor.school_id
    sub = await db.scalar(
        select(FeePaymentSubmission)
        .where(
            FeePaymentSubmission.school_id == sid,
            FeePaymentSubmission.id == submission_id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Payment submission not found")
    if allowed_campuses is not None:
        sub_c = (await submission_campuses(db, sid, [sub.id])).get(sub.id, set())
        if not sub_c or not sub_c <= allowed_campuses:
            raise HTTPException(status_code=403, detail="Campus access denied for this submission")
    if sub.status != "pending":
        raise HTTPException(
            status_code=409,
            detail=f"Submission is already '{sub.status}' and cannot be rejected",
        )

    now_utc = datetime.now(UTC)
    sub.status = "rejected"
    sub.rejection_reason = body.reason.strip()
    sub.review_notes = body.notes.strip() if body.notes else None
    sub.reviewed_by_user_id = actor.user_id
    sub.reviewed_at = now_utc

    db.add(
        FeePaymentReviewHistory(
            school_id=sid,
            submission_id=sub.id,
            action="rejected",
            actor_user_id=actor.user_id,
            reason=sub.rejection_reason,
            notes=sub.review_notes,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.submission.rejected",
        target_type="fee_payment_submission",
        target_id=str(sub.id),
        reason=sub.rejection_reason,
    )

    return (await _build_submission_out(db, sid, [sub]))[0]
