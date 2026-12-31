"""Comprehensive Subscription & Plan Management live tests (Phases 1–4)."""

import asyncio
import uuid
from datetime import date, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.finance.models import CashbookEntry
from app.modules.platform.models import Plan, PlatformInvoice, Subscription
from app.modules.platform.subscription_service import add_months, process_trial_reminders


async def _ensure_plan(
    world,  # noqa: F811
    code: str,
    name: str,
    price: int,
    max_students: int,
    max_campuses: int,
    modules: list[str],
) -> uuid.UUID:
    async with world.db() as db:
        p = await db.scalar(select(Plan).where(Plan.code == code))
        if p is None:
            p = Plan(
                code=code,
                name=name,
                monthly_price_paisa=price,
                max_students=max_students,
                max_campuses=max_campuses,
                included_modules=modules,
                is_active=True,
            )
            db.add(p)
            await db.commit()
            await db.refresh(p)
        else:
            p.included_modules = modules
            p.is_active = True
            p.max_students = max_students
            p.max_campuses = max_campuses
            p.monthly_price_paisa = price
            await db.commit()
        return p.id


def test_add_months_month_end_and_leap_year() -> None:
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)
    assert add_months(date(2028, 2, 29), 12) == date(2029, 2, 28)
    assert add_months(date(2027, 1, 15), 3) == date(2027, 4, 15)


async def test_subscription_lifecycle_end_to_end(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    trial_end = today + timedelta(days=11)

    run_tag = uuid.uuid4().hex[:8]
    pro_code = f"pro-{run_tag}"
    prem_code = f"prem-{run_tag}"
    await _ensure_plan(
        world, pro_code, "Professional", 1000000, 50, 1,
        ["core", "rbac", "attendance", "billing", "exams", "library"],
    )
    await _ensure_plan(
        world, prem_code, "Premium", 2000000, 500, 5,
        ["core", "rbac", "attendance", "billing", "exams", "library", "transport"],
    )

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=1), ends=today + timedelta(days=30))
        s2 = await make_school(world, op, starts=today - timedelta(days=1), ends=today + timedelta(days=30))
        sid1 = uuid.UUID(s1.sid)
        sid2 = uuid.UUID(s2.sid)

        # Put s1 on Professional trial expiring in 11 days.
        async with world.db() as db:
            pro_plan = await db.scalar(select(Plan).where(Plan.code == pro_code))
            sub1 = await db.scalar(select(Subscription).where(Subscription.school_id == sid1))
            assert pro_plan is not None and sub1 is not None
            sub1.plan_id = pro_plan.id
            sub1.status = "trial"
            sub1.trial_ends_on = trial_end
            sub1.current_period_end = None
            sub1_id = sub1.id
            await db.commit()

        async with world.client() as owner1:
            await signed_in(s1, owner1, "owner")
            # Verify school 1 cannot access transport yet (PLAN_MODULE_NOT_INCLUDED).
            ctx = (await owner1.get(f"/schools/{sid1}/context")).json()
            assert "transport" not in ctx["enabled_modules"]
            assert ctx["plan_code"] == pro_code
            tr_resp = await owner1.get(f"/schools/{sid1}/operations/transport/routes")
            assert tr_resp.status_code == 403
            detail = tr_resp.json()["detail"]
            assert isinstance(detail, dict) and detail["code"] == "PLAN_MODULE_NOT_INCLUDED"

            # SUB-14: Owner cannot directly modify subscription on platform API.
            deny = await owner1.post(
                f"/platform/subscriptions/{sub1_id}/change-plan",
                json={"target_plan_code": prem_code, "reason": "Unauthorized self-upgrade"},
            )
            assert deny.status_code == 403

            # SUB-01, SUB-02, SUB-03: Compare & Upgrade Professional trial -> Premium trial with NO invoice.
            comp = await op.get(f"/platform/subscriptions/{sub1_id}/compare?target_plan_code={prem_code}")
            assert comp.status_code == 200
            cdata = comp.json()
            assert cdata["direction"] == "upgrade"
            assert "transport" in cdata["added_modules"]

            upg = await op.post(
                f"/platform/subscriptions/{sub1_id}/change-plan",
                headers={"Idempotency-Key": f"upg-{run_tag}"},
                json={
                    "target_plan_code": prem_code,
                    "effective_mode": "immediate",
                    "keep_current_status": True,
                    "billing_method": "no_invoice",
                    "reason": "Testing premium functionality",
                    "expected_version": 1,
                },
            )
            assert upg.status_code == 200
            udata = upg.json()
            assert udata["plan_code"] == prem_code
            assert udata["subscription_status"] == "trial"
            assert udata["trial_ends_on"] == trial_end.isoformat()

            # Idempotent retry returns same result.
            upg_retry = await op.post(
                f"/platform/subscriptions/{sub1_id}/change-plan",
                headers={"Idempotency-Key": f"upg-{run_tag}"},
                json={
                    "target_plan_code": prem_code,
                    "effective_mode": "immediate",
                    "keep_current_status": True,
                    "billing_method": "no_invoice",
                    "reason": "Testing premium functionality",
                    "expected_version": 1,
                },
            )
            assert upg_retry.status_code == 200

            # SUB-27: Stale version rejected.
            stale = await op.post(
                f"/platform/subscriptions/{sub1_id}/extend-trial",
                json={"extension_days": 7, "reason": "Stale test", "expected_version": 1},
            )
            assert stale.status_code == 409

            # No platform invoice and zero school cashbook entries (SUB-03, SUB-20).
            async with world.db() as db:
                invs = (await db.scalars(select(PlatformInvoice).where(PlatformInvoice.school_id == sid1))).all()
                assert len(invs) == 0
                cb = (await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == sid1))).all()
                assert len(cb) == 0

            # SUB-01: Owner now sees transport module enabled.
            ctx = (await owner1.get(f"/schools/{sid1}/context")).json()
            assert "transport" in ctx["enabled_modules"]

            # SUB-06 & SUB-24: Extend trial (+7d works, earlier date rejected).
            bad_ext = await op.post(
                f"/platform/subscriptions/{sub1_id}/extend-trial",
                json={"new_trial_ends_on": (today + timedelta(days=1)).isoformat(), "reason": "Earlier date"},
            )
            assert bad_ext.status_code == 422

            ext = await op.post(
                f"/platform/subscriptions/{sub1_id}/extend-trial",
                headers={"Idempotency-Key": f"ext-{run_tag}"},
                json={"extension_days": 7, "reason": "Additional testing"},
            )
            assert ext.status_code == 200
            assert ext.json()["trial_ends_on"] == (trial_end + timedelta(days=7)).isoformat()

            # SUB-07: Downgrade Premium -> Professional works when within limits.
            dwn = await op.post(
                f"/platform/subscriptions/{sub1_id}/change-plan",
                json={
                    "target_plan_code": pro_code,
                    "effective_mode": "immediate",
                    "keep_current_status": True,
                    "billing_method": "no_invoice",
                    "reason": "Testing downgrade",
                },
            )
            assert dwn.status_code == 200
            assert dwn.json()["plan_code"] == pro_code

            # SUB-04, SUB-05, SUB-26: Activate subscription & concurrent duplicate attempts.
            r_a, r_b = await asyncio.gather(
                op.post(
                    f"/platform/subscriptions/{sub1_id}/activate",
                    headers={"Idempotency-Key": f"act-a-{run_tag}"},
                    json={"billing_cycle": "monthly", "generate_invoice": True, "reason": "Go live"},
                ),
                op.post(
                    f"/platform/subscriptions/{sub1_id}/activate",
                    headers={"Idempotency-Key": f"act-b-{run_tag}"},
                    json={"billing_cycle": "monthly", "generate_invoice": True, "reason": "Double click"},
                ),
            )
            assert sorted([r_a.status_code, r_b.status_code]) == [200, 409]

            async with world.db() as db:
                invs = (await db.scalars(select(PlatformInvoice).where(PlatformInvoice.school_id == sid1))).all()
                assert len(invs) == 1
                inv_id = invs[0].id
                inv_amt = invs[0].amount_paisa

            # SUB-39, SUB-40, SUB-41: Partial SaaS payment & idempotency.
            pay1 = await op.post(
                "/platform/payments",
                headers={"Idempotency-Key": f"spay-{run_tag}"},
                json={"invoice_id": str(inv_id), "amount_paisa": inv_amt // 2, "payment_method": "bank_transfer"},
            )
            assert pay1.status_code == 201
            invs_list = (await op.get(f"/platform/invoices?school_id={sid1}")).json()
            assert invs_list[0]["status"] == "partially_paid"
            assert invs_list[0]["outstanding_paisa"] == inv_amt - (inv_amt // 2)

            pay1_dup = await op.post(
                "/platform/payments",
                headers={"Idempotency-Key": f"spay-{run_tag}"},
                json={"invoice_id": str(inv_id), "amount_paisa": inv_amt // 2, "payment_method": "bank_transfer"},
            )
            assert pay1_dup.status_code == 201
            assert pay1_dup.json()["payment_reference"] == pay1.json()["payment_reference"]

            # SUB-10 & SUB-11: Suspend & Resume without new invoice.
            susp = await op.post(
                f"/platform/subscriptions/{sub1_id}/suspend",
                json={"reason_category": "administrative_review", "reason": "Audit hold"},
            )
            assert susp.status_code == 200
            assert susp.json()["subscription_status"] == "suspended"

            resm = await op.post(
                f"/platform/subscriptions/{sub1_id}/resume",
                json={"reason": "Hold cleared"},
            )
            assert resm.status_code == 200
            assert resm.json()["subscription_status"] == "active"

            # SUB-12, SUB-30, SUB-31, SUB-32: Owner upgrade request workflow.
            req_r = await owner1.post(
                f"/schools/{sid1}/subscription/requests",
                json={"requested_plan_code": prem_code, "reason": "Need transport module"},
            )
            assert req_r.status_code == 201
            req_id = req_r.json()["id"]

            dup_req = await owner1.post(
                f"/schools/{sid1}/subscription/requests",
                json={"requested_plan_code": prem_code, "reason": "Duplicate"},
            )
            assert dup_req.status_code == 409

            # SUB-29: Owner cannot read another school's subscription.
            cross = await owner1.get(f"/schools/{sid2}/subscription")
            assert cross.status_code == 403

            app_req = await op.post(
                f"/platform/subscription-requests/{req_id}/approve",
                json={"admin_notes": "Approved for premium"},
            )
            assert app_req.status_code == 200
            assert app_req.json()["status"] == "approved"

            apply_req = await op.post(
                f"/platform/subscription-requests/{req_id}/apply",
                json={"effective_mode": "immediate", "billing_method": "no_invoice", "keep_current_status": True},
            )
            assert apply_req.status_code == 200
            assert apply_req.json()["status"] == "applied"

            # SUB-19: Permanent history recorded.
            hist = (await op.get(f"/platform/subscription-history?school_id={sid1}")).json()
            assert hist["total"] >= 5

            # SUB-42: Trial reminders deduplication.
            async with world.db() as db:
                sub2 = await db.scalar(select(Subscription).where(Subscription.school_id == sid2))
                assert sub2 is not None
                sub2.status = "trial"
                sub2.trial_ends_on = today + timedelta(days=7)
                await db.commit()

            async with world.db() as db:
                async with db.begin():
                    r1 = await process_trial_reminders(db, today=today)
            async with world.db() as db:
                async with db.begin():
                    r2 = await process_trial_reminders(db, today=today)
            assert r1["sent"] >= 1
            assert r2["sent"] == 0

            # SUB-46 & SUB-47: Plan update creates version without altering historical invoices.
            plans_all = (await op.get("/platform/plans")).json()
            pro_obj = next(p for p in plans_all if p["code"] == pro_code)
            upd_plan = await op.patch(
                f"/platform/plans/{pro_obj['id']}",
                json={"monthly_price_paisa": 1200000, "reason": "Annual price adjustment"},
            )
            assert upd_plan.status_code == 200
            assert upd_plan.json()["version"] == 2
            invs_after = (await op.get(f"/platform/invoices?school_id={sid1}")).json()
            assert invs_after[0]["amount_paisa"] == inv_amt

            # SUB-45: Cancel preserves school & history.
            canc = await op.post(
                f"/platform/subscriptions/{sub1_id}/cancel",
                json={"reason": "School closed", "effective_mode": "immediate"},
            )
            assert canc.status_code == 200
            assert canc.json()["subscription_status"] == "cancelled"


async def test_grace_period_scheduled_options_and_obsolescence(world) -> None:  # noqa: F811
    """Verify global grace_period_days enforcement, scheduled options, and obsolete cancellation."""
    from app.modules.platform.models import ScheduledSubscriptionChange
    from app.modules.platform.subscription_service import process_scheduled_changes

    world.app.state.settings.mfa_enforced = False
    today = date.today()
    run_tag = uuid.uuid4().hex[:8]
    pro_code = f"gpro-{run_tag}"
    prem_code = f"gprem-{run_tag}"
    await _ensure_plan(
        world, pro_code, "Grace Pro", 1000000, 100, 2,
        ["core", "rbac", "attendance", "billing", "exams", "library"],
    )
    await _ensure_plan(
        world, prem_code, "Grace Prem", 2000000, 500, 5,
        ["core", "rbac", "attendance", "billing", "exams", "library", "transport"],
    )

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=30))
        sid1 = uuid.UUID(s1.sid)
        async with world.db() as db:
            pro_plan = await db.scalar(select(Plan).where(Plan.code == pro_code))
            sub1 = await db.scalar(select(Subscription).where(Subscription.school_id == sid1))
            assert pro_plan is not None and sub1 is not None
            sub1.plan_id = pro_plan.id
            sub1.status = "trial"
            # Expired 2 days ago
            sub1.trial_ends_on = today - timedelta(days=2)
            sub1.grace_period_ends_on = None
            sub1_id = sub1.id
            await db.commit()

        # Enable expiry policy with 5-day global grace period -> still allowed!
        pol = await op.put(
            "/platform/settings/expiry-policy",
            json={"enforce_expiry": True, "grace_period_days": 5},
        )
        assert pol.status_code == 200

        async with world.client() as owner1:
            await signed_in(s1, owner1, "owner")
            ctx = (await owner1.get(f"/schools/{sid1}/context")).json()
            assert ctx["expiry_enforced"] is True
            assert ctx["grace_period_ends_on"] == (today + timedelta(days=3)).isoformat()
            assert "library" in ctx["enabled_modules"]

            # Shrink grace period to 1 day -> now past grace period, TRIAL_EXPIRED enforced!
            pol2 = await op.put(
                "/platform/settings/expiry-policy",
                json={"enforce_expiry": True, "grace_period_days": 1},
            )
            assert pol2.status_code == 200
            lib_resp = await owner1.get(f"/schools/{sid1}/operations/library/dashboard")
            assert lib_resp.status_code == 403
            assert lib_resp.json()["detail"]["code"] == "TRIAL_EXPIRED"

        # Restore default non-blocking expiry policy so other tests aren't affected.
        await op.put(
            "/platform/settings/expiry-policy",
            json={"enforce_expiry": False, "grace_period_days": 0},
        )

        # Schedule a plan change with full_invoice + switch to active.
        sch = await op.post(
            f"/platform/subscriptions/{sub1_id}/change-plan",
            json={
                "target_plan_code": prem_code,
                "effective_mode": "period_end",
                "effective_date": today.isoformat(),
                "keep_current_status": False,
                "target_status": "active",
                "billing_method": "full_invoice",
                "reason": "Scheduled upgrade with invoice",
            },
        )
        assert sch.status_code == 200

        async with world.db() as db:
            async with db.begin():
                stats = await process_scheduled_changes(db, today=today)
        assert stats["applied"] >= 1

        async with world.db() as db:
            sub1 = await db.get(Subscription, sub1_id)
            assert sub1 is not None and sub1.status == "active"
            invs = (await db.scalars(select(PlatformInvoice).where(PlatformInvoice.school_id == sid1))).all()
            assert len(invs) == 1

            assert invs[0].period_start == today
            assert invs[0].period_end > today

        # Schedule a cancellation, then renew -> scheduled cancel must be cancelled as superseded.
        sc_canc = await op.post(
            f"/platform/subscriptions/{sub1_id}/cancel",
            json={
                "reason": "Pending period-end cancel",
                "effective_mode": "period_end",
                "effective_date": today.isoformat(),
            },
        )
        assert sc_canc.status_code == 200
        ren = await op.post(
            f"/platform/subscriptions/{sub1_id}/renew",
            json={"billing_cycle": "monthly", "generate_invoice": True, "reason": "Customer renewed"},
        )
        assert ren.status_code == 200
        async with world.db() as db:
            async with db.begin():
                await process_scheduled_changes(db, today=today)
        async with world.db() as db:
            sub1 = await db.get(Subscription, sub1_id)
            assert sub1 is not None and sub1.status == "active"
            canc_rows = (
                await db.scalars(
                    select(ScheduledSubscriptionChange).where(
                        ScheduledSubscriptionChange.subscription_id == sub1_id,
                        ScheduledSubscriptionChange.reason == "Pending period-end cancel",
                    )
                )
            ).all()
            assert canc_rows and canc_rows[0].status == "cancelled"

        # Create another scheduled change, then bump sub version -> must cancel as obsolete.
        sch2 = await op.post(
            f"/platform/subscriptions/{sub1_id}/change-plan",
            json={
                "target_plan_code": pro_code,
                "effective_mode": "period_end",
                "effective_date": today.isoformat(),
                "keep_current_status": True,
                "billing_method": "no_invoice",
                "reason": "Soon obsolete downgrade",
            },
        )
        assert sch2.status_code == 200
        async with world.db() as db:
            sub1 = await db.get(Subscription, sub1_id)
            assert sub1 is not None
            sub1.version += 1
            await db.commit()

        async with world.db() as db:
            async with db.begin():
                stats2 = await process_scheduled_changes(db, today=today)
        assert stats2["cancelled"] >= 1
        async with world.db() as db:
            sc_rows = (
                await db.scalars(
                    select(ScheduledSubscriptionChange).where(
                        ScheduledSubscriptionChange.subscription_id == sub1_id,
                        ScheduledSubscriptionChange.reason == "Soon obsolete downgrade",
                    )
                )
            ).all()
            assert sc_rows and sc_rows[0].status == "cancelled"


async def test_scheduled_change_retry_isolated_from_other_school(world, monkeypatch) -> None:  # noqa: F811
    from app.modules.platform import subscription_service as service
    from app.modules.platform.models import ScheduledSubscriptionChange

    world.app.state.settings.mfa_enforced = False
    today = date.today()
    code = f"retry-{uuid.uuid4().hex[:8]}"
    target = await _ensure_plan(world, code, "Retry plan", 2000000, 500, 5, ["core", "rbac"])
    originals = {}
    async with world.operator() as op:
        for _ in range(2):
            school = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=30))
            async with world.db() as db:
                sub = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(school.sid)))
                originals[sub.id] = sub.plan_id
                db.add(ScheduledSubscriptionChange(
                    subscription_id=sub.id, school_id=sub.school_id, change_type="upgrade",
                    target_plan_id=target, effective_date=today, billing_method="full_invoice",
                    reason="Test scheduled retry", expected_subscription_version=sub.version,
                ))
                await db.commit()

    record = service._record_change
    failed = []

    async def fail_first(db, **kwargs):
        if kwargs["subscription_id"] in originals and not failed:
            failed.append(kwargs["subscription_id"])
            raise RuntimeError("Simulated history failure")
        await record(db, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(service, "_record_change", fail_first)
        async with world.db() as db, db.begin():
            stats = await service.process_scheduled_changes(db, today=today)
            assert stats["retried"] >= 1 and stats["applied"] >= 1

    async with world.db() as db, db.begin():
        for sid, original in originals.items():
            change = await db.scalar(select(ScheduledSubscriptionChange).where(
                ScheduledSubscriptionChange.subscription_id == sid
            ))
            sub = await db.get(Subscription, sid)
            invoices = (await db.scalars(select(PlatformInvoice).where(PlatformInvoice.subscription_id == sid))).all()
            assert change.attempts == 1
            if sid == failed[0]:
                assert sub.plan_id == original and not invoices
                assert change.status == "pending" and change.next_attempt_at is not None
                assert change.last_error == "Simulated history failure"
                change.next_attempt_at = None  # Make the retry due without sleeping.
            else:
                assert change.status == "applied" and sub.plan_id == target and len(invoices) == 1

    async with world.db() as db, db.begin():
        await service.process_scheduled_changes(db, today=today)
    async with world.db() as db:
        change = await db.scalar(select(ScheduledSubscriptionChange).where(
            ScheduledSubscriptionChange.subscription_id == failed[0]
        ))
        assert change.status == "applied" and change.attempts == 2
        assert change.last_error is None and change.next_attempt_at is None
        invoices = (await db.scalars(select(PlatformInvoice).where(PlatformInvoice.subscription_id == failed[0]))).all()
        assert len(invoices) == 1
