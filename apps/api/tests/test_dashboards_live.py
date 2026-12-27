"""Every dashboard number is computed from the school's own rows in PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from tests.test_homework_imports_live import assign, enrol
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school, school  # noqa: F401

from app.modules.admissions.models import Application, Enquiry, Intake
from app.modules.documents.models import IssuedDocument
from app.modules.finance.models import BankSettlementLine, CashbookEntry, FeeInvoice
from app.modules.students.models import Enrolment
from app.modules.tenancy.models import User

TODAY = date.today()
PERIOD = TODAY.strftime("%Y-%m")


async def add_office_rows(world, school) -> None:  # noqa: F811
    """One row that counts for each number, next to rows that must not count."""
    sid = uuid.UUID(school.sid)
    async with world.db() as db:
        user = await db.scalar(select(User.id).where(User.email == f"owner-{school.slug}@example.test"))
        enrolment = (await db.scalars(select(Enrolment).where(Enrolment.school_id == sid))).first()
        for stage in ("new", "applied", "enrolled"):
            db.add(
                Enquiry(
                    school_id=sid, identity_key=stage, name=stage, phone="1", consent=True, stage=stage
                )
            )
        intake = Intake(
            school_id=sid,
            actor="t",
            operation="t",
            key=uuid.uuid4(),
            source="web",
            digest="d",
            origin="o",
            created_at=datetime.now(timezone.utc),
        )
        db.add(intake)
        await db.flush()
        db.add(
            Application(
                school_id=sid,
                reference=intake.id,
                name="Applicant",
                phone="1",
                consent=True,
                definition={},
                answers={},
                review_at=datetime.now(timezone.utc),
            )
        )
        for n, (status, net, paid) in enumerate(
            [("issued", 50_000, 0), ("partial", 30_000, 10_000), ("paid", 9_000, 9_000), ("void", 7_000, 0)]
        ):
            db.add(
                FeeInvoice(
                    school_id=sid,
                    student_id=enrolment.student_id,
                    enrolment_id=enrolment.id,
                    invoice_number=f"INV-{n}",
                    period_key=f"2020-0{n + 1}",
                    due_date=TODAY,
                    subtotal_paisa=net,
                    discount_paisa=0,
                    net_amount_paisa=net,
                    paid_paisa=paid,
                    prior_arrears_paisa=0,
                    status=status,
                )
            )
        last_year = TODAY - timedelta(days=400)
        for kind, amount, status, day in [
            ("receipt", 10_000, "posted", TODAY),
            ("other_income", 2_000, "posted", TODAY),
            ("expense", 3_000, "posted", TODAY),
            ("refund", 500, "posted", TODAY),
            ("expense", 4_000, "pending_approval", TODAY),
            ("receipt", 90_000, "reversed", TODAY),
            ("receipt", 70_000, "posted", last_year),
        ]:
            db.add(
                CashbookEntry(
                    school_id=sid,
                    entry_date=day,
                    entry_type=kind,
                    category="test",
                    amount_paisa=amount,
                    description="test",
                    status=status,
                    created_by_user_id=user,
                )
            )
        for match in ("matched", "unmatched"):
            db.add(
                BankSettlementLine(
                    school_id=sid,
                    settlement_date=TODAY,
                    reference=match,
                    amount_paisa=1,
                    match_status=match,
                )
            )
        for status in ("issued", "draft", "revoked"):
            db.add(
                IssuedDocument(
                    school_id=sid,
                    doc_type="certificate",
                    document_number=f"{school.slug}-{status}",
                    subject_type="student",
                    subject_id=enrolment.student_id,
                    subject_name="Pupil",
                    header_snapshot="h",
                    signature_snapshot="s",
                    pdf_bytes=b"x",
                    status=status,
                    issued_by_user_id=user,
                )
            )
        await db.commit()


async def test_dashboard_numbers_match_the_school_records(world, school) -> None:  # noqa: F811
    await assign(world, school, "a")
    for _ in range(5):
        await enrol(world, school, "a", TODAY)
    await add_office_rows(world, school)
    base = f"/schools/{school.sid}"
    async with world.client() as t1, world.client() as owner:
        await school.sign_in(t1, "t1")
        await school.sign_in(owner, "owner")
        before = (await owner.get(f"{base}/dashboards/owner")).json()
        assert before["attendance_present_today"] == 0

        roster = (await t1.get(f"{base}/sections/{school.ids['a']}/registers/{TODAY}")).json()
        pupils = roster["enrolments"]
        # Present, late and half-day pupils came to school; absent and on-leave did not.
        r = await t1.post(
            f"{base}/registers/submit",
            json={
                "section_id": school.ids["a"],
                "date": TODAY.isoformat(),
                "roster_version": roster["roster_version"],
                "expected_version": 0,
                "marks": [
                    {
                        "enrolment_id": p["enrolment_id"],
                        "status": status,
                        "minutes_late": 5 if status == "L" else None,
                        "reason": "test",
                    }
                    for p, status in zip(pupils, ("P", "L", "H", "A", "LV"), strict=True)
                ],
            },
        )
        assert r.status_code == 201, r.text

        got = (await owner.get(f"{base}/dashboards/owner", params={"period_key": PERIOD})).json()
        assert got["active_enrolments"] == 5
        assert got["attendance_present_today"] == 3
        assert got["pending_admissions"] == 1
        assert got["outstanding_dues_paisa"] == 70_000
        assert got["net_paisa"] == 10_000 + 2_000 - 3_000 - 500
        assert [(c["campus_name"], c["net_paisa"]) for c in got["campus_breakdown"]] == [
            ("School-Wide", 8_500)
        ]
        assert (await owner.get(f"{base}/dashboards/reception")).json() == {
            "open_enquiries": 2,
            "pending_admissions": 1,
            "issued_documents_count": 1,
        }
        assert (
            await owner.get(f"{base}/dashboards/accounts", params={"period_key": PERIOD})
        ).json() == {
            "period_key": PERIOD,
            "total_collections_paisa": 10_000,
            "outstanding_dues_paisa": 70_000,
            "pending_expense_approvals": 1,
            "unmatched_bank_settlements": 1,
        }

        # The weekly student summary reads the same marks.
        monday = TODAY - timedelta(days=TODAY.weekday())
        for index, expected in ((0, (1, 0)), (3, (0, 1))):
            r = await owner.post(
                f"{base}/planning/weekly-summaries/draft",
                json={"student_id": pupils[index]["student_id"], "week_start": monday.isoformat()},
            )
            assert r.status_code == 200, r.text
            m = r.json()["deterministic_metrics_json"]
            assert (m["attendance_present"], m["attendance_absent"]) == expected


async def test_another_schools_records_do_not_appear(world, school) -> None:  # noqa: F811
    await enrol(world, school, "a", TODAY)
    await add_office_rows(world, school)
    async with world.operator() as op:
        other = await make_school(world, op, starts=TODAY, ends=TODAY + timedelta(days=300))
    base = f"/schools/{other.sid}/dashboards"
    async with world.client() as owner:
        await other.sign_in(owner, "owner")
        for page in ("owner", "reception", "accounts"):
            data = (await owner.get(f"{base}/{page}")).json()
            assert not any(v for v in data.values() if isinstance(v, (int, list))), data
        assert (await owner.get(f"/schools/{school.sid}/dashboards/owner")).status_code in (403, 404)
