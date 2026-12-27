import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.payroll import schemas as s
from app.modules.payroll import service
from app.modules.payroll.models import PayrollRun, Payslip

router = APIRouter(prefix="/schools/{school_id}/payroll", tags=["payroll"])


@router.post("/salaries", response_model=s.SalaryStructureOut)
async def upsert_salary_structure(
    body: s.SalaryStructureCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.upsert_salary_structure(db, actor, body)
    await db.commit()
    return row


@router.get("/salaries", response_model=list[s.SalaryStructureOut])
async def list_salary_structures(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.read")),
):
    db, actor = tenant_db
    return await service.list_salary_structures(db, actor.school_id)


@router.post("/runs/prepare", response_model=s.PayrollRunOut)
async def prepare_payroll_run(
    body: s.PayrollPrepareRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.read")),
):
    db, actor = tenant_db
    out = await service.prepare_payroll_run(db, actor, body.period_key)
    await db.commit()
    return out


@router.post("/runs/{run_id}/post", response_model=s.PayrollRunOut)
async def post_payroll_run(
    run_id: uuid.UUID,
    body: s.SalariesPaidRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.post_payroll_run(db, actor, run_id, body.paid_on if body else None)
    await db.commit()
    return out


@router.post("/runs/{run_id}/add-missing", response_model=s.PayrollRunOut)
async def add_missing_payslips(
    run_id: uuid.UUID,
    body: s.SalariesPaidRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.add_missing_payslips(db, actor, run_id, body.paid_on if body else None)
    await db.commit()
    return out


@router.post("/runs/{run_id}/record-paid", response_model=s.PayrollRunOut)
async def record_salaries_paid(
    run_id: uuid.UUID,
    body: s.SalariesPaidRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.record_salaries_paid(db, actor, run_id, body.paid_on if body else None)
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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("payroll.read")),
):
    db, actor = tenant_db
    runs = list(
        await db.scalars(
            select(PayrollRun)
            .where(PayrollRun.school_id == actor.school_id)
            .order_by(PayrollRun.created_at.desc())
        )
    )
    in_cashbook = await service.cashbook_totals(db, actor.school_id, [run.id for run in runs])
    out = []
    for run in runs:
        slips = list(
            await db.scalars(
                select(Payslip).where(
                    Payslip.school_id == actor.school_id, Payslip.payroll_run_id == run.id
                )
            )
        )
        out.append(service._run_to_out(run, slips, in_cashbook.get(run.id, 0)))
    return out


@router.get("/payslips/{payslip_id}", response_model=s.PayslipOut)
async def get_payslip(
    payslip_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_payslip_for_actor(db, actor, payslip_id)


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
        headers={"Content-Disposition": f'attachment; filename="payslip-{payslip_id}.pdf"', "Cache-Control": "no-store"},
    )
