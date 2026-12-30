"""Operations v2 live tests: Library, Inventory, Assets, Supply Requests, Finance, RBAC, and Scenarios A-E."""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.finance.models import CashbookEntry, FinancialAccount
from app.modules.operations.models import StockMovement
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, User
from app.modules.timetable.models import SchoolRoom


async def _enable_modules(world, sid: uuid.UUID, *modules: str) -> None:  # noqa: F811
    async with world.db() as db:
        sub = await db.scalar(select(Subscription).where(Subscription.school_id == sid))
        assert sub is not None
        plan = await db.get(Plan, sub.plan_id)
        assert plan is not None
        new_plan = Plan(
            code=f"ops-{uuid.uuid4().hex[:8]}",
            name="With Ops Modules",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=list(set([*plan.included_modules, *modules])),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(new_plan)
        await db.flush()
        sub.plan_id = new_plan.id
        await db.commit()


async def _create_staff_user(
    world, sid: uuid.UUID, role_code: str, email: str, full_name: str, password: str = "Pass12345!"  # noqa: F811
) -> tuple[uuid.UUID, uuid.UUID]:
    from app.modules.auth.service import get_identity_adapter

    async with world.db() as db:
        u = User(
            email=email,
            full_name=full_name,
            password_hash=get_identity_adapter(world.app.state.settings).hash_password(password),
            account_state="active",
        )
        db.add(u)
        await db.flush()
        m = Membership(school_id=sid, user_id=u.id, context_type="staff", status="active")
        db.add(m)
        await db.flush()
        role = await db.scalar(select(Role).where(Role.school_id == sid, Role.code == role_code))
        assert role is not None
        db.add(RoleGrant(school_id=sid, membership_id=m.id, role_id=role.id))
        sp = StaffProfile(
            school_id=sid,
            membership_id=m.id,
            employee_code=f"EMP-{uuid.uuid4().hex[:5].upper()}",
            full_name=full_name,
            designation=role_code.title(),
            status="active",
        )
        db.add(sp)
        await db.commit()
        return u.id, sp.id


async def test_operations_scenarios_a_b_c_d_e_and_rbac(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))
        s2 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))

    sid1 = uuid.UUID(s1.sid)
    sid2 = uuid.UUID(s2.sid)
    await _enable_modules(world, sid1, "library", "transport", "billing")
    # Note: s2 intentionally does NOT enable "library" to test entitlement separation!

    async with world.db() as db:
        sec1 = await db.get(Section, uuid.UUID(s1.ids["a"]))
        assert sec1 is not None
        stu1 = Student(school_id=sid1, full_name="Sara Ahmed", admission_no="ADM-901", status="active")
        stu2 = Student(school_id=sid2, full_name="Other School Kid", admission_no="ADM-999", status="active")
        db.add_all([stu1, stu2])
        await db.flush()
        db.add(
            Enrolment(
                school_id=sid1, student_id=stu1.id, section_id=sec1.id,
                school_year_id=sec1.school_year_id, roll_no="1",
                starts_on=today - timedelta(days=20), status="active",
            )
        )
        rm_store = SchoolRoom(school_id=sid1, name="Main Store", capacity=40)
        rm_7a = SchoolRoom(school_id=sid1, name="Grade 7-A", capacity=35)
        rm_7b = SchoolRoom(school_id=sid1, name="Grade 7-B", capacity=35)
        rm_s2 = SchoolRoom(school_id=sid2, name="School 2 Store", capacity=40)
        db.add_all([rm_store, rm_7a, rm_7b, rm_s2])
        await db.flush()

        # Funded cash account for Scenario C
        any_uid = await db.scalar(select(Membership.user_id).where(Membership.school_id == sid1).limit(1))
        assert any_uid is not None
        acc_cash = FinancialAccount(
            school_id=sid1, name="Cash in Hand", account_type="cash", is_active=True, created_by_user_id=any_uid
        )
        db.add(acc_cash)
        await db.flush()
        db.add(
            CashbookEntry(
                school_id=sid1,
                financial_account_id=acc_cash.id,
                entry_date=today - timedelta(days=5),
                entry_type="opening_balance",
                category="opening_balance",
                amount_paisa=500000,
                description="Opening cash",
                created_by_user_id=any_uid,
            )
        )
        await db.commit()

    # Create dedicated Librarian & Storekeeper users
    lib1_email = f"lib1-{uuid.uuid4().hex[:6]}@school.test"
    lib2_email = f"lib2-{uuid.uuid4().hex[:6]}@school.test"
    sk_email = f"sk-{uuid.uuid4().hex[:6]}@school.test"
    await _create_staff_user(world, sid1, "librarian", lib1_email, "Librarian One")
    await _create_staff_user(world, sid1, "librarian", lib2_email, "Librarian Two")
    await _create_staff_user(world, sid1, "storekeeper", sk_email, "Storekeeper One")

    base1 = f"/schools/{sid1}/operations"
    base2 = f"/schools/{sid2}/operations"

    async with (
        world.client() as owner1,
        world.client() as owner2,
        world.client() as lib1_c,
        world.client() as lib2_c,
        world.client() as sk_c,
        world.client() as teacher1_c,
    ):
        await signed_in(s1, owner1, "owner")
        await signed_in(s2, owner2, "owner")
        await signed_in(s1, teacher1_c, "t1")

        for client, em in ((lib1_c, lib1_email), (lib2_c, lib2_email), (sk_c, sk_email)):
            r = await client.post("/sessions", json={"identifier": em, "password": "Pass12345!"})
            assert r.status_code == 200, r.text
            assert (await client.post("/sessions/context", json={"school_id": s1.sid, "context_type": "staff"})).status_code == 200

        # --- SCENARIO A: Library ---
        title_res = await owner1.post(
            f"{base1}/library/titles",
            json={"title": "Mathematics Grade 7", "author": "Dr. Tariq", "isbn": "978-0-12345-678-9"},
        )
        assert title_res.status_code == 200, title_res.text
        title_id = title_res.json()["id"]

        copies_res = await owner1.post(
            f"{base1}/library/copies/bulk",
            json={"title_id": title_id, "quantity": 5, "room_id": str(rm_store.id)},
        )
        assert copies_res.status_code == 200, copies_res.text
        copies = copies_res.json()
        assert len(copies) == 5

        # Duplicate barcode -> 409 (not 500!)
        dup_bc = await lib1_c.post(
            f"{base1}/library/copies",
            json={"title_id": title_id, "barcode": copies[0]["barcode"]},
        )
        assert dup_bc.status_code == 409

        # Cross-school borrower rejected (404)
        assert (
            await lib1_c.post(
                f"{base1}/library/loans",
                json={"copy_id": copies[0]["id"], "borrower_type": "student", "borrower_id": str(stu2.id)},
            )
        ).status_code == 404

        # Concurrent double issuance: one 200, one 409
        iss_a, iss_b = await asyncio.gather(
            lib1_c.post(
                f"{base1}/library/loans",
                json={"copy_id": copies[0]["id"], "borrower_type": "student", "borrower_id": str(stu1.id)},
            ),
            lib2_c.post(
                f"{base1}/library/loans",
                json={"copy_id": copies[0]["id"], "borrower_type": "student", "borrower_id": str(stu1.id)},
            ),
        )
        assert sorted([iss_a.status_code, iss_b.status_code]) == [200, 409]
        dash_a1 = (await lib2_c.get(f"{base1}/library/dashboard")).json()
        assert dash_a1["available_copies"] == 4 and dash_a1["issued_copies"] == 1

        # Second librarian fetches active loans after refresh and returns the book
        active_loans = (await lib2_c.get(f"{base1}/library/loans", params={"status": "active"})).json()
        assert len(active_loans) == 1
        loan_id = active_loans[0]["id"]
        assert (
            await lib2_c.post(
                f"{base1}/library/loans/{loan_id}/return",
                json={"return_condition": "good", "remarks": "Clean"},
            )
        ).status_code == 200
        # Duplicate return blocked (409)
        assert (
            await lib2_c.post(f"{base1}/library/loans/{loan_id}/return", json={"return_condition": "good"})
        ).status_code == 409
        dash_a2 = (await lib2_c.get(f"{base1}/library/dashboard")).json()
        assert dash_a2["available_copies"] == 5 and dash_a2["issued_copies"] == 0
        # History preserved
        hist_loans = (await lib2_c.get(f"{base1}/library/loans", params={"status": "all"})).json()
        assert len(hist_loans) == 1 and hist_loans[0]["status"] == "returned"

        # Librarian cannot modify finance/inventory
        assert (await lib1_c.get(f"{base1}/stock/items")).status_code == 403

        # --- SCENARIO B: Inventory ---
        item_res = await sk_c.post(
            f"{base1}/stock/items",
            json={
                "category": "stationery",
                "name": "Whiteboard Markers",
                "unit": "pieces",
                "min_stock_level": 20,
                "room_id": str(rm_store.id),
                "initial_quantity": 100,
            },
        )
        assert item_res.status_code == 200, item_res.text
        marker_id = item_res.json()["id"]

        # Same-room transfer rejected (422), insufficient stock rejected (409)
        assert (
            await sk_c.post(
                f"{base1}/stock/transfers",
                json={"item_id": marker_id, "from_room_id": str(rm_store.id), "to_room_id": str(rm_store.id), "quantity": 5, "reason": "Same"},
            )
        ).status_code == 422
        assert (
            await sk_c.post(
                f"{base1}/stock/transfers",
                json={"item_id": marker_id, "from_room_id": str(rm_store.id), "to_room_id": str(rm_7a.id), "quantity": 999, "reason": "Too many"},
            )
        ).status_code == 409

        # Transfer 20 to Grade 7-A
        assert (
            await sk_c.post(
                f"{base1}/stock/transfers",
                json={"item_id": marker_id, "from_room_id": str(rm_store.id), "to_room_id": str(rm_7a.id), "quantity": 20, "reason": "Class supply"},
            )
        ).status_code == 200

        # Consume 5 in Grade 7-A
        assert (
            await sk_c.post(
                f"{base1}/stock/out",
                json={"item_id": marker_id, "room_id": str(rm_7a.id), "quantity": 5, "reason_type": "consumption", "notes": "Used in class"},
            )
        ).status_code == 200

        # Receive 50 in Main Store (donated -> no cashbook entry)
        assert (
            await sk_c.post(
                f"{base1}/stock/in",
                json={"item_id": marker_id, "room_id": str(rm_store.id), "quantity": 50, "source_type": "donation", "notes": "Parent donation"},
            )
        ).status_code == 200

        items_list = (await sk_c.get(f"{base1}/stock/items")).json()
        marker = next(i for i in items_list if i["id"] == marker_id)
        assert float(marker["total_quantity"]) == 145.0
        bal_map = {b["room_id"]: float(b["quantity"]) for b in marker["room_balances"]}
        assert bal_map[str(rm_store.id)] == 130.0
        assert bal_map[str(rm_7a.id)] == 15.0

        movs = (await sk_c.get(f"{base1}/stock/movements", params={"item_id": marker_id})).json()
        assert len(movs) == 4  # opening_balance, transfer, consumption, stock_in

        # --- SCENARIO D: Supply Request ---
        req_res = await teacher1_c.post(
            f"{base1}/supply-requests",
            json={
                "department_or_class": "Grade 7-A",
                "required_date": str(today + timedelta(days=1)),
                "purpose": "Board writing",
                "items": [{"item_id": marker_id, "requested_qty": 10}],
            },
        )
        assert req_res.status_code == 200, req_res.text
        req_id = req_res.json()["id"]
        req_item_id = req_res.json()["items"][0]["id"]

        # Storekeeper cannot approve requests (403)
        assert (
            await sk_c.post(f"{base1}/supply-requests/{req_id}/review", json={"decision": "approved", "review_note": "No"})
        ).status_code == 403

        # Owner approves (stock unchanged at 145!)
        assert (
            await owner1.post(f"{base1}/supply-requests/{req_id}/review", json={"decision": "approved", "review_note": "Approved"})
        ).status_code == 200
        assert float((await sk_c.get(f"{base1}/stock/items")).json()[0]["total_quantity"]) == 145.0

        # Storekeeper issues 6 -> partially_issued
        f1 = await sk_c.post(
            f"{base1}/supply-requests/{req_id}/fulfil",
            json={"items": [{"request_item_id": req_item_id, "room_id": str(rm_store.id), "quantity": 6}]},
        )
        assert f1.status_code == 200 and f1.json()["status"] == "partially_issued"

        # Over-issuing 5 (remaining 4) rejected (409)
        assert (
            await sk_c.post(
                f"{base1}/supply-requests/{req_id}/fulfil",
                json={"items": [{"request_item_id": req_item_id, "room_id": str(rm_store.id), "quantity": 5}]},
            )
        ).status_code == 409

        # Issue remaining 4 -> issued
        f2 = await sk_c.post(
            f"{base1}/supply-requests/{req_id}/fulfil",
            json={"items": [{"request_item_id": req_item_id, "room_id": str(rm_store.id), "quantity": 4}]},
        )
        assert f2.status_code == 200 and f2.json()["status"] == "issued"
        assert float(next(i for i in (await sk_c.get(f"{base1}/stock/items")).json() if i["id"] == marker_id)["total_quantity"]) == 135.0

        # --- SCENARIO C: Assets ---
        ast_res = await sk_c.post(
            f"{base1}/assets",
            json={"asset_tag": "PROJ-01", "name": "Epson Projector", "category": "electronics"},
        )
        assert ast_res.status_code == 200, ast_res.text
        ast_id = ast_res.json()["id"]

        # Duplicate asset tag -> 409
        assert (
            await sk_c.post(f"{base1}/assets", json={"asset_tag": "PROJ-01", "name": "Dup"})
        ).status_code == 409

        # Assign to Grade 7-B
        assert (
            await sk_c.patch(
                f"{base1}/assets/{ast_id}/reassign",
                json={"room_id": str(rm_7b.id), "reason": "Classroom setup"},
            )
        ).status_code == 200

        # Report maintenance & mark in_repair
        m_res = await sk_c.post(
            f"{base1}/assets/{ast_id}/maintenance",
            json={"issue": "Lamp flickering", "start_repair_now": True},
        )
        assert m_res.status_code == 200, m_res.text
        m_id = m_res.json()["id"]
        assert m_res.json()["actual_cost_paisa"] is None

        # Cannot assign while in_repair (409)
        assert (
            await sk_c.patch(f"{base1}/assets/{ast_id}/reassign", json={"room_id": str(rm_7a.id), "reason": "Move"})
        ).status_code == 409

        # Complete repair with PKR 2,000 (200,000 paisa) expense
        comp_res = await owner1.patch(
            f"{base1}/assets/maintenance/{m_id}",
            json={
                "status": "completed",
                "resolution": "Replaced lamp",
                "actual_cost_paisa": 200000,
                "finance": {
                    "mode": "new_payment",
                    "financial_account_id": str(acc_cash.id),
                    "amount_paisa": 200000,
                    "payment_date": str(today),
                    "description": "Projector repair",
                },
            },
        )
        assert comp_res.status_code == 200, comp_res.text
        assert comp_res.json()["cashbook_entry_id"] is not None

        async with world.db() as db:
            cb_cnt = len(list(await db.scalars(select(CashbookEntry).where(CashbookEntry.school_id == sid1, CashbookEntry.category == "asset_maintenance"))))
            assert cb_cnt == 1
            mov_cnt = len(list(await db.scalars(select(StockMovement).where(StockMovement.school_id == sid1))))
            assert mov_cnt >= 6

        # --- SCENARIO E & Section 14 Bug Fixes ---
        # School 2 has NO library module -> library blocked (403), but inventory, pickup, visitors still work!
        assert (await owner2.get(f"{base2}/library/titles")).status_code == 403
        assert (await owner2.get(f"{base2}/stock/items")).status_code == 200
        assert (await owner2.get(f"{base2}/pickup/grants")).status_code == 200

        # Pickup handover requires explicit physical_id_checked=True
        pg = await owner1.post(
            f"{base1}/pickup/grants",
            json={
                "student_id": str(stu1.id),
                "authorized_person_name": "Uncle Tariq",
                "relationship": "Uncle",
                "expires_at": (datetime.now(UTC) + timedelta(hours=6)).isoformat(),
            },
        )
        assert pg.status_code == 200
        pg_id = pg.json()["id"]
        assert len((await owner1.get(f"{base1}/pickup/grants")).json()) == 1
        assert (
            await owner1.post(f"{base1}/pickup/grants/{pg_id}/handover", json={"physical_id_checked": False})
        ).status_code == 422
        assert (
            await owner1.post(f"{base1}/pickup/grants/{pg_id}/handover", json={"physical_id_checked": True})
        ).status_code == 200


async def test_operations_v2_review_corrections(world) -> None:  # noqa: F811
    """Independent regression tests for all Operations v2 review findings."""
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))
        s2 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))

    sid = uuid.UUID(s1.sid)
    sid2 = uuid.UUID(s2.sid)
    await _enable_modules(world, sid, "library", "transport", "billing")

    from app.modules.tenancy.models import Campus
    from app.modules.auth.service import get_identity_adapter

    async with world.db() as db:
        campus_b = Campus(school_id=sid, code="BR-B", name="Branch Campus B")
        db.add(campus_b)
        await db.flush()
        campus_a_id = await db.scalar(select(Campus.id).where(Campus.school_id == sid, Campus.id != campus_b.id).limit(1))
        assert campus_a_id is not None
        campus_b_id = campus_b.id

        rm1 = SchoolRoom(school_id=sid, name="Main Store", capacity=50)
        db.add(rm1)
        await db.flush()

        any_uid = await db.scalar(select(Membership.user_id).where(Membership.school_id == sid).limit(1))
        assert any_uid is not None
        acc = FinancialAccount(
            school_id=sid,
            name="Cash Box",
            account_type="cash",
            is_active=True,
            created_by_user_id=any_uid,
        )
        db.add(acc)
        await db.flush()
        db.add(
            CashbookEntry(
                school_id=sid,
                financial_account_id=acc.id,
                entry_date=today - timedelta(days=5),
                entry_type="opening_balance",
                category="opening_balance",
                amount_paisa=1_000_000,
                description="Opening cash",
                created_by_user_id=any_uid,
            )
        )
        cb_posted = CashbookEntry(
            school_id=sid,
            financial_account_id=acc.id,
            entry_date=today,
            entry_type="expense",
            category="supplies",
            amount_paisa=50_000,
            description="Posted supplier bill",
            status="posted",
            created_by_user_id=any_uid,
        )
        cb_pending = CashbookEntry(
            school_id=sid,
            financial_account_id=acc.id,
            entry_date=today,
            entry_type="expense",
            category="supplies",
            amount_paisa=50_000,
            description="Pending expense bill",
            status="pending_approval",
            created_by_user_id=any_uid,
        )
        db.add_all([cb_posted, cb_pending])

        # Campus-A-scoped storekeeper
        camp_a_email = f"campa-{uuid.uuid4().hex[:6]}@school.test"
        u_camp_a = User(
            email=camp_a_email,
            full_name="Campus A Storekeeper",
            password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
            account_state="active",
        )
        db.add(u_camp_a)
        await db.flush()
        m_ca = Membership(school_id=sid, user_id=u_camp_a.id, context_type="staff", status="active")
        db.add(m_ca)
        await db.flush()
        sk_role = await db.scalar(select(Role).where(Role.school_id == sid, Role.code == "storekeeper"))
        assert sk_role is not None
        db.add(RoleGrant(school_id=sid, membership_id=m_ca.id, role_id=sk_role.id, campus_id=campus_a_id))
        db.add(
            StaffProfile(
                school_id=sid,
                membership_id=m_ca.id,
                full_name=u_camp_a.full_name,
                employee_code="EMP-CA",
                designation="Storekeeper",
                status="active",
                campus_id=campus_a_id,
            )
        )
        await db.commit()

    pri_email = f"pri-{uuid.uuid4().hex[:6]}@school.test"
    sk_email = f"sk-{uuid.uuid4().hex[:6]}@school.test"
    tch_email = f"tch-{uuid.uuid4().hex[:6]}@school.test"
    await _create_staff_user(world, sid, "principal", pri_email, "Principal One")
    await _create_staff_user(world, sid, "storekeeper", sk_email, "Storekeeper One")
    _, tch_staff_id = await _create_staff_user(world, sid, "teacher", tch_email, "Teacher One")

    base = f"/schools/{sid}/operations"

    async with (
        world.client() as owner,
        world.client() as pri,
        world.client() as sk,
        world.client() as tch,
        world.client() as camp_a,
    ):
        await signed_in(s1, owner, "owner")
        for client, em in ((pri, pri_email), (sk, sk_email), (tch, tch_email), (camp_a, camp_a_email)):
            r = await client.post("/sessions", json={"identifier": em, "password": "Pass12345!"})
            assert r.status_code == 200, r.text
            assert (await client.post("/sessions/context", json={"school_id": s1.sid, "context_type": "staff"})).status_code == 200

        # 1. Teacher asset maintenance permissions (own asset only, report-only, no repair completion)
        a_unassigned = (await owner.post(f"{base}/assets", json={"name": "Lab Scope", "category": "lab", "campus_id": str(campus_a_id)})).json()
        a_teacher = (await owner.post(f"{base}/assets", json={"name": "Teacher Laptop", "category": "it", "campus_id": str(campus_a_id), "assigned_staff_id": str(tch_staff_id)})).json()
        a_campus_b = (await owner.post(f"{base}/assets", json={"name": "Campus B Printer", "category": "it", "campus_id": str(campus_b_id)})).json()

        assert (await tch.post(f"{base}/assets/{a_unassigned['id']}/maintenance", json={"issue": "Broken lens"})).status_code == 403
        assert (await tch.post(f"{base}/assets/{a_teacher['id']}/maintenance", json={"issue": "Keyboard key stuck", "start_repair_now": True})).status_code == 403

        tch_log = await tch.post(f"{base}/assets/{a_teacher['id']}/maintenance", json={"issue": "Keyboard key stuck"})
        assert tch_log.status_code == 200, tch_log.text
        tch_log_id = tch_log.json()["id"]
        assert (await tch.patch(f"{base}/assets/maintenance/{tch_log_id}", json={"status": "completed", "resolution": "Fixed"})).status_code == 403

        # 2. Multi-repair asset status consistency
        sk_log = await sk.post(f"{base}/assets/{a_teacher['id']}/maintenance", json={"issue": "Battery drain", "start_repair_now": True})
        assert sk_log.status_code == 200
        sk_log_id = sk_log.json()["id"]
        assert (await sk.patch(f"{base}/assets/maintenance/{tch_log_id}", json={"status": "under_repair"})).status_code == 200

        # Completing first log keeps asset 'in_repair' while second log is still 'under_repair'
        assert (await sk.patch(f"{base}/assets/maintenance/{tch_log_id}", json={"status": "completed", "resolution": "Key replaced"})).status_code == 200
        assets_now = {a["id"]: a for a in (await owner.get(f"{base}/assets")).json()}
        assert assets_now[a_teacher["id"]]["status"] == "in_repair"

        # Completing second log restores asset to 'active'
        assert (await sk.patch(f"{base}/assets/maintenance/{sk_log_id}", json={"status": "completed", "resolution": "Battery replaced"})).status_code == 200
        assets_now = {a["id"]: a for a in (await owner.get(f"{base}/assets")).json()}
        assert assets_now[a_teacher["id"]]["status"] == "active"

        # 3. Campus isolation on assets
        camp_a_asset_ids = {a["id"] for a in (await camp_a.get(f"{base}/assets")).json()}
        assert a_teacher["id"] in camp_a_asset_ids
        assert a_campus_b["id"] not in camp_a_asset_ids

        assert (await camp_a.patch(f"{base}/assets/{a_campus_b['id']}/reassign",
                                  json={"room_id": str(rm1.id)})).status_code == 403
        lookup = await owner.get(f"{base}/lookups/financial-accounts")
        assert lookup.status_code == 200 and str(acc.id) in {a["id"] for a in lookup.json()}
        assert (await sk.get(f"{base}/lookups/financial-accounts")).status_code == 403
        # 4. Teacher restricted supply catalogue (cannot call /stock/items)
        item = (await sk.post(f"{base}/stock/items", json={
            "name": "A4 Paper", "category": "stationery", "unit": "reams",
            "min_stock_level": 2, "room_id": str(rm1.id), "initial_quantity": 20,
        })).json()
        assert (await tch.get(f"{base}/stock/items")).status_code == 403
        cat_res = await tch.get(f"{base}/supply-requests/catalogue")
        assert cat_res.status_code == 200
        assert "total_quantity" not in cat_res.json()[0]

        # 5. Principal self-approval blocked + stale stock adjustment 409
        pri_adj = await pri.post(f"{base}/stock/adjustments", json={
            "item_id": item["id"], "room_id": str(rm1.id), "counted_qty": 18, "reason": "Audit count",
        })
        assert pri_adj.status_code == 200
        pri_adj_id = pri_adj.json()["id"]
        assert (await pri.post(f"{base}/stock/adjustments/{pri_adj_id}/decide", json={
            "decision": "approved", "decision_note": "Self approve attempt",
        })).status_code == 403

        # Stock changes while adjustment is pending -> owner approval returns 409
        assert (await sk.post(f"{base}/stock/in", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 5,
            "source_type": "donation", "notes": "Extra reams",
        })).status_code == 200
        assert (await owner.post(f"{base}/stock/adjustments/{pri_adj_id}/decide", json={
            "decision": "approved", "decision_note": "Stale count",
        })).status_code == 409
        assert (await owner.post(f"{base}/stock/adjustments/{pri_adj_id}/decide", json={
            "decision": "rejected", "decision_note": "Stock changed, recount",
        })).status_code == 200

        # 6. Supply request principal self-approval blocked + reversal recalculates issued_qty & status
        pri_req = await pri.post(f"{base}/supply-requests", json={
            "department_or_class": "Office", "purpose": "Printing",
            "required_date": str(today + timedelta(days=2)),
            "items": [{"item_id": item["id"], "requested_qty": 10}], "submit": True,
        })
        assert pri_req.status_code == 200
        pri_req_id = pri_req.json()["id"]
        assert (await pri.post(f"{base}/supply-requests/{pri_req_id}/review", json={
            "decision": "approved", "review_note": "Self approve attempt",
        })).status_code == 403
        assert (await owner.post(f"{base}/supply-requests/{pri_req_id}/review", json={
            "decision": "approved", "review_note": "Approved by owner",
        })).status_code == 200

        req_lines = pri_req.json()["items"]
        line_id = req_lines[0]["id"]
        f1 = await sk.post(f"{base}/supply-requests/{pri_req_id}/fulfil", json={
            "items": [{"request_item_id": line_id, "room_id": str(rm1.id), "quantity": 6}],
        })
        assert f1.status_code == 200
        f2 = await sk.post(f"{base}/supply-requests/{pri_req_id}/fulfil", json={
            "items": [{"request_item_id": line_id, "room_id": str(rm1.id), "quantity": 4}],
        })
        assert f2.status_code == 200
        assert f2.json()["status"] == "issued"

        # Find the 6-unit supply_request movement and reverse it
        movs = (await owner.get(f"{base}/stock/movements?movement_type=stock_out")).json()
        mov_6 = next(m for m in movs if float(m["quantity"]) == 6.0)
        rev = await owner.post(f"{base}/stock/movements/{mov_6['id']}/reverse?reason=Returned+unused+reams")
        assert rev.status_code == 200, rev.text

        reqs_after = {r["id"]: r for r in (await owner.get(f"{base}/supply-requests")).json()}
        assert reqs_after[pri_req_id]["status"] == "partially_issued"
        assert float(reqs_after[pri_req_id]["items"][0]["issued_qty"]) == 4.0

        # 7. Finance linking (pending vs none, existing_entry validation, Idempotency-Key)
        p_pend = await owner.post(f"{base}/stock/in", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 2,
            "source_type": "purchase", "notes": "Credit purchase",
            "finance": {"mode": "pending"},
        })
        assert p_pend.status_code == 200
        assert p_pend.json()["payment_status"] == "pending"
        assert p_pend.json()["cashbook_entry_id"] is None

        # Pending cashbook entry rejected (409)
        assert (await owner.post(f"{base}/stock/in", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 1,
            "source_type": "purchase", "notes": "Bad link",
            "finance": {"mode": "existing_entry", "existing_cashbook_entry_id": str(cb_pending.id)},
        })).status_code == 409

        # Posted cashbook entry appears in lookup, links once, and cannot be linked twice
        exp_list = (await owner.get(f"{base}/lookups/cashbook-expenses")).json()
        assert any(e["id"] == str(cb_posted.id) for e in exp_list)
        p_link = await owner.post(f"{base}/stock/in", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 1,
            "source_type": "purchase", "notes": "Linked purchase",
            "finance": {"mode": "existing_entry", "existing_cashbook_entry_id": str(cb_posted.id)},
        })
        assert p_link.status_code == 200
        assert p_link.json()["payment_status"] == "linked"
        assert (await owner.post(f"{base}/stock/in", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 1,
            "source_type": "purchase", "notes": "Duplicate link",
            "finance": {"mode": "existing_entry", "existing_cashbook_entry_id": str(cb_posted.id)},
        })).status_code == 409

        # Idempotency-Key replays exact response without duplicate movement
        idem_headers = {"Idempotency-Key": f"idem-{uuid.uuid4().hex}"}
        idem_body = {
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 3,
            "source_type": "purchase", "notes": "Idempotent purchase",
            "finance": {
                "mode": "new_payment", "financial_account_id": str(acc.id),
                "amount_paisa": 15000, "payment_date": str(today),
            },
        }
        r_first = await owner.post(f"{base}/stock/in", json=idem_body, headers=idem_headers)
        r_second = await owner.post(f"{base}/stock/in", json=idem_body, headers=idem_headers)
        assert r_first.status_code == 200 and r_second.status_code == 200
        assert r_first.json()["id"] == r_second.json()["id"]

        # Settle the original receipt without creating a duplicate movement.
        payments = f"{base}/payments"
        pending_id = p_pend.json()["id"]
        outstanding = await owner.get(payments)
        assert outstanding.status_code == 200, outstanding.text
        assert any(x["id"] == pending_id for x in outstanding.json())
        url = f"{payments}/stock/{pending_id}"
        pay = {**idem_body["finance"], "amount_paisa": 600_000}
        h = {"Idempotency-Key": str(uuid.uuid4())}
        result = await owner.post(url, json=pay, headers=h)
        assert result.status_code == 200, result.text
        assert result.json()["status"] == "pending_approval"
        assert (await owner.post(url, json=pay, headers=h)).json() == result.json()
        assert (await owner.post(url, json=pay, headers={"Idempotency-Key": str(uuid.uuid4())})).status_code == 409
        movements = (await owner.get(f"{base}/stock/movements")).json()
        receipt = next(m for m in movements if m["id"] == pending_id)
        assert receipt["payment_status"] == "pending_approval"
        approval = await owner.post(f"/schools/{sid}/finance/cashbook/{receipt['cashbook_entry_id']}/approve")
        assert approval.status_code == 200, approval.text
        movements = (await owner.get(f"{base}/stock/movements")).json()
        assert next(m for m in movements if m["id"] == pending_id)["payment_status"] == "paid"
        assert not any(x["id"] == pending_id for x in (await owner.get(payments)).json())
        assert (await owner.post(f"{base}/stock/in", json={**idem_body, "unit_cost_paisa": 9000})).status_code == 422

        # 8. Central Approvals integration for inventory domain
        pol_res = await owner.post(f"/schools/{sid}/approval-policies", json={
            "domain": "inventory",
            "name": "Inventory approvals",
            "mode": "direct",
            "allow_self_approval": False,
            "steps": [{"step_order": 1, "role_code": "owner", "permission_key": "setup.manage"}],
        })
        assert pol_res.status_code == 201, pol_res.text

        sk_adj = await sk.post(f"{base}/stock/adjustments", json={
            "item_id": item["id"], "room_id": str(rm1.id), "counted_qty": 25, "reason": "Central queue test",
        })
        assert sk_adj.status_code == 200
        queue = (await owner.get(f"/schools/{sid}/approval-requests?domain=inventory")).json()
        inv_req = next((q for q in queue if q["target_type"] == "stock_adjustment" and q["target_id"] == sk_adj.json()["id"]), None)
        assert inv_req is not None
        dec = await owner.post(f"/schools/{sid}/approval-requests/{inv_req['id']}/decide", json={
            "decision": "approved",
            "expected_target_version": inv_req["target_version"],
            "expected_step": inv_req["current_step"],
            "comment": "Approved from central queue",
        })
        assert dec.status_code == 200, dec.text
        adj_after = {a["id"]: a for a in (await owner.get(f"{base}/stock/adjustments")).json()}
        assert adj_after[sk_adj.json()["id"]]["status"] == "approved"
        assert (await owner.get(f"/schools/{sid2}/operations/assets")).status_code in (403, 404)


        rule = {"mode": "direct", "steps": [{"step_order": 1, "role_code": "principal", "permission_key": "setup.manage"}]}
        policy = await owner.post(f"/schools/{sid}/approval-policies", json={
            **rule, "domain": "stock_writeoff", "name": "Stock loss",
        })
        assert policy.status_code == 201, policy.text
        loss = await pri.post(f"{base}/stock/out", json={
            "item_id": item["id"], "room_id": str(rm1.id), "quantity": 2,
            "reason_type": "loss", "notes": "Missing supplies",
        })
        assert loss.json() == {"approval_pending": True}, loss.text
        assert float((await sk.get(f"{base}/stock/items")).json()[0]["total_quantity"]) == 25
        queue = (await owner.get(f"/schools/{sid}/approval-requests?domain=stock_writeoff")).json()
        proposal = queue[0]
        assert proposal["can_decide"]
        decide = f"/schools/{sid}/approval-requests/{proposal['id']}/decide"
        vote = {"decision": "approved", "expected_target_version": 1, "expected_step": 1, "comment": "Checked"}
        assert (await pri.post(decide, json=vote)).status_code == 403
        result = await owner.post(decide, json=vote)
        assert result.status_code == 200, result.text
        assert float((await sk.get(f"{base}/stock/items")).json()[0]["total_quantity"]) == 23

        asset_policy = await owner.post(f"/schools/{sid}/approval-policies", json={
            **rule, "domain": "asset_writeoff", "name": "Equipment retirement",
        })
        assert asset_policy.status_code == 201
        retired_id = a_unassigned["id"]
        retire = await pri.post(f"{base}/assets/{retired_id}/lifecycle",
                                json={"action": "retire", "reason": "End of useful life"})
        assert retire.json() == {"approval_pending": True}
        queue = (await owner.get(f"/schools/{sid}/approval-requests?domain=asset_writeoff")).json()
        assert queue[0]["can_decide"]
        assert (await owner.post(f"/schools/{sid}/approval-requests/{queue[0]['id']}/decide", json=vote)).status_code == 200
        assets = {a["id"]: a for a in (await owner.get(f"{base}/assets")).json()}
        assert assets[retired_id]["status"] == "retired"

        # Expense decisions update operational records even when finance writes them independently.
        pending_asset = await owner.post(f"{base}/assets", json={
            "name": "Printer", "category": "equipment", "purchase_cost_paisa": 600_000,
            "finance": {"mode": "pending"},
        })
        assert pending_asset.status_code == 200, pending_asset.text
        asset_id = pending_asset.json()["id"]
        settle_url = f"{payments}/asset/{asset_id}"
        result = await owner.post(settle_url, json=pay, headers={"Idempotency-Key": str(uuid.uuid4())})
        assert result.status_code == 200 and result.json()["status"] == "pending_approval", result.text
        assets = {a["id"]: a for a in (await owner.get(f"{base}/assets")).json()}
        async with world.db() as db:
            expense = await db.get(CashbookEntry, uuid.UUID(assets[asset_id]["cashbook_entry_id"]))
            assert expense is not None
            expense.status = "rejected"
            await db.commit()
        assert next(p for p in (await owner.get(payments)).json() if p["id"] == asset_id)["status"] == "rejected"
        repair = await sk.post(f"{base}/assets/{a_teacher['id']}/maintenance", json={"issue": "Faulty screen"})
        log_id = repair.json()["id"]
        done = await sk.patch(f"{base}/assets/maintenance/{log_id}", json={
            "status": "completed", "resolution": "Screen replaced", "actual_cost_paisa": 15000,
            "finance": {"mode": "pending"},
        })
        assert done.json()["payment_status"] == "pending"
        settled = await owner.post(f"{payments}/repair/{log_id}", json=idem_body["finance"],
                                   headers={"Idempotency-Key": str(uuid.uuid4())})
        assert settled.status_code == 200 and settled.json()["status"] == "paid", settled.text
        assets = {a["id"]: a for a in (await owner.get(f"{base}/assets")).json()}
        logs = assets[a_teacher["id"]]["maintenance_logs"]
        log = next(x for x in logs if x["id"] == log_id)
        async with world.db() as db:
            expense = await db.get(CashbookEntry, uuid.UUID(log["cashbook_entry_id"]))
            assert expense is not None
            expense.status = "reversed"
            await db.commit()
        assert next(p for p in (await owner.get(payments)).json() if p["id"] == log_id)["status"] == "reversed"

        # A sole owner cannot send their own adjustment into an owner-only queue.
        blocked = await owner.post(f"{base}/stock/adjustments", json={
            "item_id": item["id"], "room_id": str(rm1.id), "counted_qty": 19, "reason": "Recount",
        })
        assert blocked.status_code == 409 and "independent reviewer" in blocked.text, blocked.text
        room_b = await owner.post(f"/schools/{sid}/timetable/rooms",
                                  json={"name": "Store B", "campus_id": str(campus_b_id)})
        assert room_b.status_code == 200, room_b.text
        branch_room = room_b.json()["id"]
        assert branch_room not in {r["id"] for r in (await camp_a.get(f"{base}/lookups/rooms")).json()}
        stock_in = {"item_id": item["id"], "room_id": branch_room, "quantity": 3,
                    "source_type": "donation", "notes": "Local donation"}
        assert (await camp_a.post(f"{base}/stock/in", json=stock_in)).status_code == 403
        assert (await owner.post(f"{base}/stock/in", json=stock_in)).status_code == 200
        scoped = (await camp_a.get(f"{base}/stock/items")).json()[0]
        assert float(scoped["total_quantity"]) == 23
        assert branch_room not in {row["room_id"] for row in scoped["room_balances"]}
        assert float((await owner.get(f"{base}/stock/items")).json()[0]["total_quantity"]) == 26
        assert (await camp_a.get(f"{base}/stock/dashboard")).status_code == 200
        assert (await camp_a.get(f"{base}/stock/movements")).status_code == 200
