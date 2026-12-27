"""Fee challans from the billing run to the printed page, against a disposable database."""

import uuid
from datetime import date

from sqlalchemy import select
from tests.test_documents_live import logo, pupil, words
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.platform.models import Plan, Subscription


async def test_challan_prints_the_bill_and_follows_payments(world, office) -> None:  # noqa: F811
    student = await pupil(world, office)
    fees = f"{office.base}/finance"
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

    async def send(method: str, path: str, body: dict | None = None):
        r = await office.c.request(method, path, json=body)
        assert r.status_code in (200, 201), f"{path}: {r.status_code} {r.text}"
        return r

    for name, amount in (("Monthly Tuition Fee", 400_000), ("Library Fee", 20_000)):
        rule = {"name": name, "category": "tuition", "amount_paisa": amount, "effective_from": "2026-01-01"}
        await send("POST", f"{fees}/rules", rule)
    for month in ("2027-04", "2027-05"):
        run = {"period_key": month, "due_date": f"{month}-10", "dry_run": False}
        await send("POST", f"{fees}/billing-runs", run)
    bills = {i["period_key"]: i["id"] for i in (await send("GET", f"{fees}/invoices")).json()}

    async def challan(month: str) -> str:
        r = await send("GET", f"{fees}/invoices/{bills[month]}/challan.pdf")
        assert r.headers["content-type"] == "application/pdf"
        return words(r.content)

    seen = await challan("2027-05")
    for text in ("May 2027", "10 May 2027", "Sarim Khan", "Khan Baba", "Monthly Tuition Fee", "Library Fee"):
        assert seen.count(text) >= 3, text
    assert "Unpaid from earlier challans" in seen and "PKR 8,400" in seen

    # Paying April settles the earlier amount, so May must not ask for it again.
    pay = {"student_id": student, "receipt_number": "R-1", "payment_method": "cash", "payment_date": str(date.today())}
    await send("POST", f"{fees}/payments", {**pay, "amount_paisa": 420_000})
    assert "PAID" in await challan("2027-04")
    seen = await challan("2027-05")
    assert "Unpaid from earlier" not in seen and "PKR 4,200" in seen

    template = {
        "doc_type": "challan", "name": "Challan", "header_text": "Light School Attock", "logo_url": await logo(office),
        "body_wording": "Pay at Sample Bank, account 0000-1111",
    }  # fmt: skip
    await send("POST", f"{office.base}/documents/templates", template)
    seen = await challan("2027-05")
    assert "account 0000-1111" in seen and "Attock" in seen.title()
    async with world.client() as stranger:
        r = await stranger.get(f"{fees}/invoices/{bills['2027-05']}/challan.pdf")
        assert r.status_code in (401, 403)
