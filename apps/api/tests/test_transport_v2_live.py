"""Transport v2 live regression tests (Phase 1 & Phase 2: TR-01..TR-34)."""

import asyncio
import uuid
from datetime import date, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.finance.models import CashbookEntry, FeeRule
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.models import NotificationDelivery
from app.modules.operations.models import TransportRider
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, User


async def _enable_transport(world, sid: uuid.UUID) -> None:  # noqa: F811
    async with world.db() as db:
        sub = await db.scalar(select(Subscription).where(Subscription.school_id == sid))
        assert sub is not None
        plan = await db.get(Plan, sub.plan_id)
        assert plan is not None
        new_plan = Plan(
            code=f"trn-{uuid.uuid4().hex[:8]}",
            name="With Transport",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=list(set([*plan.included_modules, "transport"])),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(new_plan)
        await db.flush()
        sub.plan_id = new_plan.id
        await db.commit()


async def test_transport_v2_phase1_and_phase2_full_flow(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))
        s2 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))

    sid1 = uuid.UUID(s1.sid)
    sid2 = uuid.UUID(s2.sid)
    await _enable_transport(world, sid1)
    # s2 intentionally does NOT have the transport module enabled!

    from app.modules.auth.service import get_identity_adapter

    async with world.db() as db:
        campus_b = Campus(school_id=sid1, code="TR-B", name="Campus B")
        db.add(campus_b)
        await db.flush()
        campus_a_id = await db.scalar(
            select(Campus.id).where(Campus.school_id == sid1, Campus.id != campus_b.id).limit(1)
        )
        assert campus_a_id is not None

        sec = await db.get(Section, uuid.UUID(s1.ids["a"]))
        assert sec is not None
        stu1 = Student(school_id=sid1, full_name="Hamza Iqbal", admission_no="GV-003", status="active")
        stu2 = Student(school_id=sid1, full_name="Ali Ahmed", admission_no="GV-004", status="active")
        stu3 = Student(school_id=sid1, full_name="Sara Khan", admission_no="GV-005", status="active")
        stu4 = Student(school_id=sid1, full_name="Bilal Raza", admission_no="GV-006", status="active")
        stu_s2 = Student(school_id=sid2, full_name="Other Kid", admission_no="OT-001", status="active")
        db.add_all([stu1, stu2, stu3, stu4, stu_s2])
        await db.flush()

        for idx, st in enumerate((stu1, stu2, stu3, stu4), start=1):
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

        # Transport fee rule
        fee_rule = FeeRule(
            school_id=sid1,
            name="Bus Fee",
            category="transport",
            amount_paisa=350_000,
            billing_frequency="monthly",
            effective_from=today - timedelta(days=20),
        )
        db.add(fee_rule)

        # Guardian linked to stu1 only (verified, alerts on)
        g_email = f"parent-{uuid.uuid4().hex[:6]}@school.test"
        g_user = User(
            email=g_email,
            full_name="Parent Hamza",
            password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
            account_state="active",
        )
        db.add(g_user)
        await db.flush()
        db.add(Membership(school_id=sid1, user_id=g_user.id, context_type="guardian", status="active"))
        guardian1 = Guardian(
            school_id=sid1,
            user_id=g_user.id,
            full_name="Parent Hamza",
            phone="+923001112233",
            email=g_email,
        )
        db.add(guardian1)
        await db.flush()
        db.add(
            StudentGuardianLink(
                school_id=sid1,
                guardian_id=guardian1.id,
                student_id=stu1.id,
                relationship_type="Father",
                verification_status="verified",
                can_receive_alerts=True,
            )
        )

        # Campus-B scoped staff with students.manage
        cb_email = f"cbstaff-{uuid.uuid4().hex[:6]}@school.test"
        u_cb = User(
            email=cb_email,
            full_name="Campus B Office",
            password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
            account_state="active",
        )
        db.add(u_cb)
        await db.flush()
        m_cb = Membership(school_id=sid1, user_id=u_cb.id, context_type="staff", status="active")
        db.add(m_cb)
        await db.flush()
        rec_role = await db.scalar(select(Role).where(Role.school_id == sid1, Role.code == "receptionist"))
        assert rec_role is not None
        db.add(RoleGrant(school_id=sid1, membership_id=m_cb.id, role_id=rec_role.id, campus_id=campus_b.id))
        await db.commit()

    b1 = f"/schools/{sid1}/operations/transport"
    b2 = f"/schools/{sid2}/operations/transport"

    async with (
        world.client() as owner,
        world.client() as owner2,
        world.client() as teacher,
        world.client() as parent,
        world.client() as camp_b_staff,
    ):
        await signed_in(s1, owner, "owner")
        await signed_in(s2, owner2, "owner")
        await signed_in(s1, teacher, "t1")
        for c, em, ctx in ((parent, g_email, "guardian"), (camp_b_staff, cb_email, "staff")):
            r = await c.post("/sessions", json={"identifier": em, "password": "Pass12345!"})
            assert r.status_code == 200, r.text
            assert (await c.post("/sessions/context", json={"school_id": s1.sid, "context_type": ctx})).status_code == 200

        # TR-28: Entitlement check — school 2 without transport gets 403
        assert (await owner2.get(f"{b2}/routes")).status_code == 403

        # TR-25: Teacher cannot create routes or assign students
        assert (
            await teacher.post(f"{b1}/routes", json={"route_name": "Bad", "vehicle_no": "X-1", "driver_name": "D"})
        ).status_code == 403

        # TR-30: Fee rules lookup & link without modifying cashbook
        fee_rules = (await owner.get(f"{b1}/fee-rules")).json()
        assert any(fr["id"] == str(fee_rule.id) for fr in fee_rules)

        # TR-01: Create route 1 (North Gulberg, capacity 2, linked fee rule) & route 2 (Model Town, capacity 1)
        r1 = await owner.post(
            f"{b1}/routes",
            json={
                "route_name": "North Gulberg",
                "vehicle_no": "LEA-402",
                "driver_name": "Tariq Mehmood",
                "campus_id": str(campus_a_id),
                "seating_capacity": 2,
                "fee_rule_id": str(fee_rule.id),
            },
        )
        assert r1.status_code == 200, r1.text
        r1_id = r1.json()["id"]
        assert r1.json()["fee_rule_name"] == "Bus Fee"

        # Duplicate active route name or vehicle rejected (409)
        assert (
            await owner.post(
                f"{b1}/routes",
                json={"route_name": "North Gulberg", "vehicle_no": "LEA-999", "driver_name": "Other"},
            )
        ).status_code == 409
        assert (
            await owner.post(
                f"{b1}/routes",
                json={"route_name": "Other Route", "vehicle_no": "LEA-402", "driver_name": "Other"},
            )
        ).status_code == 409

        # TR-29: Route without capacity continues working
        r2 = await owner.post(
            f"{b1}/routes",
            json={
                "route_name": "Model Town",
                "vehicle_no": "LEB-101",
                "driver_name": "Rashid Ali",
                "campus_id": str(campus_a_id),
                "seating_capacity": 1,
            },
        )
        assert r2.status_code == 200
        r2_id = r2.json()["id"]

        r_nocap = await owner.post(
            f"{b1}/routes",
            json={"route_name": "Garden Town", "vehicle_no": "LEC-505", "driver_name": "Usman"},
        )
        assert r_nocap.status_code == 200
        assert r_nocap.json()["seating_capacity"] is None

        # TR-03..TR-05: Assign stu1 & stu2 to r1, verify counts & rider list
        a1 = await owner.post(
            f"{b1}/riders",
            json={"route_id": r1_id, "student_id": str(stu1.id), "stop_name": "Main Market", "starts_on": str(today)},
        )
        assert a1.status_code == 200, a1.text
        rider1_id = a1.json()["id"]
        a2 = await owner.post(
            f"{b1}/riders",
            json={"route_id": r1_id, "student_id": str(stu2.id), "stop_name": "Liberty", "starts_on": str(today)},
        )
        assert a2.status_code == 200, a2.text
        rider2_id = a2.json()["id"]

        routes_now = {r["id"]: r for r in (await owner.get(f"{b1}/routes")).json()}
        assert routes_now[r1_id]["active_riders_count"] == 2
        assert routes_now[r1_id]["distinct_stops_count"] == 2
        assert routes_now[r1_id]["available_seats"] == 0

        riders_r1 = (await owner.get(f"{b1}/routes/{r1_id}/riders")).json()
        assert len(riders_r1) == 2
        assert len((await owner.get(f"{b1}/routes/{r1_id}/riders?stop=Liberty")).json()) == 1

        # TR-06..TR-07: Duplicate active assignment rejected with helpful transfer message
        dup = await owner.post(
            f"{b1}/riders",
            json={"route_id": r2_id, "student_id": str(stu1.id), "stop_name": "Stop X", "starts_on": str(today)},
        )
        assert dup.status_code == 409
        assert "Transfer Student" in dup.json()["detail"]

        # TR-17 & TR-18: Capacity enforcement & concurrent assignment protection
        full_err = await owner.post(
            f"{b1}/riders",
            json={"route_id": r1_id, "student_id": str(stu3.id), "stop_name": "Main Market", "starts_on": str(today)},
        )
        assert full_err.status_code == 409

        # TR-19: Cannot reduce capacity below current occupancy
        assert (await owner.patch(f"{b1}/routes/{r1_id}", json={"seating_capacity": 1})).status_code == 409

        # TR-18: Concurrent race between TWO DIFFERENT students for r2's single seat -> 1 succeeds, 1 gets 409
        res_a, res_b = await asyncio.gather(
            owner.post(f"{b1}/riders", json={"route_id": r2_id, "student_id": str(stu3.id), "stop_name": "Park", "starts_on": str(today)}),
            owner.post(f"{b1}/riders", json={"route_id": r2_id, "student_id": str(stu4.id), "stop_name": "Park", "starts_on": str(today)}),
        )
        assert sorted([res_a.status_code, res_b.status_code]) == [200, 409]
        # Clean up whichever student won r2's seat so stu4 can test scheduled assignments later
        winner_rider_id = res_a.json()["id"] if res_a.status_code == 200 else res_b.json()["id"]
        assert (await owner.post(f"{b1}/riders/{winner_rider_id}/end", json={"reason": "Release seat"})).status_code == 200

        # TR-08: Edit student stop
        ed = await owner.patch(f"{b1}/riders/{rider1_id}/stop", json={"stop_name": "Ghalib Market"})
        assert ed.status_code == 200 and ed.json()["stop_name"] == "Ghalib Market"

        # Future transfer date & future/pre-start removal date rejected (422)
        assert (
            await owner.post(
                f"{b1}/riders/{rider2_id}/transfer",
                json={"destination_route_id": r_nocap.json()["id"], "new_stop_name": "Stop Z", "effective_date": str(today + timedelta(days=5))},
            )
        ).status_code == 422
        assert (
            await owner.post(
                f"{b1}/riders/{rider2_id}/end",
                json={"ends_on": str(today + timedelta(days=5))},
            )
        ).status_code == 422
        assert (
            await owner.post(
                f"{b1}/riders/{rider2_id}/end",
                json={"ends_on": str(today - timedelta(days=5))},
            )
        ).status_code == 422

        # TR-10: Transfer to FULL route r2 (re-fill r2 first) rolls back
        refill_r2 = await owner.post(f"{b1}/riders", json={"route_id": r2_id, "student_id": str(stu3.id), "stop_name": "Park", "starts_on": str(today)})
        assert refill_r2.status_code == 200
        bad_tr = await owner.post(
            f"{b1}/riders/{rider2_id}/transfer",
            json={"destination_route_id": r2_id, "new_stop_name": "Bank Square"},
        )
        assert bad_tr.status_code == 409
        assert any(r["id"] == rider2_id and r["status"] == "active" for r in (await owner.get(f"{b1}/routes/{r1_id}/riders")).json())

        # TR-09 & TR-12: Successful transfer to r_nocap preserves history
        good_tr = await owner.post(
            f"{b1}/riders/{rider2_id}/transfer",
            json={"destination_route_id": r_nocap.json()["id"], "new_stop_name": "Barkat Market", "reason": "Moved"},
        )
        assert good_tr.status_code == 200, good_tr.text
        hist = (await owner.get(f"{b1}/routes/{r1_id}/riders?include_history=true")).json()
        old_r2_row = next(r for r in hist if r["id"] == rider2_id)
        assert old_r2_row["status"] == "ended"
        assert old_r2_row["transferred_to_route_name"] == "Garden Town"

        # TR-14..TR-16: Route deactivation blocked when occupied; empty route deactivated & reactivated
        assert (await owner.patch(f"{b1}/routes/{r1_id}/status", json={"status": "inactive"})).status_code == 409
        r_empty = (await owner.post(f"{b1}/routes", json={"route_name": "Empty Route", "vehicle_no": "ZZ-1", "driver_name": "Bob"})).json()
        assert (await owner.patch(f"{b1}/routes/{r_empty['id']}/status", json={"status": "inactive"})).status_code == 200
        assert (await owner.post(f"{b1}/riders", json={"route_id": r_empty["id"], "student_id": str(stu2.id), "stop_name": "Stop A", "starts_on": str(today)})).status_code == 409
        assert (await owner.patch(f"{b1}/routes/{r_empty['id']}/status", json={"status": "active"})).status_code == 200

        # TR-11 & TR-13: Remove rider, repeated removal 409, reassign allowed
        rm = await owner.post(f"{b1}/riders/{good_tr.json()['id']}/end", json={"reason": "Left bus"})
        assert rm.status_code == 200 and rm.json()["status"] == "ended"
        assert (await owner.post(f"{b1}/riders/{good_tr.json()['id']}/end")).status_code == 409
        reassign = await owner.post(f"{b1}/riders", json={"route_id": r1_id, "student_id": str(stu2.id), "stop_name": "Liberty", "starts_on": str(today)})
        assert reassign.status_code == 200

        # Scheduled (future starts_on) rider is counted separately from current active passengers
        sched = await owner.post(
            f"{b1}/riders",
            json={"route_id": r_nocap.json()["id"], "student_id": str(stu4.id), "stop_name": "Canal", "starts_on": str(today + timedelta(days=3))},
        )
        assert sched.status_code == 200 and sched.json()["is_scheduled"] is True
        sched_id = sched.json()["id"]
        routes_check = {r["id"]: r for r in (await owner.get(f"{b1}/routes")).json()}
        assert routes_check[r_nocap.json()["id"]]["scheduled_riders_count"] == 1
        assert routes_check[r_nocap.json()["id"]]["active_riders_count"] == 0
        assert "Canal" in routes_check[r_nocap.json()["id"]]["distinct_stops"]

        # Cancel active (already started) rider with /cancel returns 409; cancel scheduled succeeds & frees seat
        assert (await owner.post(f"{b1}/riders/{rider1_id}/cancel")).status_code == 409
        can_res = await owner.post(f"{b1}/riders/{sched_id}/cancel", json={"reason": "Wrong route"})
        assert can_res.status_code == 200 and can_res.json()["status"] == "ended"
        routes_after_cancel = {r["id"]: r for r in (await owner.get(f"{b1}/routes")).json()}
        assert routes_after_cancel[r_nocap.json()["id"]]["scheduled_riders_count"] == 0
        # Re-create scheduled assignment for remaining campus isolation check
        sched2 = await owner.post(
            f"{b1}/riders",
            json={"route_id": r_nocap.json()["id"], "student_id": str(stu4.id), "stop_name": "Canal", "starts_on": str(today + timedelta(days=3))},
        )
        assert sched2.status_code == 200

        # Staff with students.manage (receptionist) CANNOT create/edit/deactivate routes (requires setup.manage)
        assert (
            await camp_b_staff.post(
                f"{b1}/routes",
                json={"route_name": "Unauth Route", "vehicle_no": "UN-1", "driver_name": "D"},
            )
        ).status_code == 403
        assert (
            await camp_b_staff.patch(f"{b1}/routes/{r_nocap.json()['id']}", json={"driver_name": "Hacker"})
        ).status_code == 403
        assert (
            await camp_b_staff.patch(f"{b1}/routes/{r_nocap.json()['id']}/status", json={"status": "inactive"})
        ).status_code == 403

        # Campus-B staff cannot assign or see Campus-A student on a SHARED route (campus_id=None)
        assert (
            await camp_b_staff.post(
                f"{b1}/riders",
                json={"route_id": r_nocap.json()["id"], "student_id": str(stu4.id), "stop_name": "X2", "starts_on": str(today)},
            )
        ).status_code == 403
        assert (await camp_b_staff.get(f"{b1}/routes/{r_nocap.json()['id']}/riders")).json() == []

        # A shared route reserves seats across campuses without sharing pickup locations.
        shared_id = r_nocap.json()["id"]
        shared = await owner.patch(f"{b1}/routes/{shared_id}", json={"seating_capacity": 2})
        assert shared.status_code == 200
        assert shared.json()["distinct_stops"] == ["Canal"]
        scoped = {r["id"]: r for r in (await camp_b_staff.get(f"{b1}/routes")).json()}[shared_id]
        assert scoped["distinct_stops"] == []
        assert scoped["available_seats"] == 1

        # TR-22 & TR-23: Delay alert notifies verified guardian of stu1 via outbox & deduplicates retries
        idem_key = f"delay-{uuid.uuid4().hex}"
        d1 = await owner.post(
            f"{b1}/routes/{r1_id}/delay-alert",
            json={"delay_minutes": 20, "message": "Bus delayed 20 minutes", "idempotency_key": idem_key},
        )
        assert d1.status_code == 200, d1.text
        assert d1.json()["recipient_guardian_count"] == 1
        assert d1.json()["delivery_status"] == "delivered"
        # Earlier alert sent on r_nocap before stu1 was ever on it must NOT leak to stu1's guardian
        await owner.post(
            f"{b1}/routes/{r_nocap.json()['id']}/delay-alert",
            json={"delay_minutes": 10, "message": "Old alert on another route"},
        )
        d2 = await owner.post(
            f"{b1}/routes/{r1_id}/delay-alert",
            json={"delay_minutes": 20, "message": "Bus delayed 20 minutes", "idempotency_key": idem_key},
        )
        assert d2.status_code == 200 and d2.json()["id"] == d1.json()["id"]

        async with world.db() as db:
            nd_cnt = len(list(await db.scalars(select(NotificationDelivery).where(NotificationDelivery.school_id == sid1))))
            assert nd_cnt == 1
            # TR-30: No cashbook entry created by transport operations!
            cb_cnt = len(list(await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == sid1))))
            assert cb_cnt == 0

        # TR-20 & TR-21: Guardian portal shows ONLY alerts addressed to THIS guardian & child
        gt = await parent.get(f"{b1}/family/children/{stu1.id}")
        assert gt.status_code == 200
        assert gt.json()["route_name"] == "North Gulberg"
        assert gt.json()["stop_name"] == "Ghalib Market"
        assert len(gt.json()["recent_delay_alerts"]) == 1
        assert gt.json()["recent_delay_alerts"][0]["message"] == "Bus delayed 20 minutes"
        assert (await parent.get(f"{b1}/family/children/{stu2.id}")).status_code == 403
        # Guardian cannot access full passenger list
        assert (await parent.get(f"{b1}/routes/{r1_id}/riders")).status_code == 403

        # TR-24: Printable passenger list sorted by stop without guardian PII
        pr = await owner.get(f"{b1}/routes/{r1_id}/print")
        assert pr.status_code == 200
        assert pr.json()["total_students"] == 2
        assert "guardian" not in str(pr.json()).lower()

        # TR-26 & TR-27: Cross-school & campus isolation
        assert (await owner.get(f"{b2}/routes/{r1_id}/riders")).status_code in (403, 404)
        assert (await camp_b_staff.get(f"{b1}/routes/{r1_id}/riders")).status_code == 403

        # A cancelled future booking must not block an earlier replacement, even with a custom reason.
        assert (await owner.post(
            f"{b1}/riders/{sched2.json()['id']}/cancel", json={"reason": "Changed plans"}
        )).status_code == 200
        # Use a new student so the concurrent seat test above cannot affect their history.
        async with world.db() as db:
            child = Student(school_id=sid1, full_name="Test Rider", admission_no="TR-035", status="active")
            db.add(child)
            await db.flush()
            child_id = str(child.id)
            await db.commit()

        booking = {"route_id": shared_id, "student_id": child_id, "stop_name": "Old Town"}
        original = await owner.post(f"{b1}/riders", json={**booking, "starts_on": str(today - timedelta(days=18))})
        assert original.status_code == 200
        replacement = await owner.post(f"{b1}/riders", json={
            **booking, "student_id": str(stu4.id), "starts_on": str(today), "stop_name": "Canal"
        })
        assert replacement.status_code == 200
        scoped = {r["id"]: r for r in (await camp_b_staff.get(f"{b1}/routes")).json()}[shared_id]
        assert scoped["distinct_stops"] == [] and scoped["distinct_stops_count"] == 0
        assert scoped["available_seats"] == 0
        assert (await owner.post(f"{b1}/riders/{original.json()['id']}/end", json={
            "ends_on": str(today - timedelta(days=8))
        })).status_code == 200
        for days in (20, 12, 8):
            conflict = await owner.post(f"{b1}/riders", json={**booking, "starts_on": str(today - timedelta(days=days))})
            assert conflict.status_code == 409 and "overlaps" in conflict.json()["detail"]
        valid = await owner.post(f"{b1}/riders", json={**booking, "starts_on": str(today - timedelta(days=7))})
        assert valid.status_code == 200

        # Verify history rows survive
        async with world.db() as db:
            all_r = list(await db.scalars(select(TransportRider).where(TransportRider.school_id == sid1)))
            assert len(all_r) >= 4
