"""Fee Rule Management & Monthly Billing Preview live regression tests."""

import asyncio
import uuid
from datetime import date, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.finance.models import FeeInvoice, FeeInvoiceLine
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, User


async def _enable_billing(world, sid: uuid.UUID) -> None:  # noqa: F811
    async with world.db() as db:
        sub = await db.scalar(select(Subscription).where(Subscription.school_id == sid))
        assert sub is not None
        plan = await db.get(Plan, sub.plan_id)
        assert plan is not None
        new_plan = Plan(
            code=f"bil-{uuid.uuid4().hex[:8]}",
            name="With Billing",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=list(set([*plan.included_modules, "billing"])),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(new_plan)
        await db.flush()
        sub.plan_id = new_plan.id
        await db.commit()


async def test_fee_rules_crud_duplicates_history_and_billing_preview(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))
        s2 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))

    sid1 = uuid.UUID(s1.sid)
    sid2 = uuid.UUID(s2.sid)
    await _enable_billing(world, sid1)
    await _enable_billing(world, sid2)
    from app.modules.auth.service import get_identity_adapter

    async with world.db() as db:
        sec = await db.get(Section, uuid.UUID(s1.ids["a"]))
        assert sec is not None
        stu1 = Student(school_id=sid1, full_name="Ayesha Tariq", admission_no="FR-001", current_status="active")
        stu2 = Student(school_id=sid1, full_name="Usman Ali", admission_no="FR-002", current_status="active")
        db.add_all([stu1, stu2])
        await db.flush()
        for idx, st in enumerate((stu1, stu2), start=1):
            db.add(
                Enrolment(
                    school_id=sid1,
                    student_id=st.id,
                    section_id=sec.id,
                    school_year_id=sec.school_year_id,
                    roll_no=str(idx),
                    starts_on=today - timedelta(days=20),
                    status="active",
                )
            )
        # Accountant user (has fees.collect, NOT setup.manage)
        acc_email = f"acc-{uuid.uuid4().hex[:6]}@school.test"
        u_acc = User(
            email=acc_email,
            full_name="Accountant One",
            password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
            account_state="active",
        )
        db.add(u_acc)
        await db.flush()
        m_acc = Membership(school_id=sid1, user_id=u_acc.id, context_type="staff", status="active")
        db.add(m_acc)
        await db.flush()
        acc_role = await db.scalar(select(Role).where(Role.school_id == sid1, Role.code == "accountant"))
        assert acc_role is not None
        db.add(RoleGrant(school_id=sid1, membership_id=m_acc.id, role_id=acc_role.id))
        await db.commit()

    f1 = f"/schools/{sid1}/finance"
    f2 = f"/schools/{sid2}/finance"

    async with world.client() as owner, world.client() as owner2, world.client() as acc:
        await signed_in(s1, owner, "owner")
        await signed_in(s2, owner2, "owner")
        r_acc = await acc.post("/sessions", json={"identifier": acc_email, "password": "Pass12345!"})
        assert r_acc.status_code == 200
        assert (await acc.post("/sessions/context", json={"school_id": s1.sid, "context_type": "staff"})).status_code == 200

        # Invalid date range rejected (422)
        assert (
            await owner.post(
                f"{f1}/rules",
                json={
                    "name": "Bad Dates",
                    "category": "tuition",
                    "billing_frequency": "monthly",
                    "amount_paisa": 100_000,
                    "effective_from": str(today),
                    "effective_to": str(today - timedelta(days=1)),
                },
            )
        ).status_code == 422

        # Create primary tuition rule
        r1 = await owner.post(
            f"{f1}/rules",
            json={
                "name": "Monthly Tuition",
                "category": "tuition",
                "billing_frequency": "monthly",
                "amount_paisa": 500_000,
                "effective_from": str(today - timedelta(days=10)),
            },
        )
        assert r1.status_code == 200, r1.text
        rule_id = r1.json()["id"]
        assert r1.json()["can_delete"] is True

        # Exact duplicate active rule blocked (409)
        assert (
            await owner.post(
                f"{f1}/rules",
                json={
                    "name": "monthly tuition",
                    "category": "tuition",
                    "billing_frequency": "monthly",
                    "amount_paisa": 500_000,
                    "effective_from": str(today),
                },
            )
        ).status_code == 409

        # Different name overlapping rule allowed with overlap_warnings
        r_warn = await owner.post(
            f"{f1}/rules",
            json={
                "name": "Extra Tuition",
                "category": "tuition",
                "billing_frequency": "monthly",
                "amount_paisa": 100_000,
                "effective_from": str(today),
            },
        )
        assert r_warn.status_code == 200
        assert len(r_warn.json()["overlap_warnings"]) >= 1
        unused_id = r_warn.json()["id"]

        # Accountant without setup.manage cannot create/edit/toggle/delete rules
        assert (await acc.patch(f"{f1}/rules/{rule_id}", json={"amount_paisa": 1})).status_code == 403
        assert (await acc.patch(f"{f1}/rules/{rule_id}/status", json={"is_active": False})).status_code == 403
        assert (await acc.delete(f"{f1}/rules/{unused_id}")).status_code == 403

        # Cross-school owner cannot touch school 1 rules
        assert (await owner2.delete(f"{f1}/rules/{unused_id}")).status_code in (403, 404)
        assert (await owner2.delete(f"{f2}/rules/{unused_id}")).status_code == 404

        # Unused rule can be deleted permanently (204)
        assert (await owner.delete(f"{f1}/rules/{unused_id}")).status_code == 204

        # Preview & issue billing for current month
        pk = today.strftime("%Y-%m")
        prev = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": pk, "due_date": str(today), "dry_run": True},
        )
        assert prev.status_code == 200
        assert len(prev.json()["items"]) == 2
        assert prev.json()["total_net_paisa"] == 1_000_000
        assert prev.json()["items"][0]["lines"][0]["description"] == "Monthly Tuition"

        iss = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": pk, "due_date": str(today), "dry_run": False},
        )
        assert iss.status_code == 200 and iss.json()["invoices_created"] == 2

        # Re-running returns clear duplicate message
        iss2 = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": pk, "due_date": str(today), "dry_run": False},
        )
        assert iss2.status_code == 200 and iss2.json()["invoices_created"] == 0
        assert "already have challans" in iss2.json()["message"]

        # Referenced rule CANNOT be deleted (409)
        assert (await owner.delete(f"{f1}/rules/{rule_id}")).status_code == 409

        # Edit rule amount to PKR 6,000 — historical invoices MUST remain PKR 5,000!
        ed = await owner.patch(f"{f1}/rules/{rule_id}", json={"amount_paisa": 600_000})
        assert ed.status_code == 200 and ed.json()["amount_paisa"] == 600_000
        async with world.db() as db:
            invs = list(await db.scalars(select(FeeInvoice).where(FeeInvoice.school_id == sid1)))
            assert all(inv.net_amount_paisa == 500_000 for inv in invs)
            lines = list(await db.scalars(select(FeeInvoiceLine).where(FeeInvoiceLine.school_id == sid1)))
            assert all(ln.net_paisa == 500_000 for ln in lines)

        # Deactivate rule -> excluded from next month billing run
        deact = await owner.patch(f"{f1}/rules/{rule_id}/status", json={"is_active": False})
        assert deact.status_code == 200 and deact.json()["is_active"] is False
        assert len((await owner.get(f"{f1}/rules?status=inactive")).json()) == 1

        # Existing challans survive deactivation of the last applicable rule.
        frozen = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": pk, "due_date": str(today), "dry_run": True},
        )
        assert frozen.status_code == 200
        assert len(frozen.json()["items"]) == 2
        for item in frozen.json()["items"]:
            assert item["already_billed"] is True
            assert item["net_amount_paisa"] == 500_000
            assert item["lines"][0]["gross_paisa"] == 500_000

        next_month = (today.replace(day=28) + timedelta(days=5)).strftime("%Y-%m")
        next_due = today.replace(day=28) + timedelta(days=5)
        iss_next = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": next_month, "due_date": str(next_due), "dry_run": False},
        )
        assert iss_next.status_code == 200 and iss_next.json()["invoices_created"] == 0

        # Reactivate rule -> included again
        assert (await owner.patch(f"{f1}/rules/{rule_id}/status", json={"is_active": True})).status_code == 200
        iss_next2 = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": next_month, "due_date": str(next_due), "dry_run": False},
        )
        assert iss_next2.status_code == 200 and iss_next2.json()["invoices_created"] == 2

        # Preview an unissued period with a due date when the rule is active.
        earlier = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
        backdated = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": earlier, "due_date": str(today), "dry_run": True},
        )
        assert backdated.status_code == 200
        assert len(backdated.json()["items"]) == 2
        for item in backdated.json()["items"]:
            assert item["already_billed"] is False
            assert item["net_amount_paisa"] == 600_000
            assert item["prior_arrears_paisa"] == 0

        # Concurrent exact duplicate creation race -> exactly 1 succeeds (200), 1 gets 409
        dup_payload = {
            "name": "Concurrent Fee",
            "category": "computer",
            "billing_frequency": "monthly",
            "amount_paisa": 200_000,
            "effective_from": str(today),
        }
        c1, c2 = await asyncio.gather(
            owner.post(f"{f1}/rules", json=dup_payload),
            owner.post(f"{f1}/rules", json=dup_payload),
        )
        assert sorted([c1.status_code, c2.status_code]) == [200, 409]
        winner_id = c1.json()["id"] if c1.status_code == 200 else c2.json()["id"]
        assert (await owner.delete(f"{f1}/rules/{winner_id}")).status_code == 204

        # Preview current month AFTER editing rule to PKR 6,000 AND issuing future month:
        # 1) Already-issued challans MUST show original frozen PKR 5,000 (not recalculated PKR 6,000)
        # 2) Future month's unpaid challans MUST NOT appear as previous arrears!
        prev_after = await owner.post(
            f"{f1}/billing-runs",
            json={"period_key": pk, "due_date": str(today), "dry_run": True},
        )
        assert prev_after.status_code == 200
        for item in prev_after.json()["items"]:
            assert item["already_billed"] is True
            assert item["net_amount_paisa"] == 500_000
            assert item["prior_arrears_paisa"] == 0
            assert item["lines"][0]["gross_paisa"] == 500_000

        # Invoice list filtering by period_key, q, and status
        inv_filtered = (await owner.get(f"{f1}/invoices?period_key={pk}&q=Ayesha")).json()
        assert len(inv_filtered) == 1
        assert inv_filtered[0]["student_name"] == "Ayesha Tariq"
