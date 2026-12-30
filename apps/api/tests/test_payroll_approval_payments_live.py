"""Batch 2 & 3 (PF04-PF09) live tests: payroll approval, balance protection, partial and bulk salary payments."""

import asyncio
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811

from app.modules.finance.service import PAKISTAN
from app.modules.platform.models import Plan, Subscription
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, User


async def test_payroll_approval_balance_protection_and_payments(world, office) -> None:  # noqa: F811
    fin = f"{office.base}/finance"
    pay = f"{office.base}/payroll"
    ids = office.school.ids
    today = datetime.now(PAKISTAN).date()
    month = today.strftime("%Y-%m")

    async with world.db() as db:
        current = await db.scalar(
            select(Subscription).where(Subscription.school_id == uuid.UUID(office.school.sid))
        )
        plan = await db.get(Plan, current.plan_id)
        with_billing = Plan(
            code=f"t-{uuid.uuid4().hex[:8]}",
            name="With billing",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=[*plan.included_modules, "billing"],
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(with_billing)
        await db.flush()
        current.plan_id = with_billing.id
        await db.commit()

    # 1. Save two salaries and prepare + approve payroll with ZERO available funds.
    assert (
        await office.c.post(
            f"{pay}/salaries",
            json={"staff_id": ids["t1"], "base_salary_paisa": 640_000, "effective_from": str(today)},
        )
    ).status_code == 200
    assert (
        await office.c.post(
            f"{pay}/salaries",
            json={"staff_id": ids["t2"], "base_salary_paisa": 360_000, "effective_from": str(today)},
        )
    ).status_code == 200

    run = (await office.c.post(f"{pay}/runs/prepare", json={"period_key": month})).json()
    assert run["status"] == "prepared"
    assert run["total_net_paisa"] == 1_000_000

    approved = (
        await office.c.post(
            f"{pay}/runs/{run['id']}/approve",
            json={"reviewed_revision": run["revision"]},
        )
    ).json()
    assert approved["status"] == "approved"
    assert approved["payment_status"] == "unpaid"
    assert approved["paid_paisa"] == 0
    assert approved["outstanding_paisa"] == 1_000_000

    # Zero cashbook deduction on approval.
    cb_after_approve = (await office.c.get(f"{fin}/cashbook", params={"period_key": month})).json()
    assert cb_after_approve["total_expenses_paisa"] == 0
    assert cb_after_approve["closing_balance_paisa"] == 0

    # Staff can see approved payslip with unpaid status.
    async with world.client() as t1_client:
        await signed_in(office.school, t1_client, "t1")
        mine = (await t1_client.get(f"{pay}/my-payslips")).json()
        assert len(mine) == 1
        assert mine[0]["payment_status"] == "unpaid"
        assert mine[0]["outstanding_paisa"] == 640_000

    # 2. Create Cash in Hand with PKR 4,500.00 (450,000 paisa).
    cash_acc = (
        await office.c.post(
            f"{fin}/funding-accounts",
            json={"account_type": "cash", "name": "Cash in Hand", "is_default": True},
        )
    ).json()
    cash_id = cash_acc["id"]
    assert (
        await office.c.post(
            f"{fin}/funds",
            json={
                "entry_type": "owner_contribution",
                "financial_account_id": cash_id,
                "amount_paisa": 450_000,
                "entry_date": str(today),
                "description": "Partial seed",
            },
        )
    ).status_code == 201

    # Expense exceeding available balance is blocked (409).
    over_exp = await office.c.post(
        f"{fin}/cashbook",
        json={
            "financial_account_id": cash_id,
            "entry_date": str(today),
            "entry_type": "expense",
            "category": "utilities",
            "amount_paisa": 500_000,
            "description": "Too expensive",
        },
    )
    assert over_exp.status_code == 409
    assert over_exp.json()["detail"]["code"] == "insufficient_funds"
    assert over_exp.json()["detail"]["shortfall_paisa"] == 50_000

    # Atomic bulk pay exceeding available balance is blocked (409) with zero partial payments.
    over_bulk = await office.c.post(
        f"{pay}/runs/{run['id']}/pay-all",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "payment_date": str(today),
        },
    )
    missing_key = await office.c.post(
        f"{pay}/runs/{run['id']}/pay-all",
        json={"financial_account_id": cash_id, "payment_method": "cash", "payment_date": str(today)},
    )
    assert missing_key.status_code == 422
    assert over_bulk.status_code == 409
    assert over_bulk.json()["detail"]["code"] == "insufficient_funds"
    assert over_bulk.json()["detail"]["shortfall_paisa"] == 550_000

    # 3. Partial payment to t1 (PKR 2,000.00 = 200,000 paisa).
    t1_slip = next(p for p in approved["payslips"] if p["staff_id"] == ids["t1"])
    # Digital payment without transaction_reference is rejected (422).
    bad_digital = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "bank_transfer",
            "amount_paisa": 200_000,
            "payment_date": str(today),
        },
    )
    assert bad_digital.status_code == 422

    # Overpayment is rejected (422).
    over_pay = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "amount_paisa": 700_000,
            "payment_date": str(today),
        },
    )
    assert over_pay.status_code == 422

    part_pay = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "amount_paisa": 200_000,
            "payment_date": str(today),
            "notes": "Advance salary",
        },
    )
    assert part_pay.status_code == 201, part_pay.text
    assert part_pay.json()["reference"].startswith("SAL-")

    # Cashbook shows expense without exposing staff name.
    cb_after_part = (await office.c.get(f"{fin}/cashbook", params={"period_key": month})).json()
    assert cb_after_part["total_expenses_paisa"] == 200_000
    assert cb_after_part["closing_balance_paisa"] == 250_000
    exp_entries = [e for e in cb_after_part["entries"] if e["entry_type"] == "expense"]
    assert len(exp_entries) == 1
    assert "Teacher" not in exp_entries[0]["description"]

    # 4. Add PKR 6,000.00 (600,000 paisa) so Cash in Hand = 850,000 paisa, then bulk-pay remaining 800,000 paisa.
    assert (
        await office.c.post(
            f"{fin}/funds",
            json={
                "entry_type": "owner_contribution",
                "financial_account_id": cash_id,
                "amount_paisa": 600_000,
                "entry_date": str(today),
                "description": "Cover remaining payroll",
            },
        )
    ).status_code == 201

    bulk_ok = await office.c.post(
        f"{pay}/runs/{run['id']}/pay-all",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "payment_date": str(today),
        },
    )
    assert bulk_ok.status_code == 200, bulk_ok.text
    bulk_data = bulk_ok.json()
    assert bulk_data["payment_status"] == "paid"
    assert bulk_data["paid_paisa"] == 1_000_000
    assert bulk_data["outstanding_paisa"] == 0

    # Duplicate payment on fully paid run or payslip is blocked (409).
    dup_pay = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "amount_paisa": 100,
            "payment_date": str(today),
        },
    )
    assert dup_pay.status_code == 409

    # Remaining balance in Cash in Hand = 50,000 paisa (PKR 500.00).
    acc_summary = (await office.c.get(f"{fin}/funding-accounts")).json()
    assert acc_summary["total_available_paisa"] == 50_000

    # Payment history endpoint lists all 3 transactions (1 partial + 2 from pay-all).
    history = (await office.c.get(f"{pay}/runs/{run['id']}/payments")).json()
    assert len(history) == 3
    assert sum(h["amount_paisa"] for h in history) == 1_000_000

    # 5. Staff sees payment history on my-payslips & can download receipt PDF; other staff gets 403.
    t1_payment = next(h for h in history if h["staff_id"] == ids["t1"])
    async with world.client() as t1_client, world.client() as t2_client:
        await signed_in(office.school, t1_client, "t1")
        await signed_in(office.school, t2_client, "t2")
        mine_paid = (await t1_client.get(f"{pay}/my-payslips")).json()
        assert mine_paid[0]["payment_status"] == "paid"
        assert mine_paid[0]["outstanding_paisa"] == 0
        assert len(mine_paid[0]["payments"]) == 2
        rcpt = await t1_client.get(f"{pay}/payments/{t1_payment['id']}/receipt.pdf")
        assert rcpt.status_code == 200 and rcpt.headers["content-type"] == "application/pdf"
        assert (await t2_client.get(f"{pay}/payments/{t1_payment['id']}/receipt.pdf")).status_code == 403
        assert (
            await t1_client.post(
                f"{pay}/payments/{t1_payment['id']}/reverse",
                json={"reason": "Unauthorized attempt"},
            )
        ).status_code == 403

    # 6. Authorized reversal restores account balance and payslip outstanding without deleting original.
    rev = await office.c.post(
        f"{pay}/payments/{t1_payment['id']}/reverse",
        json={"reason": "Paid to wrong account"},
    )
    assert rev.status_code == 200, rev.text
    assert rev.json()["amount_paisa"] == t1_payment["amount_paisa"]

    # Duplicate reversal is blocked (409).
    dup_rev = await office.c.post(
        f"{pay}/payments/{t1_payment['id']}/reverse",
        json={"reason": "Second attempt"},
    )
    assert dup_rev.status_code == 409

    # Balance restored by reversed amount, and cashbook + owner dashboard reconcile.
    expected_bal = 50_000 + t1_payment["amount_paisa"]
    acc_after_rev = (await office.c.get(f"{fin}/funding-accounts")).json()
    assert acc_after_rev["total_available_paisa"] == expected_bal

    cb_final = (await office.c.get(f"{fin}/cashbook", params={"period_key": month})).json()
    assert cb_final["closing_balance_paisa"] == expected_bal
    assert cb_final["outstanding_salaries_paisa"] == t1_payment["amount_paisa"]
    assert cb_final["projected_balance_after_salaries_paisa"] == 50_000

    owner_dash = (
        await office.c.get(f"{office.base}/dashboards/owner", params={"period_key": month})
    ).json()
    assert owner_dash["total_available_funds_paisa"] == expected_bal
    assert owner_dash["outstanding_salaries_paisa"] == t1_payment["amount_paisa"]
    assert owner_dash["insufficient_funds_alert"] is False

    # 7. C01/C03/C04/C05/C06/H01/H02/H03/H04 checks:
    # C01: legacy /post endpoint retired (409).
    assert (await office.c.post(f"{pay}/runs/{run['id']}/post")).status_code == 409

    # C03 & C04: manual cashbook rejects missing financial_account_id and rejects 'refund' entry_type.
    assert (
        await office.c.post(
            f"{fin}/cashbook",
            json={
                "entry_date": str(today),
                "entry_type": "expense",
                "category": "utilities",
                "amount_paisa": 1000,
                "description": "Missing account",
            },
        )
    ).status_code == 422
    assert (
        await office.c.post(
            f"{fin}/cashbook",
            json={
                "financial_account_id": cash_id,
                "entry_date": str(today),
                "entry_type": "refund",
                "category": "fee_refund",
                "amount_paisa": 1000,
                "description": "Bypass refund",
            },
        )
    ).status_code == 422

    # C06: Idempotency-Key prevents duplicate partial payment on retry, rejects altered payload (409).
    idem_key = f"pay-retry-{uuid.uuid4().hex}"
    retry_body = {
        "financial_account_id": cash_id,
        "payment_method": "cash",
        "amount_paisa": 50_000,
        "payment_date": str(today),
    }
    async def retry():
        return await office.c.post(
            f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
            headers={"Idempotency-Key": idem_key},
            json=retry_body,
        )

    first_try, second_try = await asyncio.gather(retry(), retry())
    assert first_try.status_code == 201, first_try.text
    assert second_try.status_code == 201
    assert second_try.json()["id"] == first_try.json()["id"]
    altered_try = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": idem_key},
        json={**retry_body, "amount_paisa": 40_000},
    )
    assert altered_try.status_code == 409

    # H01: Backdated payment before funds existed is blocked (409).
    yesterday = today - timedelta(days=1)
    backdated = await office.c.post(
        f"{pay}/runs/{run['id']}/payslips/{t1_slip['id']}/pay",
        headers={"Idempotency-Key": str(uuid.uuid4())},
        json={
            "financial_account_id": cash_id,
            "payment_method": "cash",
            "amount_paisa": 10_000,
            "payment_date": str(yesterday),
        },
    )
    assert backdated.status_code == 409

    # H02 & H03: Reversal before payment_date (422) and whitespace-only reason (422).
    assert (
        await office.c.post(
            f"{pay}/payments/{first_try.json()['id']}/reverse",
            json={"reason": "     "},
        )
    ).status_code == 422
    assert (
        await office.c.post(
            f"{pay}/payments/{first_try.json()['id']}/reverse",
            json={"reason": "Too early", "reversal_date": str(yesterday)},
        )
    ).status_code == 422

    # H04: Reopen approved run with payments is blocked (409).
    assert (
        await office.c.post(
            f"{pay}/runs/{run['id']}/reopen",
            json={"reason": "Fix salary"},
        )
    ).status_code == 409

    # C05: Principal cannot configure salaries (403); Accountant cannot add owner funds by default (403).
    from tests.test_hybrid_flows_live import PASSWORD

    prin_email = await world.add_user(f"prin{uuid.uuid4().hex[:6]}")
    acct_email = await world.add_user(f"acct{uuid.uuid4().hex[:6]}")
    async with world.db() as db:
        sid = uuid.UUID(office.school.sid)
        for email, code in ((prin_email, "principal"), (acct_email, "accountant")):
            uid = await db.scalar(select(User.id).where(User.email == email))
            role = await db.scalar(select(Role).where(Role.school_id == sid, Role.code == code))
            mem = Membership(school_id=sid, user_id=uid, context_type="staff", status="active")
            db.add(mem)
            await db.flush()
            db.add(RoleGrant(school_id=sid, membership_id=mem.id, role_id=role.id))
        await db.commit()

    async with world.client() as prin_client, world.client() as acct_client:
        assert (await prin_client.post("/sessions", json={"identifier": prin_email, "password": PASSWORD})).status_code == 200
        assert (
            await prin_client.post(
                f"{pay}/salaries",
                json={"staff_id": ids["t1"], "base_salary_paisa": 700_000, "effective_from": str(today)},
            )
        ).status_code == 403
        assert (await acct_client.post("/sessions", json={"identifier": acct_email, "password": PASSWORD})).status_code == 200
        assert (
            await acct_client.post(
                f"{fin}/funds",
                json={
                    "entry_type": "owner_contribution",
                    "financial_account_id": cash_id,
                    "amount_paisa": 100_000,
                    "entry_date": str(today),
                    "description": "Unauthorized",
                },
            )
        ).status_code == 403

        # A campus grant cannot expose a school-wide payroll run or a school-wide account.
        async with world.db() as db:
            campus = await db.scalar(select(Campus).where(Campus.school_id == sid).limit(1))
            grant = await db.scalar(select(RoleGrant).where(
                RoleGrant.school_id == sid, RoleGrant.membership_id == mem.id,
            ))
            grant.campus_id = campus.id
            await db.commit()
        assert (await acct_client.get(f"{pay}/runs")).status_code == 403
        assert (await acct_client.post(f"{pay}/runs/prepare", json={"period_key": today.strftime("%Y-%m")})).status_code == 403
        scoped = await acct_client.get(f"{fin}/funding-accounts")
        assert scoped.status_code == 200 and scoped.json()["accounts"] == []
        scoped_book = await acct_client.get(f"{fin}/cashbook", params={"period_key": today.strftime("%Y-%m")})
        assert scoped_book.status_code == 200, scoped_book.text
