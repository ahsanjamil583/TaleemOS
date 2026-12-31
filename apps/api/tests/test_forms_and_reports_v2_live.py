"""Custom Forms & Advanced Report Builder v2 live regression tests (Phases 1–4)."""

import io
import uuid
import zipfile
from datetime import date, timedelta

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.auth.service import get_identity_adapter
from app.modules.finance.models import FeeInvoice
from app.modules.forms.exports import sanitize_cell
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, RolePermission, User


def test_csv_formula_injection_escaping() -> None:
    assert sanitize_cell("=SUM(A1:A2)") == "'=SUM(A1:A2)"
    assert sanitize_cell("+1+1") == "'+1+1"
    assert sanitize_cell("-cmd") == "'-cmd"
    assert sanitize_cell("@evil") == "'@evil"
    assert sanitize_cell("Normal Urdu اردو") == "Normal Urdu اردو"


async def test_forms_v2_and_advanced_reports_end_to_end(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    run_tag = uuid.uuid4().hex[:8]

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))
        sid1 = uuid.UUID(s1.sid)

    # Enable billing module & create a student + invoice + teacher role without payroll
    teacher_email = f"t-fr-{run_tag}@example.test"
    async with world.db() as db:
        sub = await db.scalar(select(Subscription).where(Subscription.school_id == sid1))
        assert sub is not None
        plan = await db.get(Plan, sub.plan_id)
        assert plan is not None
        new_plan = Plan(
            code=f"fr-{run_tag}",
            name="FR Test Plan",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=list(set([*plan.included_modules, "billing"])),
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(new_plan)
        await db.flush()
        sub.plan_id = new_plan.id

        stu = Student(school_id=sid1, full_name="Zainab Ali", admission_no=f"FR-{run_tag}", current_status="active")
        db.add(stu)
        await db.flush()
        sec = await db.get(Section, uuid.UUID(s1.ids["a"]))
        assert sec is not None
        enr = Enrolment(
            school_id=sid1,
            student_id=stu.id,
            section_id=sec.id,
            school_year_id=sec.school_year_id,
            roll_no="1",
            status="active",
            starts_on=today - timedelta(days=10),
        )
        db.add(enr)
        await db.flush()
        inv = FeeInvoice(
            school_id=sid1,
            student_id=stu.id,
            enrolment_id=enr.id,
            period_key="2027-01",
            due_date=today + timedelta(days=10),
            invoice_number=f"CH-{run_tag}",
            subtotal_paisa=500000,
            discount_paisa=50000,
            net_amount_paisa=450000,
            paid_paisa=200000,
            status="partial",
        )
        inv2 = FeeInvoice(
            school_id=sid1,
            student_id=stu.id,
            enrolment_id=enr.id,
            period_key="2027-02",
            due_date=today + timedelta(days=40),
            invoice_number=f"CH2-{run_tag}",
            subtotal_paisa=500000,
            discount_paisa=50000,
            net_amount_paisa=450000,
            paid_paisa=0,
            status="issued",
        )
        db.add_all([inv, inv2])

        t_role = Role(school_id=sid1, code=f"tfr_{run_tag}", name="FR Teacher", is_system=False)
        db.add(t_role)
        await db.flush()
        db.add(RolePermission(school_id=sid1, role_id=t_role.id, permission_key="students.read"))
        tu = User(
            email=teacher_email,
            full_name="FR Teacher",
            password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
            account_state="active",
        )
        db.add(tu)
        await db.flush()
        tm = Membership(school_id=sid1, user_id=tu.id, context_type="staff", status="active")
        db.add(tm)
        await db.flush()
        db.add(RoleGrant(school_id=sid1, membership_id=tm.id, role_id=t_role.id))
        await db.commit()
        stu_id = stu.id

    base = f"/schools/{sid1}/forms"

    async with world.client() as owner, world.client() as teacher:
        await signed_in(s1, owner, "owner")
        assert (await teacher.post("/sessions", json={"identifier": teacher_email, "password": "Pass12345!"})).status_code == 200
        assert (await teacher.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})).status_code == 200

        # 1. Create draft WITHOUT manual form_key (auto-generated!)
        dr = await owner.post(
            f"{base}/definitions",
            json={
                "title": "School Transport Survey",
                "category": "transport",
                "audience_type": "parents",
                "response_policy": "one_per_student",
                "status": "draft",
                "fields": [
                    {"key": "needs_bus", "label": "Need bus?", "field_type": "boolean", "required": True},
                    {"key": "email", "label": "Contact Email", "field_type": "email", "required": False},
                    {"key": "rating", "label": "Satisfaction", "field_type": "rating", "required": False},
                ],
            },
        )
        assert dr.status_code == 200
        draft = dr.json()
        assert draft["status"] == "draft"
        assert draft["form_key"].startswith("school_transport_survey_")
        form_id = draft["id"]

        # 2. Cannot submit to draft
        assert (await owner.post(f"{base}/definitions/{form_id}/submit", json={"answers": {"needs_bus": True}})).status_code == 409

        # 3. Edit draft in place (no new version created!)
        ed = await owner.patch(
            f"{base}/definitions/{form_id}",
            json={"description": "Updated instructions", "expected_edit_version": draft["edit_version"]},
        )
        assert ed.status_code == 200
        assert ed.json()["version"] == 1
        assert ed.json()["edit_version"] == 2

        # Stale edit_version rejected
        assert (await owner.patch(f"{base}/definitions/{form_id}", json={"description": "Stale", "expected_edit_version": 1})).status_code == 409

        # 4. Publish draft
        pub = await owner.post(f"{base}/definitions/{form_id}/publish")
        assert pub.status_code == 200
        assert pub.json()["status"] == "published"

        # 5. Field validations
        assert (await owner.post(f"{base}/definitions/{form_id}/submit", json={"answers": {}})).status_code == 422
        assert (await owner.post(f"{base}/definitions/{form_id}/submit", json={"answers": {"needs_bus": True, "email": "not-an-email"}})).status_code == 422
        assert (await owner.post(f"{base}/definitions/{form_id}/submit", json={"answers": {"needs_bus": True, "unknown": "x"}})).status_code == 422

        # 6. Valid submission + idempotent retry + one_per_student duplicate rejection
        idem = "k" * 128
        assert (await owner.post(
            f"{base}/definitions/{form_id}/submit",
            headers={"Idempotency-Key": idem + "x"},
            json={"subject_id": str(stu_id), "answers": {"needs_bus": True}},
        )).status_code == 422
        sub1 = await owner.post(
            f"{base}/definitions/{form_id}/submit",
            headers={"Idempotency-Key": idem},
            json={"subject_id": str(stu_id), "answers": {"needs_bus": True, "rating": 5}},
        )
        assert sub1.status_code == 200
        sub1_dup = await owner.post(
            f"{base}/definitions/{form_id}/submit",
            headers={"Idempotency-Key": idem},
            json={"subject_id": str(stu_id), "answers": {"needs_bus": True, "rating": 5}},
        )
        assert sub1_dup.status_code == 200
        assert sub1_dup.json()["id"] == sub1.json()["id"]
        assert (
            await owner.post(
                f"{base}/definitions/{form_id}/submit",
                json={"subject_id": str(stu_id), "answers": {"needs_bus": False}},
            )
        ).status_code == 409

        # 7. Response analytics
        an = (await owner.get(f"{base}/definitions/{form_id}/analytics")).json()
        assert an["total_responses"] == 1
        rat = next(f for f in an["field_stats"] if f["key"] == "rating")
        assert rat["average"] == 5.0

        # 8. Close, reject closed submission, reopen, duplicate, cannot delete published form
        assert (await owner.post(f"{base}/definitions/{form_id}/close")).status_code == 200
        assert (await owner.post(f"{base}/definitions/{form_id}/submit", json={"answers": {"needs_bus": True}})).status_code == 409
        assert (await owner.post(f"{base}/definitions/{form_id}/reopen")).status_code == 200
        assert (await owner.delete(f"{base}/definitions/{form_id}")).status_code == 409

        dup = await owner.post(f"{base}/definitions/{form_id}/duplicate")
        assert dup.status_code == 200
        assert dup.json()["id"] != form_id
        assert dup.json()["response_count"] == 0
        # Unused duplicated draft CAN be deleted
        assert (await owner.delete(f"{base}/definitions/{dup.json()['id']}")).status_code == 204

        # 9b. Unfiltered 2-invoice report must sum accurately (PKR 9,000, NOT PKR 18,000 cross-join!)
        rep_all = await owner.post(
            f"{base}/reports/run",
            json={
                "dataset": "fee_invoices",
                "columns": ["invoice_number", "period_key", "net_amount_paisa", "paid_paisa", "outstanding_paisa", "status"],
                "page": 1,
                "page_size": 25,
            },
        )
        assert rep_all.status_code == 200
        ra = rep_all.json()
        assert ra["total_count"] == 2
        assert ra["totals"]["net_amount_paisa"] == 900000
        assert ra["totals"]["paid_paisa"] == 200000
        assert ra["totals"]["outstanding_paisa"] == 700000

        # 9. Advanced Report Builder: Fee Invoices with accurate filtered grand totals
        rep = await owner.post(
            f"{base}/reports/run",
            json={
                "dataset": "fee_invoices",
                "columns": ["invoice_number", "period_key", "net_amount_paisa", "paid_paisa", "outstanding_paisa", "status"],
                "filters": [{"field": "period_key", "op": "eq", "value": "2027-01"}],
                "page": 1,
                "page_size": 25,
            },
        )
        assert rep.status_code == 200
        rdata = rep.json()
        assert rdata["total_count"] == 1
        assert rdata["totals"]["net_amount_paisa"] == 450000
        assert rdata["totals"]["paid_paisa"] == 200000
        assert rdata["totals"]["outstanding_paisa"] == 250000
        assert rdata["column_labels"]["invoice_number"] == "Challan Number"

        # 10. Teacher denied confidential payroll report
        assert (
            await teacher.post(
                f"{base}/reports/run",
                json={"dataset": "payroll_payslips", "columns": ["net_pay_paisa"]},
            )
        ).status_code == 403

        # 11. Invalid column rejected (403)
        assert (
            await owner.post(
                f"{base}/reports/run",
                json={"dataset": "students", "columns": ["nonexistent_secret"]},
            )
        ).status_code == 403

        # 12. Saved Report create, list, delete
        sv = await owner.post(
            f"{base}/reports/saved",
            json={
                "name": "Jan 2027 Challans",
                "category": "Fees & Finance",
                "dataset": "fee_invoices",
                "columns": ["invoice_number", "net_amount_paisa", "outstanding_paisa"],
                "filters": [{"field": "period_key", "op": "eq", "value": "2027-01"}],
                "visibility": "private",
            },
        )
        assert sv.status_code == 201
        sv_id = sv.json()["id"]
        saved_list = (await owner.get(f"{base}/reports/saved")).json()
        assert any(r["id"] == sv_id for r in saved_list)
        assert (await owner.delete(f"{base}/reports/saved/{sv_id}")).status_code == 204

        # 13. Export CSV, Excel (.xlsx), and PDF
        export_body = {
            "dataset": "fee_invoices",
            "columns": ["invoice_number", "period_key", "net_amount_paisa", "outstanding_paisa", "status"],
        }
        csv_r = await owner.post(f"{base}/reports/export/csv", json=export_body)
        assert csv_r.status_code == 200
        assert b"Challan Number" in csv_r.content

        xlsx_r = await owner.post(f"{base}/reports/export/xlsx", json=export_body)
        assert xlsx_r.status_code == 200
        with zipfile.ZipFile(io.BytesIO(xlsx_r.content), "r") as zf:
            assert "xl/worksheets/sheet1.xml" in zf.namelist()

        pdf_r = await owner.post(f"{base}/reports/export/pdf", json=export_body)
        assert pdf_r.status_code == 200
        assert pdf_r.content.startswith(b"%PDF")

        # 14. Teacher with only students.read cannot read other users' form responses (403)
        assert (await teacher.get(f"{base}/submissions?form_id={form_id}")).status_code == 403

        # 15. Reusing Idempotency-Key with altered payload raises 409
        altered = await owner.post(
            f"{base}/definitions/{form_id}/submit",
            headers={"Idempotency-Key": idem},
            json={"subject_id": str(stu_id), "answers": {"needs_bus": False, "rating": 1}},
        )
        assert altered.status_code == 409

        # 16. Campus-restricted user denied school-wide report dataset without campus_id (403)
        from app.modules.tenancy.models import Campus
        camp_email = f"cr-{run_tag}@example.test"
        async with world.db() as db:
            camp = await db.scalar(select(Campus).where(Campus.school_id == sid1))
            assert camp is not None
            crole = Role(school_id=sid1, code=f"crep_{run_tag}", name="Campus Rep", is_system=False)
            db.add(crole)
            await db.flush()
            db.add(RolePermission(school_id=sid1, role_id=crole.id, permission_key="students.read"))
            cu = User(
                email=camp_email,
                full_name="Campus Reporter",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
            )
            db.add(cu)
            await db.flush()
            cm = Membership(school_id=sid1, user_id=cu.id, context_type="staff", status="active")
            db.add(cm)
            await db.flush()
            db.add(RoleGrant(school_id=sid1, membership_id=cm.id, role_id=crole.id, campus_id=camp.id))
            await db.commit()

        async with world.client() as cuser:
            assert (await cuser.post("/sessions", json={"identifier": camp_email, "password": "Pass12345!"})).status_code == 200
            assert (await cuser.post("/sessions/context", json={"school_id": str(sid1), "context_type": "staff"})).status_code == 200
            assert (
                await cuser.post(
                    f"{base}/reports/run",
                    json={"dataset": "students", "columns": ["admission_no", "full_name"]},
                )
            ).status_code == 403

            # A campus grant narrowed to a section cannot run a campus-wide aggregate.
            scoped = {"dataset": "form_responses", "columns": ["status"]}
            assert (await cuser.post(f"{base}/reports/run", json=scoped)).status_code == 200
            async with world.db() as db:
                grant = await db.scalar(select(RoleGrant).where(RoleGrant.membership_id == cm.id))
                grant.section_id = uuid.UUID(s1.ids["a"])
                db.add(RolePermission(school_id=sid1, role_id=crole.id, permission_key="reports.read"))
                shared = Role(school_id=sid1, code=f"shared_{run_tag}", name="Shared", is_system=False)
                db.add(shared)
                await db.flush()
                share_grant = RoleGrant(school_id=sid1, membership_id=cm.id, role_id=shared.id)
                db.add(share_grant)
                await db.commit()
            assert (await cuser.post(f"{base}/reports/run", json=scoped)).status_code == 403
            saved = await owner.post(f"{base}/reports/saved", json={
                "name": "Restricted", "dataset": "students", "columns": ["full_name"],
                "visibility": "roles", "shared_role_codes": [shared.code],
            })
            assert saved.status_code == 201
            saved_id = saved.json()["id"]
            assert saved_id in [r["id"] for r in (await cuser.get(f"{base}/reports/saved")).json()]
            async with world.db() as db:
                expired = await db.get(RoleGrant, share_grant.id)
                expired.ends_on = today - timedelta(days=1)
                await db.commit()
            assert saved_id not in [r["id"] for r in (await cuser.get(f"{base}/reports/saved")).json()]

        # 17. Guardian cannot submit for an unlinked child, and CAN submit for a verified linked child
        from datetime import datetime, timezone

        from app.modules.guardians.models import Guardian, StudentGuardianLink
        g_email = f"g-{run_tag}@example.test"
        async with world.db() as db:
            other_stu = Student(school_id=sid1, full_name="Other Kid", admission_no=f"OK-{run_tag}", current_status="active")
            my_stu = Student(school_id=sid1, full_name="My Kid", admission_no=f"MK-{run_tag}", current_status="active")
            gu = User(
                email=g_email,
                full_name="Parent User",
                password_hash=get_identity_adapter(world.app.state.settings).hash_password("Pass12345!"),
                account_state="active",
            )
            db.add_all([other_stu, my_stu, gu])
            await db.flush()
            gm = Membership(school_id=sid1, user_id=gu.id, context_type="guardian", status="active")
            gprof = Guardian(school_id=sid1, user_id=gu.id, full_name="Parent User", phone="03001234567")
            db.add_all([gm, gprof])
            await db.flush()
            db.add(
                StudentGuardianLink(
                    school_id=sid1,
                    student_id=my_stu.id,
                    guardian_id=gprof.id,
                    relationship_type="father",
                    verified_at=datetime.now(timezone.utc),
                )
            )
            await db.commit()
            other_stu_id = other_stu.id
            my_stu_id = my_stu.id

        async with world.client() as parent:
            assert (await parent.post("/sessions", json={"identifier": g_email, "password": "Pass12345!"})).status_code == 200
            assert (await parent.post("/sessions/context", json={"school_id": str(sid1), "context_type": "guardian"})).status_code == 200
            # Unlinked child denied (403)
            assert (
                await parent.post(
                    f"{base}/definitions/{form_id}/submit",
                    json={"subject_id": str(other_stu_id), "answers": {"needs_bus": True}},
                )
            ).status_code == 403
            # Verified linked child allowed (200)
            ok_sub = await parent.post(
                f"{base}/definitions/{form_id}/submit",
                json={"subject_id": str(my_stu_id), "answers": {"needs_bus": True}},
            )
            assert ok_sub.status_code == 200

            from app.modules.forms.models import CustomFormDefinition

            async def target_child(child):
                async with world.db() as db:
                    form = await db.get(CustomFormDefinition, uuid.UUID(form_id))
                    form.audience_config = {"student_ids": [str(child)]}
                    form.allow_edit_until_close = True
                    await db.commit()

            edit_url = f"{base}/submissions/{ok_sub.json()['id']}"
            await target_child(other_stu_id)
            assert form_id not in [f["id"] for f in (await parent.get(f"{base}/definitions")).json()]
            denied = await parent.post(
                f"{base}/definitions/{form_id}/submit",
                json={"subject_id": str(my_stu_id), "answers": {"needs_bus": True}},
            )
            assert denied.status_code == 403
            edit = {"answers": {"needs_bus": False}}
            assert (await parent.patch(edit_url, json=edit)).status_code == 403
            await target_child(my_stu_id)
            visible = (await parent.get(f"{base}/definitions")).json()
            assert next(f for f in visible if f["id"] == form_id)["audience_config"] == {}
            assert (await parent.patch(edit_url, json=edit)).status_code == 200
