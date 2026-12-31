from __future__ import annotations

import base64
import binascii
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import Settings
from app.core.policy import campuses_in_scope, has_permission
from app.core.tenancy import TenantContext
from app.modules.files.models import StoredFile
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.finance import schemas as s
from app.modules.finance.scope import authorized_submissions, submission_campuses, campus_enrolments
from app.modules.finance.models import (
    FeeInvoice,
    FeePaymentReviewHistory,
    FeePaymentSubmission,
    FeePaymentSubmissionAllocation,
    SchoolPaymentAccount,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student

MAX_PROOF_BYTES = 5 * 1024 * 1024
ALLOWED_PROOF_TYPES = frozenset({"application/pdf", "image/png", "image/jpeg"})


async def _resolve_guardian(db: AsyncSession, actor: TenantContext) -> Guardian:
    if actor.context_type != "guardian":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only guardians can manage payment proof submissions here",
        )
    guardian = await db.scalar(
        select(Guardian).where(
            Guardian.school_id == actor.school_id,
            Guardian.membership_id == actor.membership_id,
            Guardian.status == "active",
        )
    )
    if guardian is None:
        raise HTTPException(status_code=403, detail="Active guardian profile not found")
    return guardian


async def _verify_guardian_allocations(
    db: AsyncSession,
    actor: TenantContext,
    guardian: Guardian,
    body: s.PaymentSubmissionCreate,
) -> None:
    if sum(a.amount_paisa for a in body.allocations) != body.amount_paisa:
        raise HTTPException(
            status_code=422,
            detail="Allocated invoice amounts must equal the total amount paid",
        )

    now = datetime.now(UTC)
    student_ids = {a.student_id for a in body.allocations}
    links = list(
        await db.scalars(
            select(StudentGuardianLink).where(
                StudentGuardianLink.school_id == actor.school_id,
                StudentGuardianLink.guardian_id == guardian.id,
                StudentGuardianLink.student_id.in_(list(student_ids)),
                StudentGuardianLink.verification_status == "verified",
                StudentGuardianLink.revoked_at.is_(None),
                StudentGuardianLink.can_view_fees.is_(True),
                or_(
                    StudentGuardianLink.expires_at.is_(None),
                    StudentGuardianLink.expires_at > now,
                ),
            )
        )
    )
    authorized_students = {lnk.student_id for lnk in links}
    if not student_ids.issubset(authorized_students):
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to submit fee proofs for one or more selected students",
        )

    invoice_ids = [a.invoice_id for a in body.allocations]
    if len(invoice_ids) != len(set(invoice_ids)):
        raise HTTPException(status_code=422, detail="Duplicate invoice in allocations")

    invoices = {
        inv.id: inv
        for inv in await db.scalars(
            select(FeeInvoice).where(
                FeeInvoice.school_id == actor.school_id,
                FeeInvoice.id.in_(invoice_ids),
            )
        )
    }
    for alloc in body.allocations:
        inv = invoices.get(alloc.invoice_id)
        if inv is None or inv.student_id != alloc.student_id:
            raise HTTPException(status_code=404, detail="Selected challan was not found")
        if inv.status in ("paid", "void"):
            raise HTTPException(
                status_code=409,
                detail=f"Challan {inv.invoice_number} is already {inv.status}",
            )
        open_balance = max(0, inv.net_amount_paisa - inv.paid_paisa)
        if alloc.amount_paisa > open_balance:
            raise HTTPException(
                status_code=422,
                detail=f"Amount for {inv.invoice_number} exceeds remaining balance",
            )


async def store_finance_file(
    db: AsyncSession,
    actor: TenantContext,
    settings: Settings,
    body: s.PaymentSubmissionCreate | s.PaymentQRCode,
) -> StoredFile:
    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status_code=422, detail="Invalid base64 payment proof file")

    max_bytes = min(settings.max_upload_bytes, MAX_PROOF_BYTES)
    outcome = quarantine_and_scan_file(
        storage_root=settings.local_storage_root,
        school_id=actor.school_id,
        filename=body.filename,
        declared_content_type=body.content_type.strip().lower(),
        raw_bytes=raw_bytes,
        max_bytes=max_bytes,
        malware_scanner_backend=settings.malware_scanner_backend,
        malware_scan_required=settings.malware_scan_required,
        clamd_host=settings.clamd_host,
        clamd_port=settings.clamd_port,
    )
    if isinstance(body, s.PaymentQRCode) and outcome.detected_content_type not in ("image/png", "image/jpeg"):
        raise HTTPException(422, "Upload a PNG or JPEG QR code")
    if outcome.scan_status == "quarantined":
        raise HTTPException(
            status_code=503,
            detail=outcome.rejection_reason
            or "File was held in quarantine because mandatory antivirus scanning is currently unavailable",
        )
    if outcome.scan_status != "approved" or outcome.detected_content_type not in ALLOWED_PROOF_TYPES:
        raise HTTPException(
            status_code=422,
            detail=outcome.rejection_reason or "Only JPG, PNG, or PDF files up to 5 MB are allowed",
        )

    is_qr = isinstance(body, s.PaymentQRCode)
    record = StoredFile(
        school_id=actor.school_id,
        uploaded_by_user_id=actor.user_id,
        original_filename=outcome.original_filename,
        display_name=outcome.original_filename,
        storage_key=outcome.storage_key,
        declared_content_type=body.content_type.strip().lower(),
        detected_content_type=outcome.detected_content_type,
        size_bytes=outcome.size_bytes,
        sha256_hex=outcome.sha256_hex,
        category="payment_qr" if is_qr else "payment_proofs",
        classification="financial_evidence",
        source_module="finance",
        scan_status="approved",
        malware_scan_status=outcome.malware_scan_status,
        malware_scan_engine=outcome.malware_scan_engine,
        malware_scanned_at=outcome.malware_scanned_at,
        reviewed_at=datetime.now(UTC),
    )
    db.add(record)
    await db.flush()
    return record


async def _build_submission_out(
    db: AsyncSession,
    school_id: uuid.UUID,
    submissions: list[FeePaymentSubmission],
) -> list[s.PaymentSubmissionOut]:
    if not submissions:
        return []
    sub_ids = [sub.id for sub in submissions]
    guardian_ids = list({sub.guardian_id for sub in submissions})
    acct_ids = list({sub.receiving_account_id for sub in submissions if sub.receiving_account_id})
    file_ids = list({sub.proof_file_id for sub in submissions if sub.proof_file_id})

    guardians = {
        g.id: g.full_name
        for g in await db.scalars(
            select(Guardian).where(Guardian.school_id == school_id, Guardian.id.in_(guardian_ids))
        )
    }
    accounts = (
        {
            a.id: a.label
            for a in await db.scalars(
                select(SchoolPaymentAccount).where(
                    SchoolPaymentAccount.school_id == school_id,
                    SchoolPaymentAccount.id.in_(acct_ids),
                )
            )
        }
        if acct_ids
        else {}
    )
    files = (
        {
            f.id: f.original_filename
            for f in await db.scalars(
                select(StoredFile).where(StoredFile.school_id == school_id, StoredFile.id.in_(file_ids))
            )
        }
        if file_ids
        else {}
    )

    alloc_rows = (
        await db.execute(
            select(
                FeePaymentSubmissionAllocation,
                Student.full_name,
                FeeInvoice.invoice_number,
                FeeInvoice.period_key,
            )
            .join(
                Student,
                and_(
                    Student.school_id == FeePaymentSubmissionAllocation.school_id,
                    Student.id == FeePaymentSubmissionAllocation.student_id,
                ),
            )
            .join(
                FeeInvoice,
                and_(
                    FeeInvoice.school_id == FeePaymentSubmissionAllocation.school_id,
                    FeeInvoice.id == FeePaymentSubmissionAllocation.invoice_id,
                ),
            )
            .where(
                FeePaymentSubmissionAllocation.school_id == school_id,
                FeePaymentSubmissionAllocation.submission_id.in_(sub_ids),
            )
        )
    ).all()
    allocs_by_sub: dict[uuid.UUID, list[s.SubmissionAllocationOut]] = {}
    for al, sname, inv_no, pkey in alloc_rows:
        allocs_by_sub.setdefault(al.submission_id, []).append(
            s.SubmissionAllocationOut(
                id=al.id,
                student_id=al.student_id,
                student_name=sname,
                invoice_id=al.invoice_id,
                invoice_number=inv_no,
                period_key=pkey,
                amount_paisa=al.amount_paisa,
            )
        )

    hist_rows = list(
        await db.scalars(
            select(FeePaymentReviewHistory)
            .where(
                FeePaymentReviewHistory.school_id == school_id,
                FeePaymentReviewHistory.submission_id.in_(sub_ids),
            )
            .order_by(FeePaymentReviewHistory.created_at.asc())
        )
    )
    hist_by_sub: dict[uuid.UUID, list[s.SubmissionReviewHistoryOut]] = {}
    for h in hist_rows:
        hist_by_sub.setdefault(h.submission_id, []).append(
            s.SubmissionReviewHistoryOut(
                id=h.id,
                action=h.action,
                reason=h.reason,
                notes=h.notes,
                created_at=h.created_at,
            )
        )

    return [
        s.PaymentSubmissionOut(
            id=sub.id,
            school_id=sub.school_id,
            guardian_id=sub.guardian_id,
            guardian_name=guardians.get(sub.guardian_id, "Guardian"),
            payment_method=sub.payment_method,
            receiving_account_id=sub.receiving_account_id,
            receiving_account_label=accounts.get(sub.receiving_account_id)
            if sub.receiving_account_id
            else None,
            amount_paisa=sub.amount_paisa,
            payment_date=sub.payment_date,
            transaction_reference=sub.transaction_reference,
            notes=sub.notes,
            proof_file_id=sub.proof_file_id,
            proof_filename=files.get(sub.proof_file_id) if sub.proof_file_id else None,
            status=sub.status,
            rejection_reason=sub.rejection_reason,
            review_notes=sub.review_notes,
            reviewed_at=sub.reviewed_at,
            approved_payment_id=sub.approved_payment_id,
            superseded_by_id=sub.superseded_by_id,
            created_at=sub.created_at,
            allocations=allocs_by_sub.get(sub.id, []),
            history=hist_by_sub.get(sub.id, []),
        )
        for sub in submissions
    ]


async def create_guardian_submission(
    db: AsyncSession,
    actor: TenantContext,
    settings: Settings,
    body: s.PaymentSubmissionCreate,
    *,
    action_label: str = "submitted",
) -> s.PaymentSubmissionOut:
    guardian = await _resolve_guardian(db, actor)
    await _verify_guardian_allocations(db, actor, guardian, body)
    if body.payment_method == "other":
        raise HTTPException(422, "Choose a supported transfer or deposit method")

    if body.receiving_account_id is not None:
        acc = await db.scalar(
            select(SchoolPaymentAccount).where(
                SchoolPaymentAccount.school_id == actor.school_id,
                SchoolPaymentAccount.id == body.receiving_account_id,
                SchoolPaymentAccount.is_active.is_(True),
            )
        )
        if acc is None:
            raise HTTPException(status_code=404, detail="Selected receiving account is not active")

        if acc.campus_id is not None:
            count = await db.scalar(select(func.count()).select_from(FeeInvoice).where(
                FeeInvoice.school_id == actor.school_id,
                FeeInvoice.id.in_([a.invoice_id for a in body.allocations]),
                FeeInvoice.enrolment_id.in_(campus_enrolments(actor.school_id, {acc.campus_id})),
            ))
            if count != len(body.allocations):
                raise HTTPException(403, "Choose a receiving account valid for every selected invoice")
    tx_ref = (body.transaction_reference or "").strip().upper()
    if not tx_ref:
        raise HTTPException(422, "Enter the bank or wallet transaction reference")
    if tx_ref:
        await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(
            f"proof:{actor.school_id}:{guardian.id}:{tx_ref}", 0))))
        dup = await db.scalar(
            select(FeePaymentSubmission.id).where(
                FeePaymentSubmission.school_id == actor.school_id,
                FeePaymentSubmission.guardian_id == guardian.id,
                func.upper(func.trim(FeePaymentSubmission.transaction_reference)) == tx_ref,
                FeePaymentSubmission.amount_paisa == body.amount_paisa,
                FeePaymentSubmission.status == "pending",
            )
        )
        if dup is not None:
            raise HTTPException(
                status_code=409,
                detail="A pending submission with this transaction reference and amount already exists",
            )

    proof = await store_finance_file(db, actor, settings, body)

    sub = FeePaymentSubmission(
        school_id=actor.school_id,
        guardian_id=guardian.id,
        submitted_by_user_id=actor.user_id,
        payment_method=body.payment_method,
        receiving_account_id=body.receiving_account_id,
        amount_paisa=body.amount_paisa,
        payment_date=body.payment_date,
        transaction_reference=tx_ref,
        notes=body.notes.strip() if body.notes else None,
        proof_file_id=proof.id,
        status="pending",
    )
    db.add(sub)
    await db.flush()

    for alloc in body.allocations:
        db.add(
            FeePaymentSubmissionAllocation(
                school_id=actor.school_id,
                submission_id=sub.id,
                student_id=alloc.student_id,
                invoice_id=alloc.invoice_id,
                amount_paisa=alloc.amount_paisa,
            )
        )

    db.add(
        FeePaymentReviewHistory(
            school_id=actor.school_id,
            submission_id=sub.id,
            action=action_label,
            actor_user_id=actor.user_id,
            notes=sub.notes,
        )
    )
    await db.flush()

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"finance.submission.{action_label}",
        target_type="fee_payment_submission",
        target_id=str(sub.id),
        metadata={"amount_paisa": sub.amount_paisa, "method": sub.payment_method},
    )
    return (await _build_submission_out(db, actor.school_id, [sub]))[0]


async def list_guardian_submissions(
    db: AsyncSession, actor: TenantContext
) -> list[s.PaymentSubmissionOut]:
    guardian = await _resolve_guardian(db, actor)
    rows = list(
        await db.scalars(
            select(FeePaymentSubmission)
            .where(
                FeePaymentSubmission.school_id == actor.school_id,
                FeePaymentSubmission.guardian_id == guardian.id,
            )
            .order_by(FeePaymentSubmission.created_at.desc())
        )
    )
    visible = await authorized_submissions(db, actor.school_id, guardian.id)
    return await _build_submission_out(db, actor.school_id, [row for row in rows if row.id in visible])


async def withdraw_guardian_submission(
    db: AsyncSession, actor: TenantContext, submission_id: uuid.UUID
) -> s.PaymentSubmissionOut:
    guardian = await _resolve_guardian(db, actor)
    sub = await db.scalar(
        select(FeePaymentSubmission)
        .where(
            FeePaymentSubmission.school_id == actor.school_id,
            FeePaymentSubmission.id == submission_id,
            FeePaymentSubmission.guardian_id == guardian.id,
        )
        .with_for_update()
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    if sub.status != "pending":
        raise HTTPException(
            status_code=409, detail="Only pending submissions can be withdrawn"
        )
    sub.status = "withdrawn"
    db.add(
        FeePaymentReviewHistory(
            school_id=actor.school_id,
            submission_id=sub.id,
            action="withdrawn",
            actor_user_id=actor.user_id,
        )
    )
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.submission.withdrawn",
        target_type="fee_payment_submission",
        target_id=str(sub.id),
    )
    return (await _build_submission_out(db, actor.school_id, [sub]))[0]


async def resubmit_guardian_submission(
    db: AsyncSession,
    actor: TenantContext,
    settings: Settings,
    submission_id: uuid.UUID,
    body: s.PaymentSubmissionCreate,
) -> s.PaymentSubmissionOut:
    guardian = await _resolve_guardian(db, actor)
    old = await db.scalar(
        select(FeePaymentSubmission)
        .where(
            FeePaymentSubmission.school_id == actor.school_id,
            FeePaymentSubmission.id == submission_id,
            FeePaymentSubmission.guardian_id == guardian.id,
        )
        .with_for_update()
    )
    if old is None:
        raise HTTPException(status_code=404, detail="Submission not found")
    if old.status not in ("rejected", "withdrawn"):
        raise HTTPException(
            status_code=409,
            detail="Only rejected or withdrawn submissions can be resubmitted",
        )
    created = await create_guardian_submission(
        db, actor, settings, body, action_label="resubmitted"
    )
    old.status = "superseded"
    old.superseded_by_id = created.id
    await db.flush()
    return created


async def download_submission_proof(
    db: AsyncSession,
    actor: TenantContext,
    settings: Settings,
    submission_id: uuid.UUID,
) -> tuple[bytes, str, str]:
    sub = await db.scalar(
        select(FeePaymentSubmission).where(
            FeePaymentSubmission.school_id == actor.school_id,
            FeePaymentSubmission.id == submission_id,
        )
    )
    if sub is None or sub.proof_file_id is None:
        raise HTTPException(status_code=404, detail="Payment proof not found")

    if actor.context_type == "guardian":
        guardian = await _resolve_guardian(db, actor)
        if sub.guardian_id != guardian.id or sub.id not in await authorized_submissions(db, actor.school_id, guardian.id):
            raise HTTPException(status_code=403, detail="Access denied to this payment proof")
    else:
        if not (
            await has_permission(db, actor, "fees.collect")
            or await has_permission(db, actor, "fees.refund")
        ):
            raise HTTPException(status_code=403, detail="Permission denied: fees.collect")
        allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
        if allowed_campuses is not None:
            campuses = (await submission_campuses(db, actor.school_id, [sub.id])).get(sub.id)
            if not campuses or not campuses <= allowed_campuses:
                raise HTTPException(status_code=403, detail="Campus access denied to this proof")

    return await read_finance_file(db, actor, settings, sub.proof_file_id)


async def read_finance_file(db, actor, settings, file_id):
    rec = await db.scalar(
        select(StoredFile).where(
            StoredFile.school_id == actor.school_id, StoredFile.id == file_id, StoredFile.scan_status == "approved"
        )
    )
    if rec is None:
        raise HTTPException(status_code=404, detail="Stored proof file not found")

    target_path = Path(settings.local_storage_root) / "approved" / rec.storage_key
    if not target_path.is_file():
        raise HTTPException(status_code=404, detail="Proof file missing from storage")

    return target_path.read_bytes(), rec.detected_content_type, rec.original_filename
