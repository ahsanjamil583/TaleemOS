"""Salaries and expenses come off the cashbook balance, over HTTP against a disposable database."""

import asyncio
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import office  # noqa: F811
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811

from app.modules.finance.models import CashbookEntry
from app.modules.finance.service import PAKISTAN
from app.modules.payroll.models import PayrollRun, Payslip
from app.modules.platform.models import Plan, Subscription
from app.modules.tenancy.models import Membership


async def _enable_billing(world, office):  # noqa: F811
    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(office.school.sid)))
        plan = await db.get(Plan, current.plan_id)
        with_billing = Plan(
            code=f"t-{uuid.uuid4().hex[:8]}", name="With billing", monthly_price_paisa=0, is_active=False,
            included_modules=[*plan.included_modules, "billing"],
            max_students=plan.max_students, max_campuses=plan.max_campuses,
        )  # fmt: skip
        db.add(with_billing)
        await db.flush()
        current.plan_id = with_billing.id
        await db.commit()


async def test_salaries_and_expenses_come_off_the_balance(world, office) -> None:  # noqa: F811
    fin, pay, ids = f"{office.base}/finance", f"{office.base}/payroll", office.school.ids
    today = datetime.now(PAKISTAN).date()
    month = today.strftime("%Y-%m")
    last_month_day = today.replace(day=1) - timedelta(days=1)
    last_month = last_month_day.strftime("%Y-%m")
    following = (today.replace(day=28) + timedelta(days=5)).strftime("%Y-%m")
    await _enable_billing(world, office)

    async def ok(method: str, url: str, **kw):
        r = await getattr(office.c, method)(url, **kw)
        assert r.status_code in (200, 201), r.text
        return r.json()

    async def book(key: str = month) -> dict:
        return await ok("get", f"{fin}/cashbook", params={"period_key": key})

    acc = await ok("post", f"{fin}/funding-accounts", json={"account_type": "cash", "name": "Cash in Hand", "is_default": True})
    acc_id = acc["id"]

    async def entry(kind: str, amount: int, day: date = today) -> dict:
        body = {
            "financial_account_id": acc_id,
            "entry_date": str(day),
            "entry_type": kind,
            "category": "general",
            "amount_paisa": amount,
            "description": "Test entry",
        }
        return await ok("post", f"{fin}/cashbook", json=body)

    async def salary(staff: str, base: int):
        await ok("post", f"{pay}/salaries", json={"staff_id": ids[staff], "base_salary_paisa": base, "effective_from": str(today)})

    # What last month left over starts this month.
    await entry("other_income", 2_000_000, last_month_day)
    await entry("expense", 100_000, last_month_day)
    assert (await book())["opening_balance_paisa"] == 1_900_000
    await ok("post", f"{fin}/periods/close", json={"period_key": last_month})
    closed = await book(last_month)
    assert (closed["status"], closed["closing_balance_paisa"]) == ("closed", 1_900_000)
    assert (await book())["opening_balance_paisa"] == 1_900_000

    # Preparing and approving take nothing.
    await salary("t1", 600_000)
    run = await ok("post", f"{pay}/runs/prepare", json={"period_key": month})
    assert (await book())["total_expenses_paisa"] == 0
    assert (await office.c.post(f"{pay}/runs/{run['id']}/post")).status_code == 409
    assert (await office.c.post(f"{pay}/runs/{run['id']}/record-paid")).status_code == 409
    approved = await ok("post", f"{pay}/runs/{run['id']}/approve", json={"reviewed_revision": run["revision"]})
    assert approved["status"] == "approved"
    assert (await book())["total_expenses_paisa"] == 0

    # Paying takes the salaries off once; a closed month or future date refuses.
    pay_all = f"{pay}/runs/{run['id']}/pay-all"
    assert (await office.c.post(pay_all, headers={"Idempotency-Key": "bulk-0"}, json={"financial_account_id": acc_id, "payment_method": "cash", "payment_date": str(last_month_day)})).status_code == 409
    assert (await office.c.post(pay_all, headers={"Idempotency-Key": "bulk-1"}, json={"financial_account_id": acc_id, "payment_method": "cash", "payment_date": str(today + timedelta(days=1))})).status_code == 422
    assert (await ok("post", pay_all, headers={"Idempotency-Key": "bulk-2"}, json={"financial_account_id": acc_id, "payment_method": "cash", "payment_date": str(today)}))["paid_paisa"] == 600_000
    assert (await office.c.post(pay_all, headers={"Idempotency-Key": "bulk-3"}, json={"financial_account_id": acc_id, "payment_method": "cash", "payment_date": str(today)})).status_code == 409
    now = await book()
    assert (now["total_expenses_paisa"], now["closing_balance_paisa"]) == (600_000, 1_300_000)
    [line] = now["entries"]
    assert (line["category"], line["status"]) == ("salaries", "posted")
    assert "Teacher" not in line["description"], "the cashbook does not show who earns what"

    # A small expense counts at once, a large one after approval.
    await entry("expense", 150_000)
    large = await entry("expense", 700_000)
    now = await book()
    assert (now["pending_expenses_paisa"], now["closing_balance_paisa"]) == (700_000, 1_150_000)
    await ok("post", f"{fin}/cashbook/{large['id']}/approve")
    now = await book()
    assert (now["pending_expenses_paisa"], now["closing_balance_paisa"]) == (0, 450_000)
    assert (await book(following))["opening_balance_paisa"] == 450_000

    # The owner's dashboard counts the same money.
    owner = await ok("get", f"{office.base}/dashboards/owner", params={"period_key": month})
    assert (owner["expenses_paisa"], owner["net_paisa"]) == (1_450_000, -1_450_000)

    async with world.client() as t1:
        await signed_in(office.school, t1, "t1")
        assert (await t1.post(f"{pay}/runs/{run['id']}/record-paid")).status_code == 403
        assert (await t1.get(f"{fin}/cashbook", params={"period_key": month})).status_code == 403


async def test_a_month_posted_before_this_can_be_recorded_once(world, office) -> None:  # noqa: F811
    pay, today = f"{office.base}/payroll", datetime.now(PAKISTAN).date()
    await _enable_billing(world, office)
    account = await office.c.post(f"{office.base}/finance/funding-accounts", json={"name": "Cash", "account_type": "cash"})
    assert account.status_code == 201, account.text
    account_id = account.json()["id"]
    previous = today.replace(day=1) - timedelta(days=1)
    sid = uuid.UUID(office.school.sid)
    async with world.db() as db:
        owner_uid = await db.scalar(select(Membership.user_id).where(Membership.school_id == sid).limit(1))
        db.add(CashbookEntry(
            school_id=sid, financial_account_id=uuid.UUID(account_id), entry_date=previous, entry_type="other_income", category="general",
            amount_paisa=640_000, description="Seed balance", status="posted", created_by_user_id=owner_uid,
        ))
        legacy_run = PayrollRun(
            school_id=sid,
            period_key=today.strftime("%Y-%m"),
            status="posted",
            total_net_paisa=640_000,
            prepared_by_user_id=owner_uid,
            posted_by_user_id=owner_uid,
            legacy_review_required=True,
        )
        db.add(legacy_run)
        await db.flush()
        db.add(Payslip(
            school_id=sid,
            payroll_run_id=legacy_run.id,
            staff_id=uuid.UUID(office.school.ids["t1"]),
            base_salary_paisa=640_000,
            allowances_paisa=0,
            deductions_paisa=0,
            unpaid_leave_days=0,
            leave_deduction_paisa=0,
            net_pay_paisa=640_000,
        ))
        await db.commit()
        run_id = legacy_run.id

    assert (await office.c.get(f"{pay}/runs")).json()[0]["cashbook_paisa"] == 0
    url = f"{pay}/runs/{run_id}/record-paid"
    assert (await office.c.post(url)).status_code == 409
    first = await office.c.post(url, json={"paid_on": str(previous), "financial_account_id": account_id})
    assert first.status_code == 200 and first.json()["cashbook_paisa"] == 640_000
    assert (await office.c.post(url)).status_code == 409
    run = (await office.c.get(f"{pay}/runs")).json()[0]
    slip_id = run["payslips"][0]["id"]
    slip = (await office.c.get(f"{pay}/payslips/{slip_id}")).json()
    assert slip["payment_status"] == "unverified" and slip["outstanding_paisa"] == 0
    [entry] = run["legacy_entries"]
    reverse = f"{pay}/runs/{run_id}/legacy/{entry['id']}/reverse"
    body = {"reason": "Confirmed duplicate historical expense", "confirmed_error_or_recovery": True}
    assert (await office.c.post(reverse, json={**body, "confirmed_error_or_recovery": False})).status_code == 422
    assert (await office.c.post(reverse, json=body)).status_code == 204
    assert (await office.c.post(reverse, json=body)).status_code == 409
    run = (await office.c.get(f"{pay}/runs")).json()[0]
    assert run["cashbook_paisa"] == 0 and run["legacy_entries"][0]["reversed"]
    assert run["payslips"][0]["paid_paisa"] == 0
    period = {"period_key": today.strftime("%Y-%m")}
    for endpoint in ("finance/cashbook", "dashboards/owner"):
        summary = (await office.c.get(f"{office.base}/{endpoint}", params=period)).json()
        assert summary["outstanding_salaries_paisa"] == 0
        assert summary.get("total_salaries_paid_paisa", summary.get("salaries_paid_paisa")) == -640_000
    assert summary["total_available_funds_paisa"] == 640_000


async def test_intermediate_balance_is_protected(world, office):  # noqa: F811
    await _enable_billing(world, office)
    fin = f"{office.base}/finance"
    account = await office.c.post(f"{fin}/funding-accounts", json={"name": "Test cash", "account_type": "cash"})
    today = datetime.now(PAKISTAN).date()

    async def entry(days, kind, amount):
        return await office.c.post(f"{fin}/cashbook", json={
            "financial_account_id": account.json()["id"], "entry_type": kind, "category": "general",
            "entry_date": str(today - timedelta(days=days)), "amount_paisa": amount, "description": "Test funds",
        })

    for args in [(3, "other_income", 100_000), (1, "expense", 90_000), (0, "other_income", 100_000)]:
        response = await entry(*args)
        assert response.status_code in (200, 201), response.text
    denied = await entry(2, "expense", 50_000)
    assert denied.status_code == 409
    assert denied.json()["detail"]["available_paisa"] == 10_000

    # Salary and expense contend for the same 110,000. Only one can spend 80,000.
    pay = f"{office.base}/payroll"
    await office.c.post(f"{pay}/salaries", json={
        "staff_id": office.school.ids["t1"], "base_salary_paisa": 80_000, "effective_from": str(today),
    })
    run = (await office.c.post(f"{pay}/runs/prepare", json={"period_key": today.strftime("%Y-%m")})).json()
    url = f"{pay}/runs/{run['id']}"
    approved = await office.c.post(f"{url}/approve", json={"reviewed_revision": run["revision"]})
    assert approved.status_code == 200
    salary, expense = await asyncio.gather(
        office.c.post(f"{url}/pay-all", headers={"Idempotency-Key": "concurrent-bulk"}, json={
            "financial_account_id": account.json()["id"], "payment_method": "cash", "payment_date": str(today),
        }),
        entry(0, "expense", 80_000),
    )
    assert sorted([salary.status_code, expense.status_code]) in ([200, 409], [201, 409])
    balances = (await office.c.get(f"{fin}/funding-accounts")).json()
    assert balances["total_available_paisa"] == 30_000
