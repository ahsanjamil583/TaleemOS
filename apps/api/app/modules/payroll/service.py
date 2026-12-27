import uuid
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.documents import designs
from app.modules.documents.service import _resolve_template_snapshot, _staff_person, build_letterhead
from app.modules.finance.models import CashbookEntry
from app.modules.finance.service import assert_period_open
from app.modules.payroll import schemas as s
from app.modules.payroll.models import PayrollRun, Payslip, SalaryStructure
from app.modules.staff.models import StaffProfile
from app.modules.staff_ops.models import StaffLeaveRequest
from app.modules.students.models import school_day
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


async def _write_payslips(db: AsyncSession, run: PayrollRun, *, only_missing: bool = False) -> tuple[list[Payslip], int]:
    """Work out the month from the saved salaries. Returns every payslip and how many are new."""
    sid = run.school_id
    unpaid_leaves = await db.scalars(
        select(StaffLeaveRequest).where(
            StaffLeaveRequest.school_id == sid,
            StaffLeaveRequest.status == "approved",
            StaffLeaveRequest.leave_type == "unpaid",
        )
    )
    unpaid_by_staff: dict[uuid.UUID, int] = {}
    for lv in unpaid_leaves:
        if lv.start_date.strftime("%Y-%m") == run.period_key:
            unpaid_by_staff[lv.staff_id] = unpaid_by_staff.get(lv.staff_id, 0) + lv.days_count

    slips = await _slips_of(db, run)
    by_staff = {slip.staff_id: slip for slip in slips}
    added = 0
    for st in await list_salary_structures(db, sid):
        slip = by_staff.get(st.staff_id)
        if slip is not None and only_missing:
            continue
        if slip is None:
            slip = Payslip(school_id=sid, payroll_run_id=run.id, staff_id=st.staff_id)
            db.add(slip)
            slips.append(slip)
            by_staff[st.staff_id] = slip
            added += 1
        unpaid_days = unpaid_by_staff.get(st.staff_id, 0)
        leave_ded, net = compute_net_pay_paisa(
            st.base_salary_paisa, st.allowances_paisa, st.deductions_paisa, unpaid_days
        )
        slip.base_salary_paisa = st.base_salary_paisa
        slip.allowances_paisa = st.allowances_paisa
        slip.deductions_paisa = st.deductions_paisa
        slip.unpaid_leave_days = unpaid_days
        slip.leave_deduction_paisa = leave_ded
        slip.net_pay_paisa = net
    run.total_net_paisa = sum(slip.net_pay_paisa for slip in slips)
    await db.flush()
    return slips, added


async def _slips_of(db: AsyncSession, run: PayrollRun) -> list[Payslip]:
    return list(
        await db.scalars(
            select(Payslip).where(Payslip.school_id == run.school_id, Payslip.payroll_run_id == run.id)
        )
    )


async def cashbook_totals(db: AsyncSession, school_id: uuid.UUID, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Salaries already in the cashbook for each run, found by the run id kept on the entry."""
    rows = await db.execute(
        select(CashbookEntry.source_payment_id, func.sum(CashbookEntry.amount_paisa))
        .where(
            CashbookEntry.school_id == school_id,
            CashbookEntry.source_payment_id.in_(run_ids),
            CashbookEntry.entry_type == "expense",
            CashbookEntry.status == "posted",
        )
        .group_by(CashbookEntry.source_payment_id)
    )
    return {run_id: int(total) for run_id, total in rows}


async def _pay_from_cashbook(db: AsyncSession, actor: TenantContext, run: PayrollRun, paid_on: date | None) -> int:
    """Enter what is not yet in the cashbook as one expense. The caller holds the lock on the run.

    One total, not a line per person: the cashbook is open to people who may not see salaries.
    Posting payroll already needs the right to approve expenses, so it does not wait for approval.
    """
    done = (await cashbook_totals(db, run.school_id, [run.id])).get(run.id, 0)
    due = run.total_net_paisa - done
    if due <= 0:
        return 0
    today = await db.scalar(select(school_day(run.school_id)))
    day = paid_on or today
    if day > today:
        raise HTTPException(status_code=422, detail="The date salaries were paid cannot be in the future")
    await assert_period_open(db, run.school_id, day.strftime("%Y-%m"))
    try:
        month = f"{datetime.strptime(run.period_key, '%Y-%m'):%B %Y}"
    except ValueError:
        month = run.period_key
    entry = CashbookEntry(
        school_id=run.school_id,
        entry_date=day,
        entry_type="expense",
        category="salaries",
        amount_paisa=due,
        description=f"Staff salaries for {month}" + (" (staff added later)" if done else ""),
        source_payment_id=run.id,
        status="posted",
        created_by_user_id=actor.user_id,
    )
    db.add(entry)
    await db.flush()
    await record_audit_event(
        db,
        school_id=run.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="finance.cashbook.created",
        target_type="cashbook_entry",
        target_id=str(entry.id),
        metadata={"payroll_run_id": str(run.id), "period_key": run.period_key, "amount_paisa": due},
    )
    return due


async def record_salaries_paid(
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID, paid_on: date | None
) -> s.PayrollRunOut:
    """For a month posted before salaries were entered in the cashbook automatically."""
    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == actor.school_id, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "posted":
        raise HTTPException(status_code=409, detail="Post this month first")
    if not await _pay_from_cashbook(db, actor, run, paid_on):
        raise HTTPException(status_code=409, detail="These salaries are already in the cashbook")
    return _run_to_out(run, await _slips_of(db, run), run.total_net_paisa)


async def prepare_payroll_run(
    db: AsyncSession, actor: TenantContext, period_key: str
) -> s.PayrollRunOut:
    """Prepare a month, or work it out again until it is posted. A posted month never changes here."""
    sid = actor.school_id
    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.period_key == period_key)
        .with_for_update()
    )
    if run is not None and run.status != "prepared":
        done = await cashbook_totals(db, sid, [run.id])
        return _run_to_out(run, await _slips_of(db, run), done.get(run.id, 0))
    if run is None:
        run = PayrollRun(
            school_id=sid,
            period_key=period_key,
            status="prepared",
            total_net_paisa=0,
            prepared_by_user_id=actor.user_id,
        )
        db.add(run)
        await db.flush()
    slips, _ = await _write_payslips(db, run)
    return _run_to_out(run, slips)


async def add_missing_payslips(
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID, paid_on: date | None = None
) -> s.PayrollRunOut:
    """Add staff who were left out of a posted month. Payslips already posted stay as they are."""
    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == actor.school_id, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "posted":
        raise HTTPException(status_code=409, detail="This month is not posted yet. Prepare it again to include everyone")
    slips, added = await _write_payslips(db, run, only_missing=True)
    if not added:
        raise HTTPException(status_code=409, detail="Everyone with a saved salary is already in this month")
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.run.payslips_added",
        target_type="payroll_run",
        target_id=str(run.id),
        metadata={"period_key": run.period_key, "added": added, "total_net_paisa": run.total_net_paisa},
    )
    await _pay_from_cashbook(db, actor, run, paid_on)
    return _run_to_out(run, slips, run.total_net_paisa)


async def post_payroll_run(
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID, paid_on: date | None = None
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
        return _run_to_out(run, slips, (await cashbook_totals(db, sid, [run.id])).get(run.id, 0))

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
    await _pay_from_cashbook(db, actor, run, paid_on)
    return _run_to_out(run, slips, run.total_net_paisa)


async def own_staff_ids(db: AsyncSession, actor: TenantContext) -> list[uuid.UUID]:
    """The signed-in person's own staff profile in this school."""
    if actor.context_type != "staff":
        return []
    return list(
        await db.scalars(
            select(StaffProfile.id)
            .join(
                Membership,
                and_(Membership.school_id == StaffProfile.school_id, Membership.id == StaffProfile.membership_id),
            )
            .where(StaffProfile.school_id == actor.school_id, Membership.user_id == actor.user_id)
        )
    )


async def list_my_payslips(db: AsyncSession, actor: TenantContext) -> list[s.MyPayslipOut]:
    rows = await db.execute(
        select(Payslip, PayrollRun)
        .join(PayrollRun, and_(PayrollRun.school_id == Payslip.school_id, PayrollRun.id == Payslip.payroll_run_id))
        .where(
            Payslip.school_id == actor.school_id,
            Payslip.staff_id.in_(await own_staff_ids(db, actor)),
            PayrollRun.status == "posted",
        )
        .order_by(PayrollRun.period_key.desc())
    )
    return [
        s.MyPayslipOut(**_slip_to_out(slip).model_dump(), period_key=run.period_key, posted_at=run.posted_at)
        for slip, run in rows
    ]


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

    if slip.staff_id not in await own_staff_ids(db, actor):
        raise HTTPException(status_code=403, detail="Cannot access another employee's payslip")
    status = await db.scalar(
        select(PayrollRun.status).where(PayrollRun.school_id == slip.school_id, PayrollRun.id == slip.payroll_run_id)
    )
    if status != "posted":
        raise HTTPException(status_code=404, detail="Payslip not found")
    return slip


async def render_payslip_pdf(db: AsyncSession, slip: Payslip) -> bytes:
    sid = slip.school_id
    run = await db.scalar(select(PayrollRun).where(PayrollRun.school_id == sid, PayrollRun.id == slip.payroll_run_id))
    staff = await db.scalar(select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == slip.staff_id))
    _, _, logo_url, header, signer, _ = await _resolve_template_snapshot(db, sid, "payslip")
    head = await build_letterhead(db, sid, "payslip", header, signer, logo_url)
    head.title, head.draft = "Payslip", run.status != "posted"
    head.number = f"PS-{run.period_key}-{staff.employee_code}"
    try:
        month = f"{datetime.strptime(run.period_key, '%Y-%m'):%B %Y}"
    except ValueError:
        month = run.period_key
    earned = [("Basic salary", slip.base_salary_paisa), ("Allowances", slip.allowances_paisa)]
    days = slip.unpaid_leave_days
    taken = [
        ("Deductions", slip.deductions_paisa),
        (f"Unpaid leave ({days} day{'' if days == 1 else 's'})", slip.leave_deduction_paisa),
    ]
    return await run_in_threadpool(
        designs.payslip, head, _staff_person(staff), month=month, paid_on=run.posted_at, earned=earned, taken=taken,
        net=slip.net_pay_paisa,
    )  # fmt: skip


def _slip_to_out(p: Payslip) -> s.PayslipOut:
    return s.PayslipOut(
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


def _run_to_out(run: PayrollRun, slips: list[Payslip], cashbook_paisa: int = 0) -> s.PayrollRunOut:
    return s.PayrollRunOut(
        id=run.id,
        school_id=run.school_id,
        period_key=run.period_key,
        status=run.status,
        total_net_paisa=run.total_net_paisa,
        cashbook_paisa=cashbook_paisa,
        posted_at=run.posted_at,
        created_at=run.created_at,
        payslips=[_slip_to_out(p) for p in slips],
    )
