"""Batch 1 (PF01-PF03) live tests: funding accounts, opening balances, owner funds, and transfers."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.finance.service import PAKISTAN
from app.modules.platform.models import Plan, Subscription


async def test_funding_accounts_contributions_and_transfers(world, office) -> None:  # noqa: F811
    fin = f"{office.base}/finance"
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

    # 1. Teacher without finance permissions is blocked.
    async with world.client() as t1:
        await signed_in(office.school, t1, "t1")
        assert (await t1.get(f"{fin}/funding-accounts")).status_code == 403
        assert (await t1.get(f"{fin}/funds")).status_code == 403
        assert (await t1.get(f"{fin}/transfers")).status_code == 403

    # 2. Create a receiving payment account and link it to a bank funding account.
    r_pa = await office.c.post(
        f"{fin}/payment-accounts",
        json={
            "method_type": "bank_transfer",
            "label": "HBL Fee Account",
            "account_title": "Test School",
            "bank_name": "HBL",
            "account_number": "1234-5678",
            "is_default": True,
            "is_active": True,
        },
    )
    assert r_pa.status_code == 201, r_pa.text
    pa_id = r_pa.json()["id"]

    r_cash = await office.c.post(
        f"{fin}/funding-accounts",
        json={"account_type": "cash", "name": "Cash in Hand", "is_default": True},
    )
    assert r_cash.status_code == 201, r_cash.text
    cash_id = r_cash.json()["id"]

    # Duplicate account name rejected.
    dup_acc = await office.c.post(
        f"{fin}/funding-accounts",
        json={"account_type": "cash", "name": "cash in hand"},
    )
    assert dup_acc.status_code == 409

    r_bank = await office.c.post(
        f"{fin}/funding-accounts",
        json={
            "account_type": "bank",
            "name": "HBL Bank",
            "receiving_account_id": pa_id,
            "bank_name": "HBL",
            "account_number": "1234-5678",
        },
    )
    assert r_bank.status_code == 201, r_bank.text
    bank_id = r_bank.json()["id"]

    # 3. Add opening balance and owner contribution to Cash in Hand.
    r_open = await office.c.post(
        f"{fin}/funds",
        json={
            "entry_type": "opening_balance",
            "financial_account_id": cash_id,
            "amount_paisa": 450_000,
            "entry_date": str(today),
            "description": "Initial cash drawer",
        },
    )
    assert r_open.status_code == 201, r_open.text
    assert r_open.json()["reference"].startswith("FND-")

    r_contrib = await office.c.post(
        f"{fin}/funds",
        json={
            "entry_type": "owner_contribution",
            "financial_account_id": cash_id,
            "amount_paisa": 1_000_000,
            "entry_date": str(today),
            "description": "Funds added for staff salaries",
        },
    )
    assert r_contrib.status_code == 201, r_contrib.text

    # Cash in Hand = 1,450,000 paisa (PKR 14,500.00); HBL Bank = 0.
    summary = (await office.c.get(f"{fin}/funding-accounts")).json()
    assert summary["total_available_paisa"] == 1_450_000
    by_id = {a["id"]: a for a in summary["accounts"]}
    assert by_id[cash_id]["available_balance_paisa"] == 1_450_000
    assert by_id[bank_id]["available_balance_paisa"] == 0

    # Cashbook reflects contributions separately without inflating fee receipts.
    cb = (await office.c.get(f"{fin}/cashbook", params={"period_key": month})).json()
    assert cb["total_receipts_paisa"] == 0
    assert cb["total_contributions_paisa"] == 1_450_000
    assert cb["closing_balance_paisa"] == 1_450_000

    # 4. Transfer exceeding balance is blocked (409); same-account transfer is blocked (422).
    over_trf = await office.c.post(
        f"{fin}/transfers",
        json={
            "from_account_id": cash_id,
            "to_account_id": bank_id,
            "amount_paisa": 2_000_000,
            "transfer_date": str(today),
            "description": "Too much",
        },
    )
    assert over_trf.status_code == 409
    assert "Insufficient funds" in over_trf.json()["detail"]["message"]

    same_trf = await office.c.post(
        f"{fin}/transfers",
        json={
            "from_account_id": cash_id,
            "to_account_id": cash_id,
            "amount_paisa": 100_000,
            "transfer_date": str(today),
            "description": "Same",
        },
    )
    assert same_trf.status_code == 422

    # Valid transfer of PKR 5,000.00 (500,000 paisa) preserves school-wide total.
    ok_trf = await office.c.post(
        f"{fin}/transfers",
        json={
            "from_account_id": cash_id,
            "to_account_id": bank_id,
            "amount_paisa": 500_000,
            "transfer_date": str(today),
            "description": "Deposit cash to HBL",
        },
    )
    assert ok_trf.status_code == 201, ok_trf.text
    assert ok_trf.json()["reference"].startswith("TRF-")

    summary_after = (await office.c.get(f"{fin}/funding-accounts")).json()
    assert summary_after["total_available_paisa"] == 1_450_000
    by_id_after = {a["id"]: a for a in summary_after["accounts"]}
    assert by_id_after[cash_id]["available_balance_paisa"] == 950_000
    assert by_id_after[bank_id]["available_balance_paisa"] == 500_000

    cb_after = (await office.c.get(f"{fin}/cashbook", params={"period_key": month})).json()
    assert cb_after["closing_balance_paisa"] == 1_450_000

    # 5. Another school cannot see or access this school's funding accounts.
    async with world.operator() as op:
        other = await make_school(world, op, starts=today, ends=today + timedelta(days=30))
    async with world.db() as db:
        other_sub = await db.scalar(
            select(Subscription).where(Subscription.school_id == uuid.UUID(other.sid))
        )
        other_sub.plan_id = with_billing.id
        await db.commit()
    async with world.client() as other_client:
        await signed_in(other, other_client, "owner")
        other_res = await other_client.get(f"/schools/{other.sid}/finance/funding-accounts")
        assert other_res.status_code == 200, other_res.text
        assert other_res.json()["accounts"] == []
        cross = await other_client.post(
            f"/schools/{other.sid}/finance/funds",
            json={
                "entry_type": "owner_contribution",
                "financial_account_id": cash_id,
                "amount_paisa": 100_000,
                "entry_date": str(today),
                "description": "Cross tenant attempt",
            },
        )
        assert cross.status_code == 404
