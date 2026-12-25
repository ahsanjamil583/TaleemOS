import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.payroll import schemas as s
from app.modules.payroll.models import PayrollRun, Payslip, SalaryStructure
from app.modules.staff.models import StaffProfile
from app.modules.staff_ops.models import StaffLeaveRequest
from app.modules.tenancy.models import Membership


def compute_net_pay_paisa(
    base_salary_paisa: int,
    allowances_paisa: int,
    deductions_paisa: int,
    unpaid_leave_days: int,
) -> tuple[int, int]:
    """Compute (leave_deduction_paisa, net_pay_paisa) using integer paisa only."""
    daily_rate = base_salary_paisa // 30
    leave_deduction = daily_rate * max(0, unpaid_leave_days)
    net = max(0, base_salary_paisa + allowances_paisa - deductions_paisa - leave_deduction)
    return leave_deduction, net


async def upsert_salary_structure(
    db: AsyncSession, actor: TenantContext, body: s.SalaryStructureCreate
) -> SalaryStructure:
    existing = list(
        await db.scalars(
            select(SalaryStructure).where(
                SalaryStructure.school_id == actor.school_id,
                SalaryStructure.staff_id == body.staff_id,
                SalaryStructure.is_active.is_(True),
            )
        )
    )
    for row in existing:
        row.is_active = False
    sal = SalaryStructure(school_id=actor.school_id, is_active=True, **body.model_dump())
    db.add(sal)
    await db.flush()
    return sal


async def list_salary_structures(db: AsyncSession, school_id: uuid.UUID) -> list[SalaryStructure]:
    return list(
        await db.scalars(
            select(SalaryStructure)
            .where(SalaryStructure.school_id == school_id, SalaryStructure.is_active.is_(True))
        )
    )


async def prepare_payroll_run(
    db: AsyncSession, actor: TenantContext, period_key: str
) -> s.PayrollRunOut:
    sid = actor.school_id
    existing = await db.scalar(
        select(PayrollRun).where(PayrollRun.school_id == sid, PayrollRun.period_key == period_key)
    )
    if existing is not None:
        slips = list(
            await db.scalars(
                select(Payslip).where(Payslip.school_id == sid, Payslip.payroll_run_id == existing.id)
            )
        )
        return _run_to_out(existing, slips)

    structures = await list_salary_structures(db, sid)
    unpaid_leaves = list(
        await db.scalars(
            select(StaffLeaveRequest).where(
                StaffLeaveRequest.school_id == sid,
                StaffLeaveRequest.status == "approved",
                StaffLeaveRequest.leave_type == "unpaid",
            )
        )
    )
    unpaid_by_staff: dict[uuid.UUID, int] = {}
    for lv in unpaid_leaves:
        if lv.start_date.strftime("%Y-%m") == period_key:
            unpaid_by_staff[lv.staff_id] = unpaid_by_staff.get(lv.staff_id, 0) + lv.days_count

    run = PayrollRun(
        school_id=sid,
        period_key=period_key,
        status="prepared",
        total_net_paisa=0,
        prepared_by_user_id=actor.user_id,
    )
    db.add(run)
    await db.flush()

    slips: list[Payslip] = []
    total_net = 0
    for st in structures:
        unpaid_days = unpaid_by_staff.get(st.staff_id, 0)
        leave_ded, net = compute_net_pay_paisa(
            st.base_salary_paisa, st.allowances_paisa, st.deductions_paisa, unpaid_days
        )
        slip = Payslip(
            school_id=sid,
            payroll_run_id=run.id,
            staff_id=st.staff_id,
            base_salary_paisa=st.base_salary_paisa,
            allowances_paisa=st.allowances_paisa,
            deductions_paisa=st.deductions_paisa,
            unpaid_leave_days=unpaid_days,
            leave_deduction_paisa=leave_ded,
            net_pay_paisa=net,
        )
        db.add(slip)
        slips.append(slip)
        total_net += net

    run.total_net_paisa = total_net
    await db.flush()
    return _run_to_out(run, slips)


async def post_payroll_run(
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID
) -> s.PayrollRunOut:
    sid = actor.school_id
    run = await db.scalar(
        select(PayrollRun).where(PayrollRun.school_id == sid, PayrollRun.id == run_id).with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    slips = list(
        await db.scalars(select(Payslip).where(Payslip.school_id == sid, Payslip.payroll_run_id == run.id))
    )
    if run.status == "posted":
        return _run_to_out(run, slips)

    run.status = "posted"
    run.posted_by_user_id = actor.user_id
    run.posted_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.run.posted",
        target_type="payroll_run",
        target_id=str(run.id),
        metadata={"period_key": run.period_key, "total_net_paisa": run.total_net_paisa},
    )
    return _run_to_out(run, slips)


async def get_payslip_for_actor(
    db: AsyncSession, actor: TenantContext, payslip_id: uuid.UUID
) -> Payslip:
    slip = await db.scalar(
        select(Payslip).where(Payslip.school_id == actor.school_id, Payslip.id == payslip_id)
    )
    if slip is None:
        raise HTTPException(status_code=404, detail="Payslip not found")

    if await has_permission(db, actor, "payroll.read") or await has_permission(db, actor, "setup.manage"):
        return slip

    own_staff = await db.scalar(
        select(StaffProfile)
        .join(
            Membership,
            and_(Membership.school_id == StaffProfile.school_id, Membership.id == StaffProfile.membership_id),
        )
        .where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.id == slip.staff_id,
            Membership.user_id == actor.user_id,
        )
    )
    if own_staff is None:
        raise HTTPException(status_code=403, detail="Cannot access another employee's payslip")
    return slip


def _run_to_out(run: PayrollRun, slips: list[Payslip]) -> s.PayrollRunOut:
    return s.PayrollRunOut(
        id=run.id,
        school_id=run.school_id,
        period_key=run.period_key,
        status=run.status,
        total_net_paisa=run.total_net_paisa,
        posted_at=run.posted_at,
        created_at=run.created_at,
        payslips=[
            s.PayslipOut(
                id=p.id,
                school_id=p.school_id,
                payroll_run_id=p.payroll_run_id,
                staff_id=p.staff_id,
                base_salary_paisa=p.base_salary_paisa,
                allowances_paisa=p.allowances_paisa,
                deductions_paisa=p.deductions_paisa,
                unpaid_leave_days=p.unpaid_leave_days,
                leave_deduction_paisa=p.leave_deduction_paisa,
                net_pay_paisa=p.net_pay_paisa,
            )
            for p in slips
        ],
    )
