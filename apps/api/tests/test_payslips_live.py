"""Payroll from saved salaries to each person's own payslip, over HTTP against a disposable database."""

import uuid

from sqlalchemy import select
from tests.test_documents_live import words
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.files.models import AuditEvent


async def test_staff_see_only_their_own_posted_payslips(world, office) -> None:  # noqa: F811
    pay, ids = f"{office.base}/payroll", office.school.ids

    async def salary(staff: str, base: int):
        body = {
            "staff_id": ids[staff], "base_salary_paisa": base, "allowances_paisa": 50_000, "deductions_paisa": 10_000,
            "effective_from": "2026-12-01",
        }  # fmt: skip
        r = await office.c.post(f"{pay}/salaries", json=body)
        assert r.status_code == 200, r.text

    async def prepare() -> dict:
        r = await office.c.post(f"{pay}/runs/prepare", json={"period_key": "2026-12"})
        assert r.status_code == 200, r.text
        return r.json()

    await salary("t1", 500_000)
    run = await prepare()
    assert [p["net_pay_paisa"] for p in run["payslips"]] == [540_000]
    r = await office.c.post(f"{pay}/runs/{run['id']}/add-missing")
    assert r.status_code == 409 and "not posted" in r.json()["detail"]
    async with world.client() as t1, world.client() as t2:
        await signed_in(office.school, t1, "t1")
        await signed_in(office.school, t2, "t2")
        slip = run["payslips"][0]["id"]
        assert (await t1.get(f"{pay}/my-payslips")).json() == []
        assert (await t1.get(f"{pay}/payslips/{slip}")).status_code == 404, "hidden until posted"
        assert "DRAFT" in words((await office.c.get(f"{pay}/payslips/{slip}/pdf")).content)

        # Until it is posted, preparing again picks up a corrected salary without a second payslip.
        await salary("t1", 600_000)
        again = await prepare()
        assert again["id"] == run["id"] and [p["id"] for p in again["payslips"]] == [slip]
        assert again["total_net_paisa"] == 640_000
        assert (await office.c.post(f"{pay}/runs/{run['id']}/post")).status_code == 200

        mine = (await t1.get(f"{pay}/my-payslips")).json()
        assert [(m["period_key"], m["net_pay_paisa"]) for m in mine] == [("2026-12", 640_000)]
        menu = {m["path"] for m in (await t1.get(f"{office.base}/context")).json()["menu_items"]}
        assert "/my-payslips" in menu and "/office/payroll" not in menu
        pdf = await t1.get(f"{pay}/payslips/{slip}/pdf")
        seen = words(pdf.content)
        assert pdf.headers["cache-control"] == "no-store" and "DRAFT" not in seen
        for text in ("Teacher t1", "December 2026", "6,000", "PKR 6,400", "Six Thousand Four Hundred"):
            assert text in seen, text

        assert (await t2.get(f"{pay}/my-payslips")).json() == []
        for path in (f"payslips/{slip}", f"payslips/{slip}/pdf", "runs", "salaries"):
            assert (await t2.get(f"{pay}/{path}")).status_code == 403, path

        # Someone left out of a posted month is added; the posted payslip does not change.
        await salary("t2", 400_000)
        await salary("t1", 900_000)
        assert len((await prepare())["payslips"]) == 1, "a posted month is not worked out again"
        assert (await t2.post(f"{pay}/runs/{run['id']}/add-missing")).status_code == 403
        done = await office.c.post(f"{pay}/runs/{run['id']}/add-missing")
        assert done.status_code == 200 and done.json()["total_net_paisa"] == 640_000 + 440_000
        assert (await t2.get(f"{pay}/my-payslips")).json()[0]["net_pay_paisa"] == 440_000
        assert (await t1.get(f"{pay}/my-payslips")).json()[0]["net_pay_paisa"] == 640_000
        assert (await office.c.post(f"{pay}/runs/{run['id']}/add-missing")).status_code == 409
    async with world.db() as db:
        events = await db.scalars(select(AuditEvent.action).where(AuditEvent.school_id == uuid.UUID(office.school.sid)))
        assert "payroll.run.payslips_added" in set(events)
