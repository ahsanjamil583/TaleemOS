import hashlib
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime

from fastapi import HTTPException
from sqlalchemy import and_, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.audit import record_audit_event
from app.core.policy import has_permission, writable
from app.core.tenancy import TenantContext
from app.modules.documents import designs
from app.modules.documents.service import _resolve_template_snapshot, _staff_person, build_letterhead
from app.modules.finance import accounts_and_sequences as acct_svc
from app.modules.finance.funding_accounts import _lock_account, assert_account_in_scope, assert_sufficient_funds
from app.modules.finance.models import CashbookEntry, FinancialAccount, FinancialReversal
from app.modules.finance.service import assert_period_open
from app.modules.notifications.messages import send_notice
from app.modules.payroll import schemas as s
from app.modules.payroll.models import PayrollRun, Payslip, SalaryPayment, SalaryStructure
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


async def _lock_payroll(db: AsyncSession, sid: uuid.UUID) -> None:
    # Serialize salary edits with preparing or posting this school's runs, including new months.
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": f"payroll:{sid}"})


async def _salary_history(db: AsyncSession, sid: uuid.UUID) -> list[SalaryStructure]:
    # Older versions were marked inactive when replaced. They still apply to earlier months.
    return list(
        await db.scalars(
            select(SalaryStructure)
            .where(SalaryStructure.school_id == sid)
            .order_by(
                func.date_trunc("month", SalaryStructure.effective_from).desc(),
                SalaryStructure.is_active.desc(),
                SalaryStructure.created_at.desc(),
                SalaryStructure.id.desc(),
            )
        )
    )


def _applicable(history: list[SalaryStructure], month: str | None) -> dict[uuid.UUID, SalaryStructure]:
    selected = {}
    for salary in history:
        if month is None or salary.effective_from.isoformat()[:7] <= month:
            selected.setdefault(salary.staff_id, salary)
    return selected


async def list_salary_structures(
    db: AsyncSession, school_id: uuid.UUID, period_key: str | None = None
) -> list[SalaryStructure]:
    if period_key is None:
        today = await db.scalar(select(school_day(school_id)))
        period_key = today.strftime("%Y-%m")
    return list(_applicable(await _salary_history(db, school_id), period_key).values())


async def _unpaid_days(db: AsyncSession, sid: uuid.UUID) -> dict[tuple[str, uuid.UUID], int]:
    leaves = await db.scalars(
        select(StaffLeaveRequest).where(
            StaffLeaveRequest.school_id == sid,
            StaffLeaveRequest.status == "approved",
            StaffLeaveRequest.leave_type == "unpaid",
        )
    )
    days: dict[tuple[str, uuid.UUID], int] = defaultdict(int)
    for leave in leaves:
        days[leave.start_date.strftime("%Y-%m"), leave.staff_id] += leave.days_count
    return days


def _expected(
    history: list[SalaryStructure], days: dict[tuple[str, uuid.UUID], int], month: str
) -> dict[uuid.UUID, dict[str, int]]:
    result = {}
    for staff_id, st in _applicable(history, month).items():
        unpaid = days.get((month, staff_id), 0)
        deduction, net = compute_net_pay_paisa(st.base_salary_paisa, st.allowances_paisa, st.deductions_paisa, unpaid)
        result[staff_id] = dict(
            base_salary_paisa=st.base_salary_paisa,
            allowances_paisa=st.allowances_paisa,
            deductions_paisa=st.deductions_paisa,
            unpaid_leave_days=unpaid,
            leave_deduction_paisa=deduction,
            net_pay_paisa=net,
        )
    return result


def _outdated(run: PayrollRun, slips: list[Payslip], expected: dict[uuid.UUID, dict[str, int]]) -> bool:
    return (
        {p.staff_id for p in slips} != set(expected)
        or run.total_net_paisa != sum(p.net_pay_paisa for p in slips)
        or any(getattr(p, field) != value for p in slips for field, value in expected[p.staff_id].items())
    )


def _revision(slips: list[Payslip]) -> str:
    # A second browser may have automatically recalculated the draft since it was reviewed.
    data = [_slip_to_out(p).model_dump_json() for p in sorted(slips, key=lambda p: p.id)]
    return hashlib.sha256("".join(data).encode()).hexdigest()


async def _group_slips(
    db: AsyncSession, sid: uuid.UUID, runs: list[PayrollRun]
) -> dict[uuid.UUID, list[Payslip]]:
    grouped: dict[uuid.UUID, list[Payslip]] = defaultdict(list)
    for slip in await db.scalars(
        select(Payslip).where(Payslip.school_id == sid, Payslip.payroll_run_id.in_([run.id for run in runs]))
    ):
        grouped[slip.payroll_run_id].append(slip)
    return grouped


async def list_payroll_runs(db: AsyncSession, sid: uuid.UUID) -> list[s.PayrollRunOut]:
    runs = list(
        await db.scalars(select(PayrollRun).where(PayrollRun.school_id == sid).order_by(PayrollRun.created_at.desc()))
    )
    grouped = await _group_slips(db, sid, runs)
    totals = await cashbook_totals(db, sid, [r.id for r in runs])
    history = await _salary_history(db, sid)
    days = await _unpaid_days(db, sid)
    legacy_ids = [r.id for r in runs if r.status == "posted"]
    legacy = defaultdict(list)
    if legacy_ids:
        entries = await db.scalars(_legacy_expenses(sid, legacy_ids))
        reversed_ids = set(await db.scalars(_reversed_legacy_ids(sid)))
        for entry in entries:
            legacy[entry.source_payment_id].append(s.LegacySalaryEntry(
                id=entry.id, entry_date=entry.entry_date, amount_paisa=entry.amount_paisa,
                reversed=entry.id in reversed_ids,
            ))
    result = []
    for run in runs:
        slips = grouped[run.id]
        out = _run_to_out(run, slips, totals.get(run.id, 0))
        out.legacy_entries = legacy[run.id]
        applicable = _applicable(history, run.period_key)
        out.missing_staff_ids = sorted(applicable.keys() - {p.staff_id for p in slips})
        if run.status == "prepared":
            out.needs_recalculation = _outdated(run, slips, _expected(history, days, run.period_key))
        result.append(out)
    return result


async def upsert_salary_structure(
    db: AsyncSession, actor: TenantContext, body: s.SalaryStructureCreate
) -> SalaryStructure:
    sid = actor.school_id
    await _lock_payroll(db, sid)
    month = body.effective_from.isoformat()[:7]
    for row in await db.scalars(
        select(SalaryStructure).where(
            SalaryStructure.school_id == sid,
            SalaryStructure.staff_id == body.staff_id,
            SalaryStructure.is_active.is_(True),
        )
    ):
        if row.effective_from.isoformat()[:7] == month:
            row.is_active = False
    sal = SalaryStructure(school_id=sid, is_active=True, **body.model_dump())
    db.add(sal)
    await db.flush()
    drafts = list(
        await db.scalars(
            select(PayrollRun)
            .where(PayrollRun.school_id == sid, PayrollRun.status == "prepared", PayrollRun.period_key >= month)
            .with_for_update()
        )
    )
    if drafts:
        history = await _salary_history(db, sid)
        days = await _unpaid_days(db, sid)
        grouped = await _group_slips(db, sid, drafts)
        for run in drafts:
            if _applicable(history, run.period_key).get(body.staff_id) is sal:
                await _apply_slips(db, run, grouped[run.id], _expected(history, days, run.period_key))
        await db.flush()
    return sal


async def _apply_slips(
    db: AsyncSession,
    run: PayrollRun,
    slips: list[Payslip],
    expected: dict[uuid.UUID, dict[str, int]],
    *,
    only_missing: bool = False,
) -> int:
    if not only_missing:
        # Legacy drafts could include salaries that had not started yet.
        for slip in list(slips):
            if slip.staff_id not in expected:
                await db.delete(slip)
                slips.remove(slip)
    by_staff = {slip.staff_id: slip for slip in slips}
    added = 0
    for staff_id, amounts in expected.items():
        slip = by_staff.get(staff_id)
        if slip is not None and only_missing:
            continue
        if slip is None:
            slip = Payslip(school_id=run.school_id, payroll_run_id=run.id, staff_id=staff_id)
            db.add(slip)
            slips.append(slip)
            added += 1
        for field, value in amounts.items():
            setattr(slip, field, value)
    run.total_net_paisa = sum(slip.net_pay_paisa for slip in slips)
    return added


async def _write_payslips(
    db: AsyncSession, run: PayrollRun, *, only_missing: bool = False
) -> tuple[list[Payslip], int]:
    slips = await _slips_of(db, run)
    expected = _expected(
        await _salary_history(db, run.school_id), await _unpaid_days(db, run.school_id), run.period_key
    )
    added = await _apply_slips(db, run, slips, expected, only_missing=only_missing)
    await db.flush()
    return slips, added


async def _slips_of(db: AsyncSession, run: PayrollRun) -> list[Payslip]:
    return list(
        await db.scalars(select(Payslip).where(Payslip.school_id == run.school_id, Payslip.payroll_run_id == run.id))
    )


def _legacy_expenses(sid, run_ids):
    return select(CashbookEntry).where(
        CashbookEntry.school_id == sid, CashbookEntry.source_payment_id.in_(run_ids),
        CashbookEntry.category == "salaries", CashbookEntry.entry_type == "expense",
        CashbookEntry.status == "posted",
    )


def _reversed_legacy_ids(sid):
    return select(CashbookEntry.source_payment_id).where(
        CashbookEntry.school_id == sid, CashbookEntry.entry_type == "salary_reversal",
        CashbookEntry.status == "posted", CashbookEntry.source_payment_id.is_not(None),
    )


async def reverse_legacy_entry(db, actor, run_id, entry_id, body: s.LegacyCorrection) -> None:
    """Reverse one documented aggregate expense without inventing employee payments."""
    sid = actor.school_id
    await _lock_payroll(db, sid)
    run = await db.scalar(select(PayrollRun).where(
        PayrollRun.school_id == sid, PayrollRun.id == run_id, PayrollRun.status == "posted",
    ).with_for_update())
    if not run:
        raise HTTPException(404, "Historical payroll run not found")
    original = await db.scalar(_legacy_expenses(sid, [run_id]).where(
        CashbookEntry.id == entry_id,
        ~CashbookEntry.id.in_(select(SalaryPayment.cashbook_entry_id).where(SalaryPayment.school_id == sid)),
    ).with_for_update())
    if not original:
        raise HTTPException(404, "Historical salary expense not found")
    if await db.scalar(_reversed_legacy_ids(sid).where(CashbookEntry.source_payment_id == entry_id)):
        raise HTTPException(409, "This expense has already been reversed")
    today = await db.scalar(select(school_day(sid)))
    day = body.reversal_date or today
    if not original.entry_date <= day <= today:
        raise HTTPException(422, "Choose a reversal date between the original expense and today")
    await assert_period_open(db, sid, day.strftime("%Y-%m"))
    correction = CashbookEntry(
        school_id=sid, campus_id=original.campus_id, financial_account_id=original.financial_account_id,
        entry_date=day, entry_type="salary_reversal", category="salary_reversal",
        amount_paisa=original.amount_paisa, description=f"Historical salary correction for {run.period_key}",
        source_payment_id=entry_id, status="posted", created_by_user_id=actor.user_id,
    )
    db.add(correction)
    await db.flush()
    await record_audit_event(
        db, school_id=sid, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action="payroll.legacy.reversed", target_type="cashbook_entry", target_id=str(correction.id),
        metadata={"original_id": str(entry_id), "reason": body.reason, "run_id": str(run_id),
                  "amount_paisa": original.amount_paisa},
    )


async def cashbook_totals(db: AsyncSession, school_id: uuid.UUID, run_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Salaries already in the cashbook for each run, found by the run id kept on the entry."""
    rows = await db.execute(
        select(CashbookEntry.source_payment_id, func.sum(CashbookEntry.amount_paisa))
        .where(
            CashbookEntry.school_id == school_id,
            CashbookEntry.source_payment_id.in_(run_ids),
            ~CashbookEntry.id.in_(_reversed_legacy_ids(school_id)),
            CashbookEntry.entry_type == "expense",
            CashbookEntry.status == "posted",
        )
        .group_by(CashbookEntry.source_payment_id)
    )
    return {run_id: int(total) for run_id, total in rows}


async def _pay_from_cashbook(db: AsyncSession, actor: TenantContext, run: PayrollRun, paid_on: date | None, account_id: uuid.UUID | None) -> int:
    """Enter what is not yet in the cashbook as one expense. The caller holds the lock on the run.

    One total, not a line per person: the cashbook is open to people who may not see salaries.
    Only payroll payers may record a verified historical aggregate payment.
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
    account = await assert_sufficient_funds(
        db, actor, due, financial_account_id=account_id, entry_date=day, campus_perm="payroll.pay"
    )
    assert account is not None
    try:
        month = f"{datetime.strptime(run.period_key, '%Y-%m'):%B %Y}"
    except ValueError:
        month = run.period_key
    entry = CashbookEntry(
        school_id=run.school_id,
        financial_account_id=account.id,
        campus_id=account.campus_id,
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
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID, paid_on: date | None, account_id: uuid.UUID | None = None
) -> s.PayrollRunOut:
    """For a month posted before salaries were entered in the cashbook automatically."""
    run = await db.scalar(
        select(PayrollRun).where(PayrollRun.school_id == actor.school_id, PayrollRun.id == run_id).with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "posted":
        raise HTTPException(status_code=409, detail="Post this month first")
    if not await _pay_from_cashbook(db, actor, run, paid_on, account_id):
        raise HTTPException(status_code=409, detail="These salaries are already in the cashbook")
    return _run_to_out(run, await _slips_of(db, run), run.total_net_paisa)


async def prepare_payroll_run(db: AsyncSession, actor: TenantContext, period_key: str) -> s.PayrollRunOut:
    """Prepare a month, or work it out again until it is posted. A posted month never changes here."""
    sid = actor.school_id
    await _lock_payroll(db, sid)
    run = await db.scalar(
        select(PayrollRun).where(PayrollRun.school_id == sid, PayrollRun.period_key == period_key).with_for_update()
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
    db: AsyncSession, actor: TenantContext, run_id: uuid.UUID, paid_on: date | None = None, account_id: uuid.UUID | None = None
) -> s.PayrollRunOut:
    """Add staff who were left out of a posted month. Payslips already posted stay as they are."""
    await _lock_payroll(db, actor.school_id)
    run = await db.scalar(
        select(PayrollRun).where(PayrollRun.school_id == actor.school_id, PayrollRun.id == run_id).with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "posted":
        raise HTTPException(
            status_code=409, detail="This month is not posted yet. Prepare it again to include everyone"
        )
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
    await _pay_from_cashbook(db, actor, run, paid_on, account_id)
    return _run_to_out(run, slips, run.total_net_paisa)

async def reopen_approved_payroll_run(
    db: AsyncSession,
    actor: TenantContext,
    run_id: uuid.UUID,
    reason: str,
) -> s.PayrollRunOut:
    """Return an approved payroll run with zero payments back to prepared for salary correction."""
    sid = actor.school_id
    await writable(db, sid)
    await _lock_payroll(db, sid)
    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "approved":
        raise HTTPException(status_code=409, detail="Only approved payroll runs can be reopened")
    if run.paid_paisa > 0:
        raise HTTPException(
            status_code=409,
            detail="Reverse recorded payments before reopening this payroll run for calculation changes",
        )
    run.status = "prepared"
    run.approved_by_user_id = None
    run.approved_at = None
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.run.reopened",
        target_type="payroll_run",
        target_id=str(run.id),
        metadata={"period_key": run.period_key, "reason": reason.strip()},
    )
    return _run_to_out(run, await _slips_of(db, run), 0)


async def approve_payroll_run(
    db: AsyncSession,
    actor: TenantContext,
    run_id: uuid.UUID,
    reviewed_revision: str | None = None,
) -> s.PayrollRunOut:
    """Finalize payroll amounts without deducting funds from any account or cashbook."""
    sid = actor.school_id
    await writable(db, sid)
    await _lock_payroll(db, sid)
    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    slips = await _slips_of(db, run)
    if run.status == "approved":
        done = (await cashbook_totals(db, sid, [run.id])).get(run.id, 0)
        return _run_to_out(run, slips, done)
    if run.status == "posted":
        raise HTTPException(status_code=409, detail="Payroll run is already posted")

    expected = _expected(await _salary_history(db, sid), await _unpaid_days(db, sid), run.period_key)
    if _outdated(run, slips, expected):
        raise HTTPException(
            status_code=409,
            detail="Payroll is outdated. Recalculate and review the payslips before approving.",
        )
    if not slips:
        raise HTTPException(status_code=409, detail="No salaries apply to this month.")
    if reviewed_revision is not None and reviewed_revision != _revision(slips):
        raise HTTPException(
            status_code=409,
            detail="Payroll changed since you opened it. Review the updated amounts before approving.",
        )

    run.status = "approved"
    run.approved_by_user_id = actor.user_id
    run.approved_at = datetime.now(UTC)
    run.payment_status = "paid" if run.total_net_paisa == 0 else "unpaid"
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.run.approved",
        target_type="payroll_run",
        target_id=str(run.id),
        metadata={"period_key": run.period_key, "total_net_paisa": run.total_net_paisa},
    )
    return _run_to_out(run, slips, 0)


def _validate_salary_payment_inputs(
    payment_method: str,
    transaction_reference: str | None,
    payment_date: date,
    school_today: date,
) -> str | None:
    if payment_date > school_today:
        raise HTTPException(status_code=422, detail="Payment date cannot be in the future")
    ref = transaction_reference.strip() if transaction_reference else ""
    if payment_method != "cash" and not ref:
        raise HTTPException(
            status_code=422,
            detail="Transaction reference is required for bank, Easypaisa, JazzCash, or other digital payments",
        )
    return ref or None


def _sync_run_payment_totals(run: PayrollRun, slips: list[Payslip]) -> None:
    run.paid_paisa = sum(p.paid_paisa for p in slips)
    if run.paid_paisa >= run.total_net_paisa:
        run.payment_status = "paid"
    elif run.paid_paisa > 0:
        run.payment_status = "partial"
    else:
        run.payment_status = "unpaid"


async def _record_single_salary_payment(
    db: AsyncSession,
    actor: TenantContext,
    run: PayrollRun,
    slip: Payslip,
    *,
    account: FinancialAccount,
    payment_method: str,
    amount_paisa: int,
    payment_date: date,
    transaction_reference: str | None,
    notes: str | None,
) -> SalaryPayment:
    ref = await acct_svc.next_sequence_number(db, actor.school_id, "salary_ref", payment_date.year)
    cb = CashbookEntry(
        school_id=actor.school_id,
        campus_id=account.campus_id,
        financial_account_id=account.id,
        entry_date=payment_date,
        entry_type="expense",
        category="salaries",
        amount_paisa=amount_paisa,
        description=f"Salary payment [{ref}] for {run.period_key}",
        source_payment_id=run.id,
        status="posted",
        created_by_user_id=actor.user_id,
    )
    db.add(cb)
    await db.flush()

    sp = SalaryPayment(
        school_id=actor.school_id,
        payroll_run_id=run.id,
        payslip_id=slip.id,
        staff_id=slip.staff_id,
        financial_account_id=account.id,
        payment_method=payment_method,
        amount_paisa=amount_paisa,
        payment_date=payment_date,
        reference=ref,
        transaction_reference=transaction_reference,
        notes=notes.strip() if notes else None,
        cashbook_entry_id=cb.id,
        status="posted",
        created_by_user_id=actor.user_id,
    )
    db.add(sp)
    slip.paid_paisa += amount_paisa
    slip.payment_status = "paid" if slip.paid_paisa >= slip.net_pay_paisa else "partial"
    await db.flush()
    return sp


async def pay_individual_payslip(
    db: AsyncSession,
    actor: TenantContext,
    run_id: uuid.UUID,
    payslip_id: uuid.UUID,
    body: s.SalaryPaymentCreateRequest,
) -> s.SalaryPaymentOut:
    """Pay a full or partial salary for one staff member after validating balance and remaining due."""
    sid = actor.school_id
    await writable(db, sid)
    await _lock_payroll(db, sid)
    school_today = await db.scalar(select(school_day(sid)))
    tx_ref = _validate_salary_payment_inputs(
        body.payment_method, body.transaction_reference, body.payment_date, school_today
    )
    await assert_period_open(db, sid, body.payment_date.strftime("%Y-%m"))

    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "approved":
        if run.status == "posted":
            raise HTTPException(
                status_code=409,
                detail="This legacy posted payroll run requires review before recording new individual payments",
            )
        raise HTTPException(status_code=409, detail="Approve payroll before recording salary payments")

    slips = list(
        await db.scalars(
            select(Payslip)
            .where(Payslip.school_id == sid, Payslip.payroll_run_id == run.id)
            .with_for_update()
        )
    )
    slip = next((p for p in slips if p.id == payslip_id), None)
    if slip is None:
        raise HTTPException(status_code=404, detail="Payslip not found in this payroll run")

    outstanding = max(0, slip.net_pay_paisa - slip.paid_paisa)
    if outstanding == 0:
        raise HTTPException(status_code=409, detail="This payslip is already fully paid")
    if body.amount_paisa > outstanding:
        raise HTTPException(
            status_code=422,
            detail=f"Payment amount exceeds remaining salary (PKR {outstanding / 100:,.2f})",
        )

    account = await assert_sufficient_funds(
        db,
        actor,
        body.amount_paisa,
        financial_account_id=body.financial_account_id,
        entry_date=body.payment_date,
        campus_perm="payroll.pay",
    )
    assert account is not None

    sp = await _record_single_salary_payment(
        db,
        actor,
        run,
        slip,
        account=account,
        payment_method=body.payment_method,
        amount_paisa=body.amount_paisa,
        payment_date=body.payment_date,
        transaction_reference=tx_ref,
        notes=body.notes,
    )
    _sync_run_payment_totals(run, slips)
    await db.flush()
    staff_membership_id = await db.scalar(
        select(StaffProfile.membership_id).where(
            StaffProfile.school_id == sid, StaffProfile.id == slip.staff_id
        )
    )
    if staff_membership_id is not None:
        await send_notice(
            db,
            sid,
            ("salary_payment", sp.id),
            f"Salary payment recorded ({sp.reference})",
            staff=[staff_membership_id],
            staff_body=(
                f"A salary payment of PKR {sp.amount_paisa / 100:,.2f} for {run.period_key} "
                f"({sp.reference}) has been recorded."
            ),
        )
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.salary.paid",
        target_type="salary_payment",
        target_id=str(sp.id),
        metadata={
            "payroll_run_id": str(run.id),
            "payslip_id": str(slip.id),
            "amount_paisa": sp.amount_paisa,
            "reference": sp.reference,
            "financial_account_id": str(account.id),
        },
    )
    return s.SalaryPaymentOut(
        id=sp.id,
        school_id=sp.school_id,
        payroll_run_id=sp.payroll_run_id,
        payslip_id=sp.payslip_id,
        staff_id=sp.staff_id,
        financial_account_id=sp.financial_account_id,
        account_name=account.name,
        payment_method=sp.payment_method,
        amount_paisa=sp.amount_paisa,
        payment_date=sp.payment_date,
        reference=sp.reference,
        transaction_reference=sp.transaction_reference,
        notes=sp.notes,
        status=sp.status,
        created_at=sp.created_at,
    )


async def pay_bulk_salaries(
    db: AsyncSession,
    actor: TenantContext,
    run_id: uuid.UUID,
    body: s.BulkSalaryPayRequest,
) -> s.PayrollRunOut:
    """Atomically pay all remaining (or selected) unpaid/partial payslips in an approved run."""
    sid = actor.school_id
    await writable(db, sid)
    await _lock_payroll(db, sid)
    school_today = await db.scalar(select(school_day(sid)))
    tx_ref = _validate_salary_payment_inputs(
        body.payment_method, body.transaction_reference, body.payment_date, school_today
    )
    await assert_period_open(db, sid, body.payment_date.strftime("%Y-%m"))

    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.id == run_id)
        .with_for_update()
    )
    if run is None:
        raise HTTPException(status_code=404, detail="Payroll run not found")
    if run.status != "approved":
        if run.status == "posted":
            raise HTTPException(
                status_code=409,
                detail="This legacy posted payroll run requires review before recording new individual payments",
            )
        raise HTTPException(status_code=409, detail="Approve payroll before paying salaries")

    slips = list(
        await db.scalars(
            select(Payslip)
            .where(Payslip.school_id == sid, Payslip.payroll_run_id == run.id)
            .with_for_update()
        )
    )
    selected_ids = set(body.payslip_ids) if body.payslip_ids else None
    targets = [
        p
        for p in slips
        if (selected_ids is None or p.id in selected_ids) and (p.net_pay_paisa - p.paid_paisa) > 0
    ]
    if not targets:
        raise HTTPException(status_code=409, detail="No unpaid salaries remaining in this payroll run")

    total_required = sum(p.net_pay_paisa - p.paid_paisa for p in targets)
    account = await assert_sufficient_funds(
        db,
        actor,
        total_required,
        financial_account_id=body.financial_account_id,
        entry_date=body.payment_date,
        campus_perm="payroll.pay",
    )
    assert account is not None

    for slip in targets:
        due = slip.net_pay_paisa - slip.paid_paisa
        await _record_single_salary_payment(
            db,
            actor,
            run,
            slip,
            account=account,
            payment_method=body.payment_method,
            amount_paisa=due,
            payment_date=body.payment_date,
            transaction_reference=tx_ref,
            notes=body.notes,
        )

    _sync_run_payment_totals(run, slips)
    await db.flush()
    staff_memberships = dict(
        (
            await db.execute(
                select(StaffProfile.id, StaffProfile.membership_id).where(
                    StaffProfile.school_id == sid,
                    StaffProfile.id.in_([t.staff_id for t in targets]),
                )
            )
        ).all()
    )
    for slip in targets:
        mid = staff_memberships.get(slip.staff_id)
        if mid is not None:
            await send_notice(
                db,
                sid,
                ("payroll_run_paid", f"{run.id}:{slip.id}"),
                f"Salary payment recorded for {run.period_key}",
                staff=[mid],
                staff_body=(
                    f"Your salary for {run.period_key} has been paid. "
                    "Open My Payslips to view payment details and download your receipt."
                ),
            )
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.run.bulk_paid",
        target_type="payroll_run",
        target_id=str(run.id),
        metadata={
            "period_key": run.period_key,
            "count": len(targets),
            "total_paid_paisa": total_required,
            "financial_account_id": str(account.id),
        },
    )
    done = (await cashbook_totals(db, sid, [run.id])).get(run.id, 0)
    return _run_to_out(run, slips, done)


async def list_run_salary_payments(
    db: AsyncSession, school_id: uuid.UUID, run_id: uuid.UUID
) -> list[s.SalaryPaymentOut]:
    rows = (
        await db.execute(
            select(SalaryPayment, FinancialAccount.name)
            .join(
                FinancialAccount,
                (FinancialAccount.school_id == SalaryPayment.school_id)
                & (FinancialAccount.id == SalaryPayment.financial_account_id),
            )
            .where(
                SalaryPayment.school_id == school_id,
                SalaryPayment.payroll_run_id == run_id,
            )
            .order_by(SalaryPayment.payment_date.desc(), SalaryPayment.created_at.desc())
        )
    ).all()
    return [
        s.SalaryPaymentOut(
            id=sp.id,
            school_id=sp.school_id,
            payroll_run_id=sp.payroll_run_id,
            payslip_id=sp.payslip_id,
            staff_id=sp.staff_id,
            financial_account_id=sp.financial_account_id,
            account_name=acc_name,
            payment_method=sp.payment_method,
            amount_paisa=sp.amount_paisa,
            payment_date=sp.payment_date,
            reference=sp.reference,
            transaction_reference=sp.transaction_reference,
            notes=sp.notes,
            status=sp.status,
            created_at=sp.created_at,
        )
        for sp, acc_name in rows
    ]


async def reverse_salary_payment(
    db: AsyncSession,
    actor: TenantContext,
    payment_id: uuid.UUID,
    body: s.SalaryPaymentReverseRequest,
) -> s.FinancialReversalOut:
    """Create an authorized compensating reversal for a salary payment without deleting history."""
    sid = actor.school_id
    await writable(db, sid)
    await _lock_payroll(db, sid)
    school_today = await db.scalar(select(school_day(sid)))
    rev_date = body.reversal_date or school_today
    if rev_date > school_today:
        raise HTTPException(status_code=422, detail="Reversal date cannot be in the future")
    await assert_period_open(db, sid, rev_date.strftime("%Y-%m"))

    sp = await db.scalar(
        select(SalaryPayment)
        .where(SalaryPayment.school_id == sid, SalaryPayment.id == payment_id)
        .with_for_update()
    )
    if sp is None:
        raise HTTPException(status_code=404, detail="Salary payment not found")
    if sp.status == "reversed":
        raise HTTPException(status_code=409, detail="This salary payment has already been reversed")
    if rev_date < sp.payment_date:
        raise HTTPException(
            status_code=422,
            detail="Reversal date cannot be earlier than the original payment date",
        )

    run = await db.scalar(
        select(PayrollRun)
        .where(PayrollRun.school_id == sid, PayrollRun.id == sp.payroll_run_id)
        .with_for_update()
    )
    slips = list(
        await db.scalars(
            select(Payslip)
            .where(Payslip.school_id == sid, Payslip.payroll_run_id == sp.payroll_run_id)
            .with_for_update()
        )
    )
    slip = next((p for p in slips if p.id == sp.payslip_id), None)
    if run is None or slip is None:
        raise HTTPException(status_code=404, detail="Linked payroll run or payslip not found")

    acc = await _lock_account(db, sid, sp.financial_account_id)
    await assert_account_in_scope(db, actor, "payroll.reverse", acc)
    reason = body.reason.strip()
    comp_cb = CashbookEntry(
        school_id=sid,
        campus_id=acc.campus_id if acc else None,
        financial_account_id=sp.financial_account_id,
        entry_date=rev_date,
        entry_type="salary_reversal",
        category="salary_reversal",
        amount_paisa=sp.amount_paisa,
        description=f"Salary payment reversal [{sp.reference}] ({run.period_key})"[:300],
        source_payment_id=sp.id,
        status="posted",
        created_by_user_id=actor.user_id,
    )
    db.add(comp_cb)
    await db.flush()

    rev = FinancialReversal(
        school_id=sid,
        salary_payment_id=sp.id,
        original_cashbook_entry_id=sp.cashbook_entry_id,
        compensating_cashbook_entry_id=comp_cb.id,
        financial_account_id=sp.financial_account_id,
        amount_paisa=sp.amount_paisa,
        reversal_date=rev_date,
        reason=reason,
        created_by_user_id=actor.user_id,
    )
    db.add(rev)

    sp.status = "reversed"
    slip.paid_paisa = max(0, slip.paid_paisa - sp.amount_paisa)
    slip.payment_status = (
        "paid" if slip.paid_paisa >= slip.net_pay_paisa else "partial" if slip.paid_paisa > 0 else "unpaid"
    )
    _sync_run_payment_totals(run, slips)
    await db.flush()

    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="payroll.payment.reversed",
        target_type="financial_reversal",
        target_id=str(rev.id),
        metadata={
            "salary_payment_id": str(sp.id),
            "reference": sp.reference,
            "amount_paisa": sp.amount_paisa,
            "reason": reason,
        },
    )
    return s.FinancialReversalOut(
        id=rev.id,
        school_id=rev.school_id,
        salary_payment_id=rev.salary_payment_id,
        financial_account_id=rev.financial_account_id,
        amount_paisa=rev.amount_paisa,
        reversal_date=rev.reversal_date,
        reason=rev.reason,
        created_at=rev.created_at,
    )


async def get_salary_payment_for_actor(
    db: AsyncSession, actor: TenantContext, payment_id: uuid.UUID
) -> tuple[SalaryPayment, Payslip, PayrollRun, str]:
    row = (
        await db.execute(
            select(SalaryPayment, Payslip, PayrollRun, FinancialAccount.name)
            .join(
                Payslip,
                (Payslip.school_id == SalaryPayment.school_id)
                & (Payslip.id == SalaryPayment.payslip_id),
            )
            .join(
                PayrollRun,
                (PayrollRun.school_id == SalaryPayment.school_id)
                & (PayrollRun.id == SalaryPayment.payroll_run_id),
            )
            .join(
                FinancialAccount,
                (FinancialAccount.school_id == SalaryPayment.school_id)
                & (FinancialAccount.id == SalaryPayment.financial_account_id),
            )
            .where(SalaryPayment.school_id == actor.school_id, SalaryPayment.id == payment_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Salary payment not found")
    sp, slip, run, acc_name = row
    if not (
        await has_permission(db, actor, "payroll.read", require_school_wide=True)
        or await has_permission(db, actor, "payroll.pay", require_school_wide=True)
    ):
        if sp.staff_id not in await own_staff_ids(db, actor):
            raise HTTPException(status_code=403, detail="Cannot access another employee's payment receipt")
    return sp, slip, run, acc_name


async def render_salary_payment_receipt_pdf(
    db: AsyncSession, sp: SalaryPayment, slip: Payslip, run: PayrollRun, acc_name: str
) -> bytes:
    sid = sp.school_id
    staff = await db.scalar(
        select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == sp.staff_id)
    )
    _, _, logo_url, header, signer, _ = await _resolve_template_snapshot(db, sid, "payslip")
    head = await build_letterhead(db, sid, "payslip", header, signer, logo_url)
    head.title = "Salary Payment Receipt"
    head.draft = sp.status == "reversed"
    head.number = sp.reference
    try:
        month = f"{datetime.strptime(run.period_key, '%Y-%m'):%B %Y}"
    except ValueError:
        month = run.period_key
    earned = [(f"Salary payment ({sp.payment_method} • {acc_name})", sp.amount_paisa)]
    taken = [("Remaining salary", max(0, slip.net_pay_paisa - slip.paid_paisa))]
    return await run_in_threadpool(
        designs.payslip,
        head,
        _staff_person(staff),
        month=month,
        paid_on=sp.payment_date,
        earned=earned,
        taken=taken,
        net=sp.amount_paisa,
    )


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
    rows = (
        await db.execute(
            select(Payslip, PayrollRun)
            .join(PayrollRun, and_(PayrollRun.school_id == Payslip.school_id, PayrollRun.id == Payslip.payroll_run_id))
            .where(
                Payslip.school_id == actor.school_id,
                Payslip.staff_id.in_(await own_staff_ids(db, actor)),
                PayrollRun.status.in_(["approved", "posted"]),
            )
            .order_by(PayrollRun.period_key.desc())
        )
    ).all()
    slip_ids = [slip.id for slip, _ in rows]
    payments_by_slip: dict[uuid.UUID, list[s.SalaryPaymentOut]] = defaultdict(list)
    if slip_ids:
        pay_rows = (
            await db.execute(
                select(SalaryPayment, FinancialAccount.name)
                .join(
                    FinancialAccount,
                    (FinancialAccount.school_id == SalaryPayment.school_id)
                    & (FinancialAccount.id == SalaryPayment.financial_account_id),
                )
                .where(
                    SalaryPayment.school_id == actor.school_id,
                    SalaryPayment.payslip_id.in_(slip_ids),
                )
                .order_by(SalaryPayment.payment_date.desc(), SalaryPayment.created_at.desc())
            )
        ).all()
        for sp, acc_name in pay_rows:
            payments_by_slip[sp.payslip_id].append(
                s.SalaryPaymentOut(
                    id=sp.id,
                    school_id=sp.school_id,
                    payroll_run_id=sp.payroll_run_id,
                    payslip_id=sp.payslip_id,
                    staff_id=sp.staff_id,
                    financial_account_id=sp.financial_account_id,
                    account_name=acc_name,
                    payment_method=sp.payment_method,
                    amount_paisa=sp.amount_paisa,
                    payment_date=sp.payment_date,
                    reference=sp.reference,
                    transaction_reference=sp.transaction_reference,
                    notes=sp.notes,
                    status=sp.status,
                    created_at=sp.created_at,
                )
            )
    return [
        s.MyPayslipOut(
            **_slip_to_out(slip, legacy=run.status == "posted").model_dump(),
            period_key=run.period_key,
            run_status=run.status,
            posted_at=run.posted_at,
            approved_at=run.approved_at,
            payments=payments_by_slip.get(slip.id, []),
        )
        for slip, run in rows
    ]


async def get_payslip_for_actor(db: AsyncSession, actor: TenantContext, payslip_id: uuid.UUID) -> Payslip:
    slip = await db.scalar(select(Payslip).where(Payslip.school_id == actor.school_id, Payslip.id == payslip_id))
    if slip is None:
        raise HTTPException(status_code=404, detail="Payslip not found")

    if await has_permission(db, actor, "payroll.read", require_school_wide=True) or await has_permission(db, actor, "payroll.pay", require_school_wide=True):
        return slip

    if slip.staff_id not in await own_staff_ids(db, actor):
        raise HTTPException(status_code=403, detail="Cannot access another employee's payslip")
    status = await db.scalar(
        select(PayrollRun.status).where(PayrollRun.school_id == slip.school_id, PayrollRun.id == slip.payroll_run_id)
    )
    if status not in ("approved", "posted"):
        raise HTTPException(status_code=404, detail="Payslip not found")
    return slip


async def get_payslip_summary(db: AsyncSession, actor: TenantContext, payslip_id: uuid.UUID) -> s.PayslipOut:
    slip = await get_payslip_for_actor(db, actor, payslip_id)
    status = await db.scalar(select(PayrollRun.status).where(
        PayrollRun.school_id == actor.school_id, PayrollRun.id == slip.payroll_run_id
    ))
    return _slip_to_out(slip, legacy=status == "posted")


async def render_payslip_pdf(db: AsyncSession, slip: Payslip) -> bytes:
    sid = slip.school_id
    run = await db.scalar(select(PayrollRun).where(PayrollRun.school_id == sid, PayrollRun.id == slip.payroll_run_id))
    staff = await db.scalar(select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.id == slip.staff_id))
    _, _, logo_url, header, signer, _ = await _resolve_template_snapshot(db, sid, "payslip")
    head = await build_letterhead(db, sid, "payslip", header, signer, logo_url)
    head.title, head.draft = "Payslip", run.status not in ("approved", "posted")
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


def _slip_to_out(p: Payslip, *, legacy: bool = False) -> s.PayslipOut:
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
        paid_paisa=p.paid_paisa,
        outstanding_paisa=0 if legacy else max(0, p.net_pay_paisa - p.paid_paisa),
        payment_status="unverified" if legacy else p.payment_status,
    )


def _run_to_out(run: PayrollRun, slips: list[Payslip], cashbook_paisa: int = 0) -> s.PayrollRunOut:
    return s.PayrollRunOut(
        revision=_revision(slips) if run.status == "prepared" else None,
        id=run.id,
        school_id=run.school_id,
        period_key=run.period_key,
        status=run.status,
        total_net_paisa=run.total_net_paisa,
        paid_paisa=run.paid_paisa,
        outstanding_paisa=0 if run.status == "posted" else max(0, run.total_net_paisa - run.paid_paisa),
        payment_status="unverified" if run.status == "posted" else run.payment_status,
        legacy_review_required=run.legacy_review_required,
        cashbook_paisa=run.paid_paisa if run.status == "approved" else cashbook_paisa,
        approved_at=run.approved_at,
        posted_at=run.posted_at,
        created_at=run.created_at,
        payslips=[_slip_to_out(p, legacy=run.status == "posted") for p in slips],
    )
