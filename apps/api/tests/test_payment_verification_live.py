import base64
import uuid
from datetime import date, timedelta

from pydantic import SecretStr
from sqlalchemy import select

from app.modules.finance.models import FeeInvoice
from app.modules.platform.models import Plan, Subscription
from app.modules.students.models import Student
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, address
from tests.test_homework_imports_live import enrol
from tests.test_hybrid_flows_live import FakeSMTP, pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

TODAY = date.today()


async def test_guardian_payment_submission_and_accountant_verification(
    world, monkeypatch  # noqa: F811
) -> None:
    world.app.state.settings.mfa_enforced = False
    async with world.operator() as op:
        school = await make_school(world, op, starts=TODAY - timedelta(days=30), ends=TODAY + timedelta(days=300))

    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(school.sid)))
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

    base = f"/schools/{school.sid}"
    async with world.client() as owner:
        await school.sign_in(owner, "owner")

        # 1. Configure a school payment account (FP02)
        acc = await owner.post(
            f"{base}/finance/payment-accounts",
            json={
                "method_type": "bank_transfer",
                "label": "HBL Main",
                "account_title": "Timetable School",
                "bank_name": "HBL",
                "account_number": "1234567890",
                "is_default": True,
            },
        )
        assert acc.status_code == 201, acc.text
        acc_id = acc.json()["id"]

        # 2. Enrol a student and issue a monthly challan (FP01/FP03)
        await enrol(world, school, "a", TODAY)
        async with world.db() as db:
            student_id = str(
                await db.scalar(select(Student.id).where(Student.school_id == uuid.UUID(school.sid)))
            )

        rule = await owner.post(
            f"{base}/finance/rules",
            json={
                "name": "Tuition",
                "category": "tuition",
                "billing_frequency": "monthly",
                "amount_paisa": 500_000,
                "effective_from": (TODAY - timedelta(days=10)).isoformat(),
            },
        )
        assert rule.status_code == 200, rule.text

        period_key = TODAY.strftime("%Y-%m")
        bill = await owner.post(
            f"{base}/finance/billing-runs",
            json={"period_key": period_key, "due_date": (TODAY + timedelta(days=10)).isoformat()},
        )
        assert bill.status_code == 200, bill.text
        assert bill.json()["invoices_created"] == 1

        invs = (await owner.get(f"{base}/finance/invoices", params={"student_id": student_id})).json()
        assert len(invs) == 1
        invoice_id = invs[0]["id"]
        assert invs[0]["payment_reference"].startswith("PAY-")

        # 3. Create & invite guardian with can_view_fees=True
        g_email = address("feeparent")
        g = await owner.post(
            f"{base}/guardians",
            json={"full_name": "Fee Parent", "phone": "03001112233", "email": g_email},
        )
        assert g.status_code == 201, g.text
        gid = g.json()["id"]
        lnk = await owner.post(
            f"{base}/guardians/{gid}/links",
            json={"student_id": student_id, "relationship_type": "father", "can_view_fees": True},
        )
        assert lnk.status_code == 201
        assert (await owner.post(f"{base}/guardian-links/{lnk.json()['id']}/verify")).status_code == 200
        inv = await owner.post(f"{base}/guardians/{gid}/invitations", json={})
        assert inv.status_code == 201
        token = inv.json()["invite_token"]

    # 4. Guardian accepts invite, downloads challan PDF, and submits proof (FP04/FP05)
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    proof_b64 = base64.b64encode(png_bytes).decode()

    async with world.client() as parent:
        assert (await accept(parent, token)).status_code == 201
        await parent.post("/sessions", json={"identifier": g_email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": school.sid, "context_type": "guardian"})

        challan_pdf = await parent.get(f"{base}/finance/invoices/{invoice_id}/challan.pdf")
        assert challan_pdf.status_code == 200
        assert challan_pdf.content.startswith(b"%PDF-")

        sub_resp = await parent.post(
            f"{base}/finance/submissions",
            json={
                "payment_method": "bank_transfer",
                "receiving_account_id": acc_id,
                "amount_paisa": 500_000,
                "payment_date": TODAY.isoformat(),
                "transaction_reference": "TX-REF-001",
                "filename": "slip.png",
                "content_type": "image/png",
                "content_base64": proof_b64,
                "allocations": [
                    {"student_id": student_id, "invoice_id": invoice_id, "amount_paisa": 500_000}
                ],
            },
        )
        assert sub_resp.status_code == 201, sub_resp.text
        sub_id = sub_resp.json()["id"]
        assert sub_resp.json()["status"] == "pending"

        # Balance due must remain 500,000 while pending; pending_verification_paisa is 500,000
        summary = (await parent.get(f"{base}/finance/students/{student_id}/billing")).json()
        assert summary["balance_due_paisa"] == 500_000
        assert summary["pending_verification_paisa"] == 500_000

    # 5. Accountant rejects, guardian resubmits, accountant approves -> receipt + email (FP06-FP09)
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        queue = (await owner.get(f"{base}/finance/submissions", params={"status": "pending"})).json()
        assert queue["summary"]["pending_count"] == 1

        rej = await owner.post(
            f"{base}/finance/submissions/{sub_id}/reject",
            json={"reason": "Incorrect transaction reference"},
        )
        assert rej.status_code == 200
        assert rej.json()["status"] == "rejected"

    async with world.client() as parent:
        await parent.post("/sessions", json={"identifier": g_email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": school.sid, "context_type": "guardian"})
        resub = await parent.post(
            f"{base}/finance/submissions/{sub_id}/resubmit",
            json={
                "payment_method": "bank_transfer",
                "receiving_account_id": acc_id,
                "amount_paisa": 500_000,
                "payment_date": TODAY.isoformat(),
                "transaction_reference": "TX-REF-002",
                "filename": "slip2.png",
                "content_type": "image/png",
                "content_base64": proof_b64,
                "allocations": [
                    {"student_id": student_id, "invoice_id": invoice_id, "amount_paisa": 500_000}
                ],
            },
        )
        assert resub.status_code == 201, resub.text
        sub2_id = resub.json()["id"]

    FakeSMTP.inbox.clear()
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    monkeypatch.setattr(world.app.state.settings, "smtp_username", "noreply@example.test")
    monkeypatch.setattr(world.app.state.settings, "smtp_app_password", SecretStr("app-pass"))
    monkeypatch.setattr(world.app.state.settings, "smtp_from", "noreply@example.test")

    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        app_resp = await owner.post(f"{base}/finance/submissions/{sub2_id}/approve", json={})
        assert app_resp.status_code == 200, app_resp.text
        assert app_resp.json()["status"] == "approved"
        assert app_resp.json()["approved_payment_id"] is not None
        assert len(FakeSMTP.inbox) == 1

        # Re-approving returns 409
        assert (await owner.post(f"{base}/finance/submissions/{sub2_id}/approve", json={})).status_code == 409

        # Invoice is now paid and receipt PDF renders fee description
        async with world.db() as db:
            inv_row = await db.get(FeeInvoice, uuid.UUID(invoice_id))
            assert inv_row is not None and inv_row.status == "paid" and inv_row.paid_paisa == 500_000
        rcp = await owner.get(
            f"{base}/finance/payments/{app_resp.json()['approved_payment_id']}/receipt.pdf"
        )
        assert rcp.status_code == 200 and rcp.content.startswith(b"%PDF-")


async def test_batch4_analytics_csv_reconciliation_and_combined_sibling_payment(
    world,  # noqa: F811
) -> None:
    world.app.state.settings.mfa_enforced = False
    async with world.operator() as op:
        school = await make_school(world, op, starts=TODAY - timedelta(days=30), ends=TODAY + timedelta(days=300))

    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(school.sid)))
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

    base = f"/schools/{school.sid}"
    period_key = TODAY.strftime("%Y-%m")
    g_email = address("sibling-parent")

    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        await enrol(world, school, "a", TODAY)
        await enrol(world, school, "b", TODAY)
        async with world.db() as db:
            student_ids = [
                str(sid)
                for sid in (
                    await db.scalars(
                        select(Student.id).where(Student.school_id == uuid.UUID(school.sid))
                    )
                ).all()
            ]
            assert len(student_ids) == 2
            s1_id, s2_id = student_ids

        acc_resp = await owner.post(
            f"{base}/finance/payment-accounts",
            json={
                "method_type": "bank_transfer",
                "label": "Main HBL",
                "account_title": "Green Valley School",
                "bank_name": "HBL",
                "account_number": "1122334455",
            },
        )
        assert acc_resp.status_code == 201, acc_resp.text
        acc_id = acc_resp.json()["id"]

        assert (
            await owner.post(
                f"{base}/finance/rules",
                json={
                    "name": "Monthly Tuition",
                    "category": "tuition",
                    "billing_frequency": "monthly",
                    "amount_paisa": 300_000,
                    "effective_from": (TODAY - timedelta(days=10)).isoformat(),
                },
            )
        ).status_code == 200
        assert (
            await owner.post(
                f"{base}/finance/billing-runs",
                json={"period_key": period_key, "due_date": (TODAY + timedelta(days=10)).isoformat()},
            )
        ).status_code == 200

        invs = (await owner.get(f"{base}/finance/invoices", params={"period_key": period_key})).json()
        inv1_id = next(i["id"] for i in invs if i["student_id"] == s1_id)
        inv2_id = next(i["id"] for i in invs if i["student_id"] == s2_id)

        g_resp = await owner.post(
            f"{base}/guardians",
            json={"full_name": "Sibling Parent", "phone": "03005551234", "email": g_email},
        )
        assert g_resp.status_code == 201
        guardian_id = g_resp.json()["id"]

        for sid_target in (s1_id, s2_id):
            link = await owner.post(
                f"{base}/guardians/{guardian_id}/links",
                json={
                    "student_id": sid_target,
                    "relationship_type": "father",
                    "can_view_fees": True,
                },
            )
            assert link.status_code == 201
            assert (await owner.post(f"{base}/guardian-links/{link.json()['id']}/verify")).status_code == 200

        inv = await owner.post(f"{base}/guardians/{guardian_id}/invitations", json={})
        assert inv.status_code == 201
        token = inv.json()["invite_token"]

    async with world.client() as parent:
        assert (await accept(parent, token)).status_code == 201
        await parent.post("/sessions", json={"identifier": g_email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": school.sid, "context_type": "guardian"})

        proof_b64 = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode("ascii")
        sub_resp = await parent.post(
            f"{base}/finance/submissions",
            json={
                "payment_method": "bank_transfer",
                "receiving_account_id": acc_id,
                "amount_paisa": 500_000,
                "payment_date": TODAY.isoformat(),
                "transaction_reference": "SIB-TX-777",
                "filename": "sibling-slip.png",
                "content_type": "image/png",
                "content_base64": proof_b64,
                "allocations": [
                    {"student_id": s1_id, "invoice_id": inv1_id, "amount_paisa": 200_000},
                    {"student_id": s2_id, "invoice_id": inv2_id, "amount_paisa": 300_000},
                ],
            },
        )
        assert sub_resp.status_code == 201, sub_resp.text
        sub_id = sub_resp.json()["id"]
        assert len(sub_resp.json()["allocations"]) == 2

    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        app_resp = await owner.post(f"{base}/finance/submissions/{sub_id}/approve", json={})
        assert app_resp.status_code == 200, app_resp.text
        payment_id = app_resp.json()["approved_payment_id"]
        assert payment_id is not None

        async with world.db() as db:
            row1 = await db.get(FeeInvoice, uuid.UUID(inv1_id))
            row2 = await db.get(FeeInvoice, uuid.UUID(inv2_id))
            assert row1 is not None and row1.status == "partial" and row1.paid_paisa == 200_000
            assert row2 is not None and row2.status == "paid" and row2.paid_paisa == 300_000

        # FP10: Finance Analytics
        analytics = await owner.get(f"{base}/finance/analytics", params={"period_key": period_key})
        assert analytics.status_code == 200, analytics.text
        adata = analytics.json()
        assert adata["summary"]["total_billed_paisa"] == 600_000
        assert adata["summary"]["confirmed_collection_paisa"] == 500_000
        assert adata["summary"]["outstanding_fees_paisa"] == 100_000
        assert adata["summary"]["fully_paid_students"] == 1
        assert adata["summary"]["partially_paid_students"] == 1

        # FP11: Bank Statement CSV Import (combined sibling auto-match, dry-run, import, duplicate detection, amount-checked manual match)
        csv_payload = (
            "date,reference,amount\n"
            f"{TODAY.isoformat()},SIB-TX-777,5000\n"
            f"{TODAY.isoformat()},UNMATCHED-999,1500\n"
        )
        dry = await owner.post(
            f"{base}/finance/settlements/import-csv",
            json={
                "csv_text": csv_payload,
                "date_col": "date",
                "ref_col": "reference",
                "amount_col": "amount",
                "amount_in_rupees": True,
                "dry_run": True,
            },
        )
        assert dry.status_code == 200, dry.text
        assert dry.json()["dry_run"] is True
        assert dry.json()["imported_count"] == 0
        assert dry.json()["matched_count"] == 1
        assert dry.json()["unmatched_count"] == 1

        imp = await owner.post(
            f"{base}/finance/settlements/import-csv",
            json={
                "csv_text": csv_payload,
                "date_col": "date",
                "ref_col": "reference",
                "amount_col": "amount",
                "amount_in_rupees": True,
                "dry_run": False,
            },
        )
        assert imp.status_code == 200, imp.text
        assert imp.json()["imported_count"] == 2
        assert imp.json()["matched_count"] == 1
        assert imp.json()["unmatched_count"] == 1

        dup = await owner.post(
            f"{base}/finance/settlements/import-csv",
            json={
                "csv_text": csv_payload,
                "date_col": "date",
                "ref_col": "reference",
                "amount_col": "amount",
                "amount_in_rupees": True,
                "dry_run": False,
            },
        )
        assert dup.status_code == 200, dup.text
        assert dup.json()["duplicate_count"] == 2
        assert dup.json()["imported_count"] == 0

        # FIX03: Duplicate transaction reference on manual collection returns 409
        dup_manual = await owner.post(
            f"{base}/finance/payments",
            json={
                "student_id": s1_id,
                "payment_method": "bank_transfer",
                "receiving_account_id": acc_id,
                "amount_paisa": 100_000,
                "payment_date": TODAY.isoformat(),
                "reference": "SIB-TX-777",
            },
        )
        assert dup_manual.status_code == 409

        # FIX02: Manual match with mismatched amount requires exception_reason and cannot re-match
        lines = (await owner.get(f"{base}/finance/settlements")).json()
        unmatched = next(line for line in lines if line["reference"] == "UNMATCHED-999")
        # payment_id is already matched by SIB-TX-777 or has different amount -> 409/422 without override
        bad_match = await owner.post(
            f"{base}/finance/settlements/{unmatched['id']}/match",
            json={"payment_id": payment_id},
        )
        assert bad_match.status_code in (409, 422)
