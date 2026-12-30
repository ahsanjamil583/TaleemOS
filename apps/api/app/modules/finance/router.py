import uuid
from datetime import date
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import campuses_in_scope, has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.decisions import decide_record
from app.modules.finance import accounts_and_sequences as acct_svc
from app.modules.finance import analytics as analytics_svc
from app.modules.finance import funding_accounts as fa_svc
from app.modules.finance import reconciliation as recon_svc
from app.modules.finance import schemas as s
from app.modules.finance import notices, scope, service
from app.modules.finance import submissions as sub_svc
from app.modules.finance import verification as ver_svc

router = APIRouter(prefix="/schools/{school_id}/finance", tags=["finance"])
hooks_router = APIRouter(prefix="/hooks/payments", tags=["payment-webhooks"])


@router.post("/rules", response_model=s.FeeRuleOut)
async def create_fee_rule(
    body: s.FeeRuleCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_fee_rule(db, actor, body)
    await db.commit()
    return row


@router.get("/rules", response_model=list[s.FeeRuleOut])
async def list_fee_rules(
    status: str = Query(default="all"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_fee_rules(db, actor.school_id, status_filter=status)


@router.patch("/rules/{rule_id}", response_model=s.FeeRuleOut)
async def update_fee_rule(
    rule_id: uuid.UUID,
    body: s.FeeRuleUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.update_fee_rule(db, actor, rule_id, body)
    await db.commit()
    return row


@router.patch("/rules/{rule_id}/status", response_model=s.FeeRuleOut)
async def set_fee_rule_status(
    rule_id: uuid.UUID,
    body: s.FeeRuleStatusUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.set_fee_rule_active(db, actor, rule_id, body.is_active)
    await db.commit()
    return row


@router.delete("/rules/{rule_id}", status_code=204)
async def delete_fee_rule(
    rule_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.delete_fee_rule(db, actor, rule_id)
    await db.commit()


@router.post("/concessions", response_model=s.FeeConcessionOut)
async def create_concession(
    body: s.FeeConcessionCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    row = await service.create_concession(db, actor, body)
    await db.commit()
    return row


@router.get("/concessions", response_model=list[s.FeeConcessionOut])
async def list_concessions(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_concessions(db, actor.school_id)


@router.post("/billing-runs", response_model=s.BillingRunResponse)
async def run_billing(
    body: s.BillingRunRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await service.preview_and_issue_billing_run(db, actor, body)
    if not body.dry_run:
        await db.commit()
    return res


@router.get("/invoices", response_model=list[s.FeeInvoiceOut])
async def list_invoices(
    student_id: uuid.UUID | None = None,
    period_key: str | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str = Query(default=""),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_invoices(
        db,
        actor.school_id,
        student_id=student_id,
        period_key=period_key,
        status_filter=status,
        q=q,
        allowed=await campuses_in_scope(db, actor, "fees.collect"),
    )


@router.get("/reminders", response_model=list[s.FeeReminderOut])
async def list_reminders(
    as_of: date = Query(default_factory=date.today),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_overdue_reminders(db, actor.school_id, as_of, allowed=await campuses_in_scope(db, actor, "fees.collect"))


@router.get("/invoices/{invoice_id}/challan.pdf")
async def download_challan_pdf(
    invoice_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    invoices = await service.list_invoices(db, actor.school_id, allowed=await campuses_in_scope(db, actor, "fees.collect") if actor.context_type == "staff" else None)
    target = next((inv for inv in invoices if inv.id == invoice_id), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Invoice not found")
    await service.assert_guardian_can_view_fees(db, actor, target.student_id)
    pdf = await service.render_challan_pdf(db, actor.school_id, invoice_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="challan-{invoice_id}.pdf"'},
    )


@router.post("/payments", response_model=s.FeePaymentOut)
async def collect_payment(
    body: s.PaymentCreateRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await service.collect_payment_with_lock(db, actor, body)
    await notices.finish(db, request, res)
    return res


@router.get("/payments", response_model=list[s.FeePaymentOut])
async def list_payments(
    student_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_payments(db, actor.school_id, student_id=student_id, allowed=await campuses_in_scope(db, actor, "fees.collect"))


@router.get("/payments/{payment_id}/receipt.pdf")
async def download_receipt_pdf(
    payment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    payments = await service.list_payments(db, actor.school_id, allowed=await campuses_in_scope(db, actor, "fees.collect") if actor.context_type == "staff" else None)
    target = next((p for p in payments if p.id == payment_id), None)
    if target is None:
        raise HTTPException(404, "Payment not found")
    await service.assert_guardian_can_view_fees(db, actor, target.student_id)
    pdf = await service.render_receipt_pdf(db, actor.school_id, payment_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{payment_id}.pdf"'},
    )


@router.get("/students/{student_id}/billing", response_model=s.FamilyBillingSummaryOut)
async def get_student_billing_summary(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_family_billing_summary(db, actor, student_id)


@router.post("/submissions", response_model=s.PaymentSubmissionOut, status_code=201)
async def create_guardian_payment_submission(
    body: s.PaymentSubmissionCreate,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await sub_svc.create_guardian_submission(db, actor, request.app.state.settings, body)
    await notices.finish(db, request, row)
    return row


@router.get("/submissions", response_model=s.PaymentVerificationQueueOut)
async def list_payment_verification_queue(
    class_id: uuid.UUID | None = None,
    section_id: uuid.UUID | None = None,
    status: str = "pending",
    payment_method: str | None = None,
    receiving_account_id: uuid.UUID | None = None,
    campus_id: uuid.UUID | None = None,
    min_amount_paisa: int | None = Query(default=None, ge=0),
    max_amount_paisa: int | None = Query(default=None, ge=0),
    q: str = "",
    date_from: date | None = None,
    date_to: date | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
    return await ver_svc.list_verification_queue(
        db,
        actor.school_id,
        status_filter=status,
        class_id=class_id, section_id=section_id,
        payment_method=payment_method,
        receiving_account_id=receiving_account_id,
        campus_id=campus_id,
        allowed_campuses=allowed_campuses,
        min_amount_paisa=min_amount_paisa,
        max_amount_paisa=max_amount_paisa,
        q=q,
        date_from=date_from,
        date_to=date_to,
    )


@router.post("/submissions/{submission_id}/approve", response_model=s.PaymentSubmissionOut)
async def approve_payment_submission(
    submission_id: uuid.UUID,
    request: Request,
    body: s.SubmissionApproveRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
    row = await ver_svc.approve_submission(
        db,
        actor,
        submission_id,
        body or s.SubmissionApproveRequest(),
        allowed_campuses=allowed_campuses,
    )
    await notices.finish(db, request, row)
    return row


@router.post("/submissions/{submission_id}/reject", response_model=s.PaymentSubmissionOut)
async def reject_payment_submission(
    submission_id: uuid.UUID,
    body: s.SubmissionRejectRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
    row = await ver_svc.reject_submission(
        db,
        actor,
        submission_id,
        body,
        allowed_campuses=allowed_campuses,
    )
    await notices.finish(db, request, row)
    return row


@router.get("/submissions/mine", response_model=list[s.PaymentSubmissionOut])
async def list_my_payment_submissions(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await sub_svc.list_guardian_submissions(db, actor)


@router.post("/submissions/{submission_id}/withdraw", response_model=s.PaymentSubmissionOut)
async def withdraw_my_payment_submission(
    submission_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await sub_svc.withdraw_guardian_submission(db, actor, submission_id)
    await db.commit()
    return row


@router.post("/submissions/{submission_id}/resubmit", response_model=s.PaymentSubmissionOut, status_code=201)
async def resubmit_my_payment_submission(
    submission_id: uuid.UUID,
    body: s.PaymentSubmissionCreate,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await sub_svc.resubmit_guardian_submission(
        db, actor, request.app.state.settings, submission_id, body
    )
    await notices.finish(db, request, row)
    return row


@router.get("/submissions/{submission_id}/proof")
async def download_submission_proof(
    submission_id: uuid.UUID,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    data, media_type, filename = await sub_svc.download_submission_proof(
        db, actor, request.app.state.settings, submission_id
    )
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(filename, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/cashbook", response_model=s.CashbookEntryOut)
async def create_cashbook_entry(
    body: s.CashbookEntryCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    allowed = await campuses_in_scope(db, actor, "fees.collect")
    if allowed is not None:
        if body.campus_id is None and len(allowed) == 1:
            body.campus_id = next(iter(allowed))
        if body.campus_id not in allowed:
            raise HTTPException(403, "Select an authorized campus")
    row = await service.create_cashbook_entry(db, actor, body)
    await db.commit()
    return row


@router.post("/cashbook/{entry_id}/approve", response_model=s.CashbookEntryOut)
async def approve_cashbook_expense(
    entry_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    if not await decide_record(db, actor, "cashbook_entry", entry_id, True):
        await service.approve_cashbook_expense(db, actor, entry_id)
    row = await service.get_cashbook_entry(db, actor.school_id, entry_id)
    await db.commit()
    return row


@router.get("/cashbook", response_model=s.DailyCashbookSummaryOut)
async def get_cashbook_summary(
    period_key: str,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.get_daily_cashbook_summary(db, actor.school_id, period_key, allowed=await campuses_in_scope(db, actor, "fees.collect"))


@router.post("/settlements", response_model=s.BankSettlementOut)
async def create_bank_settlement(
    body: s.BankSettlementCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    row = await recon_svc.record_line(db, actor, body)
    await db.commit()
    return row


@router.get("/settlements", response_model=list[s.BankSettlementOut])
async def list_bank_settlements(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    if await campuses_in_scope(db, actor, "fees.collect") is not None:
        raise HTTPException(403, "School-wide reconciliation permission required")
    return await service.list_bank_settlements(db, actor.school_id)


@router.post("/settlements/import-csv", response_model=s.BankStatementImportResultOut)
async def import_bank_statement_csv(
    body: s.BankStatementCsvImportRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await recon_svc.import_bank_statement_csv(db, actor, body)
    if not body.dry_run:
        await db.commit()
    return res


@router.post("/settlements/{line_id}/match", response_model=s.BankSettlementOut)
async def manually_match_settlement(
    line_id: uuid.UUID,
    body: s.BankSettlementManualMatchRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await recon_svc.manually_match_settlement(db, actor, line_id, body)
    await db.commit()
    return res


@router.get("/analytics", response_model=s.FinanceAnalyticsOut)
async def get_finance_analytics(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    campus_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "fees.collect")
        or await has_permission(db, actor, "records.export")
        or await has_permission(db, actor, "setup.manage")
    ):
        raise HTTPException(status_code=403, detail="Permission denied: finance analytics")
    allowed_campuses: set[uuid.UUID] | None = None
    if not (
        await has_permission(db, actor, "setup.manage", require_school_wide=True)
        or await has_permission(db, actor, "records.export", require_school_wide=True)
    ):
        allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
        if allowed_campuses is not None:
            for perm in ("records.export", "setup.manage"):
                allowed_campuses.update(await campuses_in_scope(db, actor, perm) or set())
    return await analytics_svc.get_finance_analytics(
        db,
        actor.school_id,
        period_key,
        campus_id=campus_id,
        allowed_campuses=allowed_campuses,
    )


@router.post("/payments/{payment_id}/clear", response_model=s.FeePaymentOut)
async def clear_pending_payment(
    request: Request,
    payment_id: uuid.UUID,
    campus_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await service.clear_pending_payment(db, actor, payment_id, campus_id=campus_id)
    await notices.finish(db, request, res)
    return res


@router.get("/students/search", response_model=list[s.FinanceStudentSearchItem])
async def search_finance_students(
    q: str = "",
    limit: int = Query(default=50, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "fees.collect")
        or await has_permission(db, actor, "fees.refund")
        or await has_permission(db, actor, "students.read")
    ):
        raise HTTPException(status_code=403, detail="Permission denied: fees.collect")
    return await acct_svc.search_finance_students(db, actor.school_id, q=q, limit=limit,
        allowed=await campuses_in_scope(db, actor, "fees.collect"))


@router.get("/payment-accounts", response_model=list[s.SchoolPaymentAccountOut])
async def list_payment_accounts(
    active_only: bool = False,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if actor.context_type == "guardian":
        return await acct_svc.list_payment_accounts(db, actor.school_id, active_only=True,
            allowed_campuses=await scope.guardian_campuses(db, actor))
    if not (
        await has_permission(db, actor, "setup.manage")
        or await has_permission(db, actor, "fees.collect")
    ):
        raise HTTPException(status_code=403, detail="Permission denied: setup.manage or fees.collect")
    allowed_campuses: set[uuid.UUID] | None = None
    if not await has_permission(db, actor, "setup.manage", require_school_wide=True):
        allowed_campuses = await campuses_in_scope(db, actor, "fees.collect")
    return await acct_svc.list_payment_accounts(
        db, actor.school_id, active_only=active_only, allowed_campuses=allowed_campuses
    )


@router.post("/payment-accounts", response_model=s.SchoolPaymentAccountOut, status_code=201)
async def create_payment_account(
    body: s.SchoolPaymentAccountCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    if not await has_permission(db, actor, "setup.manage", require_school_wide=True):
        raise HTTPException(403, "School-wide permission required")
    row = await acct_svc.create_payment_account(db, actor, body)
    await db.commit()
    return row


@router.patch("/payment-accounts/{account_id}", response_model=s.SchoolPaymentAccountOut)
async def update_payment_account(
    account_id: uuid.UUID,
    body: s.SchoolPaymentAccountUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    if not await has_permission(db, actor, "setup.manage", require_school_wide=True):
        raise HTTPException(403, "School-wide permission required")
    row = await acct_svc.update_payment_account(db, actor, account_id, body)
    await db.commit()
    return row


@router.get("/number-sequences", response_model=list[s.FinancialSequenceOut])
async def list_number_sequences(
    year: int | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "setup.manage")
        or await has_permission(db, actor, "fees.collect")
    ):
        raise HTTPException(status_code=403, detail="Permission denied: setup.manage or fees.collect")
    return await acct_svc.list_sequences(db, actor.school_id, year=year)


@router.put("/number-sequences", response_model=s.FinancialSequenceOut)
async def update_number_sequence(
    body: s.FinancialSequenceUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await acct_svc.update_sequence_prefix(db, actor, body)
    await db.commit()
    return row


@router.post("/payments/{payment_id}/refund", response_model=s.FeePaymentOut)
async def refund_payment(
    payment_id: uuid.UUID,
    body: s.RefundRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.refund")),
):
    db, actor = tenant_db
    allowed = await campuses_in_scope(db, actor, "fees.refund")
    if allowed is not None:
        if not any(p.id == payment_id for p in await service.list_payments(db, actor.school_id, allowed=allowed)):
            raise HTTPException(403, "Campus access denied")
        if body.campus_id is None and len(allowed) == 1:
            body.campus_id = next(iter(allowed))
        if body.campus_id not in allowed:
            raise HTTPException(403, "Select an authorized campus")
    res = await service.refund_payment(db, actor, payment_id, body)
    await db.commit()
    return res


@router.post("/periods/close", response_model=s.FinancePeriodOut)
async def close_period(
    body: s.PeriodCloseRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.close_finance_period(db, actor, body.period_key)
    await db.commit()
    return row


@router.post("/periods/reopen", response_model=s.FinancePeriodOut)
async def reopen_period(
    body: s.PeriodReopenRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.reopen_finance_period(db, actor, body)
    await db.commit()
    return row


@router.get("/reports/campuses", response_model=s.CampusFinancialReportOut)
async def campus_financial_report(
    period_key: str,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    if not await has_permission(db, actor, "records.export", require_school_wide=True):
        raise HTTPException(403, "School-wide permission required")
    return await service.campus_financial_report(db, actor.school_id, period_key)


@router.get("/reports/export.csv")
async def export_finance_csv(
    period_key: str,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    if not await has_permission(db, actor, "records.export", require_school_wide=True):
        raise HTTPException(403, "School-wide permission required")
    csv_body = await service.export_finance_csv(db, actor.school_id, period_key)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="finance-{period_key}.csv"'},
    )


@router.post("/providers", response_model=s.ProviderBindingOut)
async def upsert_provider_binding(
    body: s.ProviderBindingCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.upsert_provider_binding(db, actor, body)
    await db.commit()
    return s.ProviderBindingOut(
        id=row.id,
        school_id=row.school_id,
        provider_code=row.provider_code,
        account_ref=s.ProviderBindingOut.mask_ref(row.account_ref),
        sandbox_mode=row.sandbox_mode,
        is_enabled=row.is_enabled,
    )


@router.get("/providers", response_model=list[s.ProviderBindingOut])
async def list_provider_bindings(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_provider_bindings(db, actor.school_id)


@router.post("/online/intents", response_model=s.OnlineIntentOut)
async def create_online_intent(
    body: s.OnlineIntentCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await service.create_online_payment_intent(db, actor, body)
    await db.commit()
    return row


@router.get("/online/redirect-status", response_model=s.OnlineIntentOut)
async def get_redirect_status(
    intent_ref: str,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_redirect_intent_status(db, actor, intent_ref)


async def _get_webhook_db(request: Request):
    async with request.app.state.db_session_factory() as session:
        yield session


@hooks_router.post("/{provider_code}")
async def receive_payment_webhook(
    provider_code: str,
    request: Request,
    db: AsyncSession = Depends(_get_webhook_db),
):
    from app.modules.auth.service import check_db_throttle, get_client_ip, record_db_attempt

    client_ip = get_client_ip(request)
    rate_bucket = f"webhook:{provider_code}:{client_ip}"
    await check_db_throttle(
        db,
        rate_bucket,
        max_attempts=30,
        window_seconds=60,
        detail="Too many webhook requests",
    )
    await record_db_attempt(db, rate_bucket)
    await db.commit()

    raw_body = await request.body()
    try:
        body = s.ProviderWebhookPayload.model_validate_json(raw_body)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Invalid webhook payload") from exc

    res = await service.process_verified_provider_webhook(
        db,
        provider_code,
        body,
        raw_body=raw_body,
        timestamp_header=request.headers.get("x-webhook-timestamp"),
        signature_header=request.headers.get("x-webhook-signature"),
    )
    await db.commit()
    return res

@router.put("/payment-accounts/{account_id}/qr", response_model=s.SchoolPaymentAccountOut)
async def set_payment_qr(
    account_id: uuid.UUID, request: Request, image: s.PaymentQRCode | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    if not await has_permission(db, actor, "setup.manage", require_school_wide=True):
        raise HTTPException(403, "School-wide setup permission required")
    row = await acct_svc.set_payment_qr(db, actor, account_id, request.app.state.settings, image)
    await db.commit()
    return row


@router.get("/payment-accounts/{account_id}/qr")
async def get_payment_qr(
    account_id: uuid.UUID, request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    accounts = await list_payment_accounts(active_only=True, tenant_db=tenant_db)
    account = next((a for a in accounts if a.id == account_id), None)
    if not account or not account.qr_file_id:
        raise HTTPException(404, "Payment QR unavailable")
    content, mime, _ = await sub_svc.read_finance_file(db, actor, request.app.state.settings, account.qr_file_id)
    if mime not in ("image/png", "image/jpeg"):
        raise HTTPException(404, "Payment QR unavailable")
    return Response(content, media_type=mime, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.get("/verification-sections", response_model=list[s.VerificationSection])
async def verification_sections(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await scope.verification_sections(db, actor.school_id, await campuses_in_scope(db, actor, "fees.collect"))


@router.get("/reports/fees/{kind}.{fmt}")
async def export_fee_report(
    kind: Literal["collections", "accountants", "verification", "outstanding", "overdue", "ledger", "reconciliation"],
    fmt: Literal["csv", "pdf"], period_key: str = Query(pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    from app.modules.finance.reports import export_fees
    db, actor = tenant_db
    if not any([await has_permission(db, actor, perm, require_school_wide=True)
                for perm in ("fees.collect", "records.export", "setup.manage")]):
        raise HTTPException(403, "School-wide financial reporting permission required")
    data = await export_fees(db, actor.school_id, kind, fmt, period_key)
    return Response(data, media_type="text/csv" if fmt == "csv" else "application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{kind}-{period_key}.{fmt}"',
                             "Cache-Control": "private, no-store"})


async def _require_any_finance_perm(
    db: AsyncSession, actor: TenantContext, perms: tuple[str, ...]
) -> set[uuid.UUID] | None:
    if any([await has_permission(db, actor, p, require_school_wide=True) for p in perms]):
        return None
    allowed: set[uuid.UUID] = set()
    has_any = False
    for p in perms:
        if await has_permission(db, actor, p):
            has_any = True
            allowed.update(await campuses_in_scope(db, actor, p) or set())
    if not has_any:
        raise HTTPException(status_code=403, detail="Permission denied")
    return allowed


@router.get("/funding-accounts", response_model=s.FinancialAccountsSummaryOut)
async def list_funding_accounts(
    active_only: bool = False,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    allowed = await _require_any_finance_perm(
        db,
        actor,
        ("fees.collect", "fees.refund", "payroll.pay", "finance.accounts.manage", "finance.funds.add", "finance.transfer", "setup.manage"),
    )
    return await fa_svc.list_financial_accounts(
        db, actor.school_id, allowed=allowed, active_only=active_only
    )


@router.post("/funding-accounts", response_model=s.FinancialAccountOut, status_code=201)
async def create_funding_account(
    body: s.FinancialAccountCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("finance.accounts.manage")),
):
    db, actor = tenant_db
    allowed = await campuses_in_scope(db, actor, "finance.accounts.manage")
    if allowed is not None:
        if body.campus_id is None and len(allowed) == 1:
            body.campus_id = next(iter(allowed))
        if body.campus_id not in allowed:
            raise HTTPException(status_code=403, detail="Select an authorized campus")
    row = await fa_svc.create_financial_account(db, actor, body)
    await db.commit()
    return row


@router.patch("/funding-accounts/{account_id}", response_model=s.FinancialAccountOut)
async def update_funding_account(
    account_id: uuid.UUID,
    body: s.FinancialAccountUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("finance.accounts.manage")),
):
    db, actor = tenant_db
    row = await fa_svc.update_financial_account(db, actor, account_id, body)
    await db.commit()
    return row


@router.get("/funds", response_model=list[s.FinancialContributionOut])
async def list_funds(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    allowed = await _require_any_finance_perm(
        db, actor, ("finance.funds.add", "fees.collect", "finance.accounts.manage", "setup.manage")
    )
    return await fa_svc.list_contributions(db, actor.school_id, allowed=allowed)


@router.post("/funds", response_model=s.FinancialContributionOut, status_code=201)
async def add_funds(
    body: s.FinancialContributionCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("finance.funds.add")),
):
    db, actor = tenant_db
    allowed = await campuses_in_scope(db, actor, "finance.funds.add")
    if allowed is not None:
        if body.campus_id is None and len(allowed) == 1:
            body.campus_id = next(iter(allowed))
        if body.campus_id not in allowed:
            raise HTTPException(status_code=403, detail="Select an authorized campus")
    row = await fa_svc.add_funds(db, actor, body)
    await db.commit()
    return row


@router.get("/transfers", response_model=list[s.FinancialAccountTransferOut])
async def list_account_transfers(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    allowed = await _require_any_finance_perm(
        db, actor, ("finance.transfer", "fees.collect", "finance.accounts.manage", "setup.manage")
    )
    return await fa_svc.list_transfers(db, actor.school_id, allowed=allowed)


@router.post("/transfers", response_model=s.FinancialAccountTransferOut, status_code=201)
async def create_account_transfer(
    body: s.FinancialAccountTransferCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("finance.transfer")),
):
    db, actor = tenant_db
    row = await fa_svc.transfer_between_accounts(db, actor, body)
    await db.commit()
    return row
