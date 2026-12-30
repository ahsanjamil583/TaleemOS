import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.payroll import schemas as s
from app.modules.payroll import service

router = APIRouter(prefix="/schools/{school_id}/payroll", tags=["payroll"])


@router.post("/salaries", response_model=s.SalaryStructureOut)
async def upsert_salary_structure(
    body: s.SalaryStructureCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.manage", require_school_wide=True)),
):
    db, actor = tenant_db
    row = await service.upsert_salary_structure(db, actor, body)
    await db.commit()
    return row


@router.get("/salaries", response_model=list[s.SalaryStructureOut])
async def list_salary_structures(
    period_key: str | None = Query(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.read", require_school_wide=True)),
):
    db, actor = tenant_db
    return await service.list_salary_structures(db, actor.school_id, period_key)


@router.post("/runs/prepare", response_model=s.PayrollRunOut)
async def prepare_payroll_run(
    body: s.PayrollPrepareRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.prepare", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.prepare_payroll_run(db, actor, body.period_key)
    await db.commit()
    return out


@router.post("/runs/{run_id}/approve", response_model=s.PayrollRunOut)
async def approve_payroll_run(
    run_id: uuid.UUID,
    body: s.PayrollApproveRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.approve", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.approve_payroll_run(
        db, actor, run_id, body.reviewed_revision if body else None
    )
    await db.commit()
    return out


@router.post("/runs/{run_id}/reopen", response_model=s.PayrollRunOut)
async def reopen_payroll_run(
    run_id: uuid.UUID,
    body: s.PayrollReopenRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.approve", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.reopen_approved_payroll_run(db, actor, run_id, body.reason)
    await db.commit()
    return out


@router.post("/runs/{run_id}/payslips/{payslip_id}/pay", response_model=s.SalaryPaymentOut, status_code=201)
async def pay_individual_payslip(
    run_id: uuid.UUID,
    payslip_id: uuid.UUID,
    body: s.SalaryPaymentCreateRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.pay", require_school_wide=True)),
):
    db, actor = tenant_db
    req_hash = compute_request_hash(
        {"run_id": str(run_id), "payslip_id": str(payslip_id), **body.model_dump(mode="json")}
    )
    prior = await check_idempotency_receipt(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        operation="payroll.salary.pay",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if prior is not None:
        return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    out = await service.pay_individual_payslip(db, actor, run_id, payslip_id, body)
    await store_idempotency_receipt(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        operation="payroll.salary.pay",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=201,
        response_body=out.model_dump(mode="json"),
    )
    await db.commit()
    return out


@router.post("/runs/{run_id}/pay-all", response_model=s.PayrollRunOut)
async def pay_bulk_salaries(
    run_id: uuid.UUID,
    body: s.BulkSalaryPayRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^\S+$"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.pay", require_school_wide=True)),
):
    db, actor = tenant_db
    req_hash = compute_request_hash({"run_id": str(run_id), **body.model_dump(mode="json")})
    prior = await check_idempotency_receipt(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        operation="payroll.run.pay_all",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
    )
    if prior is not None:
        return JSONResponse(status_code=prior.response_status, content=prior.response_body)
    out = await service.pay_bulk_salaries(db, actor, run_id, body)
    await store_idempotency_receipt(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        operation="payroll.run.pay_all",
        idempotency_key=idempotency_key,
        request_hash=req_hash,
        response_status=200,
        response_body=out.model_dump(mode="json"),
    )
    await db.commit()
    return out


@router.get("/runs/{run_id}/payments", response_model=list[s.SalaryPaymentOut])
async def list_run_salary_payments(
    run_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "payroll.read", require_school_wide=True)
        or await has_permission(db, actor, "payroll.pay", require_school_wide=True)
    ):
        raise HTTPException(status_code=403, detail="Permission denied: payroll.read")
    return await service.list_run_salary_payments(db, actor.school_id, run_id)


@router.post("/payments/{payment_id}/reverse", response_model=s.FinancialReversalOut)
async def reverse_salary_payment(
    payment_id: uuid.UUID,
    body: s.SalaryPaymentReverseRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.reverse", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.reverse_salary_payment(db, actor, payment_id, body)
    await db.commit()
    return out


@router.get("/payments/{payment_id}/receipt.pdf")
async def download_salary_payment_receipt_pdf(
    payment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    sp, slip, run, acc_name = await service.get_salary_payment_for_actor(db, actor, payment_id)
    pdf = await service.render_salary_payment_receipt_pdf(db, sp, slip, run, acc_name)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="salary-receipt-{sp.reference}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/runs/{run_id}/post", response_model=s.PayrollRunOut)
async def post_payroll_run(
    run_id: uuid.UUID,
    body: s.PayrollPostRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.pay", require_school_wide=True)),
):
    raise HTTPException(
        status_code=409,
        detail="Combined Post Payroll has been replaced by Approve Payroll and Pay Salaries",
    )


@router.post("/runs/{run_id}/add-missing", response_model=s.PayrollRunOut)
async def add_missing_payslips(
    run_id: uuid.UUID,
    body: s.SalariesPaidRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.pay", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.add_missing_payslips(db, actor, run_id, body.paid_on if body else None, body.financial_account_id if body else None)
    await db.commit()
    return out


@router.post("/runs/{run_id}/legacy/{entry_id}/reverse", status_code=204)
async def reverse_legacy_entry(
    run_id: uuid.UUID,
    entry_id: uuid.UUID,
    body: s.LegacyCorrection,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.reverse", require_school_wide=True)),
):
    db, actor = tenant_db
    await service.reverse_legacy_entry(db, actor, run_id, entry_id, body)
    await db.commit()


@router.post("/runs/{run_id}/record-paid", response_model=s.PayrollRunOut)
async def record_salaries_paid(
    run_id: uuid.UUID,
    body: s.SalariesPaidRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.pay", require_school_wide=True)),
):
    db, actor = tenant_db
    out = await service.record_salaries_paid(db, actor, run_id, body.paid_on if body else None, body.financial_account_id if body else None)
    await db.commit()
    return out


@router.get("/my-payslips", response_model=list[s.MyPayslipOut])
async def list_my_payslips(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.list_my_payslips(db, actor)


@router.get("/runs", response_model=list[s.PayrollRunOut])
async def list_payroll_runs(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.read", require_school_wide=True)),
):
    db, actor = tenant_db
    return await service.list_payroll_runs(db, actor.school_id)


@router.get("/payslips/{payslip_id}", response_model=s.PayslipOut)
async def get_payslip(
    payslip_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_payslip_summary(db, actor, payslip_id)


@router.get("/payslips/{payslip_id}/pdf")
async def download_payslip_pdf(
    payslip_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    slip = await service.get_payslip_for_actor(db, actor, payslip_id)
    pdf = await service.render_payslip_pdf(db, slip)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="payslip-{payslip_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
