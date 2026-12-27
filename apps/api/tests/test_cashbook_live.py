"""Salaries and expenses come off the cashbook balance, over HTTP against a disposable database."""

import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import delete, select
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.finance.models import CashbookEntry
from app.modules.finance.service import PAKISTAN
from app.modules.platform.models import Plan, Subscription


async def test_salaries_and_expenses_come_off_the_balance(world, office) -> None:  # noqa: F811
    fin, pay, ids = f"{office.base}/finance", f"{office.base}/payroll", office.school.ids
    today = datetime.now(PAKISTAN).date()
    month = today.strftime("%Y-%m")
    last_month_day = today.replace(day=1) - timedelta(days=1)
    last_month = last_month_day.strftime("%Y-%m")
    following = (today.replace(day=28) + timedelta(days=5)).strftime("%Y-%m")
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

    async def ok(method: str, url: str, **kw):
        r = await getattr(office.c, method)(url, **kw)
        assert r.status_code == 200, r.text
        return r.json()

    async def book(key: str = month) -> dict:
        return await ok("get", f"{fin}/cashbook", params={"period_key": key})

    async def entry(kind: str, amount: int, day: date = today) -> dict:
        body = {"entry_date": str(day), "entry_type": kind, "category": "general", "amount_paisa": amount, "description": "Test entry"}  # fmt: skip
        return await ok("post", f"{fin}/cashbook", json=body)

    async def salary(staff: str, base: int):
        await ok("post", f"{pay}/salaries", json={"staff_id": ids[staff], "base_salary_paisa": base, "effective_from": str(today)})  # fmt: skip

    # What last month left over starts this month.
    await entry("other_income", 2_000_000, last_month_day)
    await entry("expense", 100_000, last_month_day)
    assert (await book())["opening_balance_paisa"] == 1_900_000
    await ok("post", f"{fin}/periods/close", json={"period_key": last_month})
    closed = await book(last_month)
    assert (closed["status"], closed["closing_balance_paisa"]) == ("closed", 1_900_000)
    assert (await book())["opening_balance_paisa"] == 1_900_000

    # Preparing takes nothing. A closed month or a future date refuses, and nothing is posted.
    await salary("t1", 600_000)
    run = await ok("post", f"{pay}/runs/prepare", json={"period_key": month})
    assert (await book())["total_expenses_paisa"] == 0
    post = f"{pay}/runs/{run['id']}/post"
    assert (await office.c.post(f"{pay}/runs/{run['id']}/record-paid")).status_code == 409
    assert (await office.c.post(post, json={"paid_on": str(last_month_day)})).status_code == 409
    assert (await office.c.post(post, json={"paid_on": str(today + timedelta(days=1))})).status_code == 422
    assert (await ok("get", f"{pay}/runs"))[0]["status"] == "prepared"

    # Posting takes the salaries off once, however often it is pressed.
    assert (await ok("post", post, json={"paid_on": str(today)}))["cashbook_paisa"] == 600_000
    assert (await ok("post", post))["cashbook_paisa"] == 600_000
    assert (await office.c.post(f"{pay}/runs/{run['id']}/record-paid")).status_code == 409
    now = await book()
    assert (now["total_expenses_paisa"], now["closing_balance_paisa"]) == (600_000, 1_300_000)
    [line] = now["entries"]
    assert (line["category"], line["status"]) == ("salaries", "posted")
    assert "Teacher" not in line["description"], "the cashbook does not show who earns what"

    # Someone added later adds only their own pay.
    await salary("t2", 400_000)
    assert (await ok("post", f"{pay}/runs/{run['id']}/add-missing"))["cashbook_paisa"] == 1_000_000
    now = await book()
    assert sorted(e["amount_paisa"] for e in now["entries"]) == [400_000, 600_000]
    assert now["closing_balance_paisa"] == 900_000
    assert (await ok("get", f"{pay}/runs"))[0]["cashbook_paisa"] == 1_000_000

    # A small expense counts at once, a large one after approval.
    await entry("expense", 150_000)
    large = await entry("expense", 700_000)
    now = await book()
    assert (now["pending_expenses_paisa"], now["closing_balance_paisa"]) == (700_000, 750_000)
    await ok("post", f"{fin}/cashbook/{large['id']}/approve")
    now = await book()
    assert (now["pending_expenses_paisa"], now["closing_balance_paisa"]) == (0, 50_000)
    assert (await book(following))["opening_balance_paisa"] == 50_000

    # The owner's dashboard counts the same money.
    owner = await ok("get", f"{office.base}/dashboards/owner", params={"period_key": month})
    assert (owner["expenses_paisa"], owner["net_paisa"]) == (1_850_000, -1_850_000)

    async with world.client() as t1:
        await signed_in(office.school, t1, "t1")
        assert (await t1.post(f"{pay}/runs/{run['id']}/record-paid")).status_code == 403
        assert (await t1.get(f"{fin}/cashbook", params={"period_key": month})).status_code == 403


async def test_a_month_posted_before_this_can_be_recorded_once(world, office) -> None:  # noqa: F811
    pay, today = f"{office.base}/payroll", datetime.now(PAKISTAN).date()
    body = {"staff_id": office.school.ids["t1"], "base_salary_paisa": 640_000, "effective_from": str(today)}
    assert (await office.c.post(f"{pay}/salaries", json=body)).status_code == 200
    run = (await office.c.post(f"{pay}/runs/prepare", json={"period_key": today.strftime("%Y-%m")})).json()
    assert (await office.c.post(f"{pay}/runs/{run['id']}/post")).status_code == 200
    async with world.db() as db:
        await db.execute(delete(CashbookEntry).where(CashbookEntry.school_id == run["school_id"]))
        await db.commit()
    assert (await office.c.get(f"{pay}/runs")).json()[0]["cashbook_paisa"] == 0
    url = f"{pay}/runs/{run['id']}/record-paid"
    first = await office.c.post(url, json={"paid_on": str(today)})
    assert first.status_code == 200 and first.json()["cashbook_paisa"] == 640_000
    assert (await office.c.post(url)).status_code == 409
