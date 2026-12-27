import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.decisions import decide_record
from app.modules.finance import schemas as s
from app.modules.finance import service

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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_fee_rules(db, actor.school_id)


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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_invoices(db, actor.school_id, student_id=student_id)


@router.get("/reminders", response_model=list[s.FeeReminderOut])
async def list_reminders(
    as_of: date = Query(default_factory=date.today),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_overdue_reminders(db, actor.school_id, as_of)


@router.get("/invoices/{invoice_id}/challan.pdf")
async def download_challan_pdf(
    invoice_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    pdf = await service.render_challan_pdf(db, actor.school_id, invoice_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="challan-{invoice_id}.pdf"'},
    )


@router.post("/payments", response_model=s.FeePaymentOut)
async def collect_payment(
    body: s.PaymentCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    res = await service.collect_payment_with_lock(db, actor, body)
    await db.commit()
    return res


@router.get("/payments", response_model=list[s.FeePaymentOut])
async def list_payments(
    student_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_payments(db, actor.school_id, student_id=student_id)


@router.get("/payments/{payment_id}/receipt.pdf")
async def download_receipt_pdf(
    payment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    payments = await service.list_payments(db, actor.school_id)
    target = next((p for p in payments if p.id == payment_id), None)
    if target is not None:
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


@router.post("/cashbook", response_model=s.CashbookEntryOut)
async def create_cashbook_entry(
    body: s.CashbookEntryCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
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
    return await service.get_daily_cashbook_summary(db, actor.school_id, period_key)


@router.post("/settlements", response_model=s.BankSettlementOut)
async def create_bank_settlement(
    body: s.BankSettlementCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    row = await service.create_and_match_bank_settlement(db, actor, body)
    await db.commit()
    return row


@router.get("/settlements", response_model=list[s.BankSettlementOut])
async def list_bank_settlements(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.list_bank_settlements(db, actor.school_id)


@router.post("/payments/{payment_id}/refund", response_model=s.FeePaymentOut)
async def refund_payment(
    payment_id: uuid.UUID,
    body: s.RefundRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.refund")),
):
    db, actor = tenant_db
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
    return await service.campus_financial_report(db, actor.school_id, period_key)


@router.get("/reports/export.csv")
async def export_finance_csv(
    period_key: str,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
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
