"""Every approval area from sending to deciding, over HTTP against a disposable database."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import func, select, update
from tests.test_exam_results_live import exam, signed_in
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.approvals.models import ApprovalRequest
from app.modules.exams.models import ResultSnapshot
from app.modules.files.models import AuditEvent
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.platform.models import Plan, Subscription
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, User

PRINCIPAL = {"role_code": "principal", "permission_key": "setup.manage"}
OWNER = {"role_code": "owner", "permission_key": "setup.manage"}


class Desk:
    """The owner (office.c), a principal (t2) and a teacher (t1) of one school."""

    def __init__(self, world, office, e) -> None:  # noqa: F811
        self.world, self.office, self.e, self.base = world, office, e, office.base
        self.ids, self.student = office.school.ids, e.student

    async def send(self, c, method: str, path: str, body=None, status=200):
        r = await c.request(method, f"{self.base}{path}", json=body)
        assert r.status_code == status, f"{method} {path}: {r.status_code} {r.text}"
        return r.json() if status < 300 else r.json()["detail"]

    async def rule(self, domain: str, *steps, self_ok=False, status=201):
        body = {
            "domain": domain, "name": f"{domain} rule", "mode": "direct" if len(steps) == 1 else "multi_stage",
            "allow_self_approval": self_ok, "expiry_hours": 72,
            "steps": [{"step_order": n, **step} for n, step in enumerate(steps, 1)],
        }  # fmt: skip
        return await self.send(self.office.c, "POST", "/approval-policies", body, status)

    async def requests(self, c, domain: str = "") -> list[dict]:
        rows = await self.send(c, "GET", "/approval-requests")
        return [r for r in rows if not domain or r["domain"] == domain]

    async def one(self, c, domain: str) -> dict:
        rows = await self.requests(c, domain)
        assert len(rows) == 1, rows
        return rows[0]

    async def decide(self, c, req: dict, decision="approved", comment="", status=200):
        body = {
            "decision": decision, "expected_target_version": req["target_version"],
            "expected_step": req["current_step"], "comment": comment,
        }  # fmt: skip
        return await self.send(c, "POST", f"/approval-requests/{req['id']}/decide", body, status)

    async def audits(self, action: str) -> int:
        async with self.world.db() as db:
            return await db.scalar(
                select(func.count()).select_from(AuditEvent).where(
                    AuditEvent.school_id == uuid.UUID(self.office.school.sid), AuditEvent.action == action
                )
            )  # fmt: skip


@asynccontextmanager
async def desk(world, office):  # noqa: F811
    """Yields the desk with the principal and the teacher signed in."""
    d = Desk(world, office, await exam(world, office))
    sid = uuid.UUID(office.school.sid)
    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == sid))
        plan = await db.get(Plan, current.plan_id)
        plan.included_modules = [*plan.included_modules, "billing"]
        member = await db.scalar(
            select(Membership).join(User, User.id == Membership.user_id)
            .where(Membership.school_id == sid, User.full_name == "t2")
        )  # fmt: skip
        role = await db.scalar(select(Role.id).where(Role.school_id == sid, Role.code == "principal"))
        grant = await db.scalar(select(RoleGrant).where(RoleGrant.school_id == sid, RoleGrant.membership_id == member.id))
        grant.role_id = role
        cashier = await db.scalar(select(Role.id).where(Role.school_id == sid, Role.code == "accountant"))
        db.add(RoleGrant(school_id=sid, membership_id=member.id, role_id=cashier))
        await db.commit()
    async with world.client() as principal, world.client() as teacher:
        await signed_in(office.school, principal, "t2")
        await signed_in(office.school, teacher, "t1")
        yield d, principal, teacher


async def ready(d: Desk) -> None:
    await d.e.weigh(50, 50)
    await d.e.mark(0, 70)
    await d.e.mark(1, 80)


async def test_results_are_approved_from_the_approvals_page(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        await ready(d)
        # Submitted while nothing was connected: exactly the state the school was stuck in.
        old = await d.e.submit(teacher)
        assert await d.requests(principal) == []
        setup = await d.send(principal, "GET", "/approval-setup")
        assert setup["waiting_without_rule"] == {"results": 1}
        assert {r["role_code"]: r["people"] for r in setup["roles"]}["principal"] == ["t2"]
        async with world.db() as db:
            assert await db.scalar(select(func.count()).select_from(ApprovalRequest).where(
                ApprovalRequest.school_id == uuid.UUID(office.school.sid))) == 0  # fmt: skip

        await d.rule("results", PRINCIPAL)
        req = await d.one(principal, "results")
        await asyncio.gather(*(d.requests(principal) for _ in range(4)))
        assert (await d.one(principal, "results"))["id"] == req["id"], "looking again must not open another one"
        assert (req["target_id"], req["requester_name"], req["status"]) == (old["id"], "t1", "pending")
        assert "Sarim Khan" in req["title"] and "First Term 2027" in req["title"]
        facts = {f["label"]: f["value"] for f in req["facts"]}
        assert facts["Class"] == "Grade 7 - Section A" and facts["Result"].startswith("75")
        assert facts["Mathematics"].startswith("70") and facts["Teacher comment"] == "Works hard"
        assert [(s["role_name"], s["approver_names"], s["state"]) for s in req["stages"]] == [("Principal", ["t2"], "current")]
        assert req["can_decide"] and not req["can_return"]

        # The owner is not the chosen approver, on this page or on the results page.
        assert not (await d.one(office.c, "results"))["can_decide"]
        assert "Principal" in await d.decide(office.c, req, status=403)
        assert "Principal" in await d.send(office.c, "POST", f"/results/{old['id']}/approve", {}, 403)
        assert (await d.one(teacher, "results"))["sent_by_me"]
        await d.decide(teacher, req, status=403)
        assert "reason" in await d.decide(principal, req, "rejected", status=422)

        # Sending the same result twice opens nothing new. Changed marks replace the waiting one.
        assert "already waiting" in await d.e.submit(teacher, status=409)
        await d.e.mark(1, 90)
        assert "changed" in (await d.decide(principal, req, status=409)).lower()
        assert (await d.one(principal, "results"))["status"] == "pending", "a refused decision leaves nothing behind"
        new = await d.e.submit(teacher)
        rows = await d.requests(principal, "results")
        assert [(r["target_id"], r["status"]) for r in rows] == [(new["id"], "pending"), (old["id"], "cancelled")]
        await d.send(principal, "POST", f"/results/{old['id']}/approve", {}, 409)

        assert await d.decide(principal, rows[0], "rejected", "Check Urdu")
        row = (await d.e.row())["snapshot"]
        assert (row["status"], row["review_comment"]) == ("rejected", "Check Urdu")
        third = await d.e.submit(teacher)
        waiting = (await d.requests(principal, "results"))[0]
        done = await d.decide(principal, waiting)
        assert (done["status"], done["stages"][0]["decided_by"]) == ("approved", "t2")
        assert "already approved" in await d.decide(principal, waiting, status=409)
        assert (await d.e.row())["snapshot"]["status"] == "approved"
        await d.send(principal, "POST", f"/results/{third['id']}/publish")
        assert await d.audits("exams.result_snapshot.approved") == 1
        assert await d.audits("approval_request.rejected") == 1


async def test_two_stages_and_self_approval(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        await d.rule("expense", PRINCIPAL, PRINCIPAL, status=422)
        await d.rule("expense", {"role_code": "teacher", "permission_key": "setup.manage"}, status=422)
        await d.rule("expense", PRINCIPAL, OWNER)

        account = await d.send(
            office.c, "POST", "/finance/funding-accounts", {"account_type": "cash", "name": "Repairs"}, 201
        )
        await d.send(
            office.c, "POST", "/finance/funds",
            {"entry_type": "opening_balance", "financial_account_id": account["id"],
             "amount_paisa": 3_000_000, "entry_date": str(TODAY), "description": "Repairs budget"}, 201,
        )

        async def spend(c, amount: int) -> dict:
            body = {"entry_date": str(TODAY), "entry_type": "expense", "category": "repairs",
                    "financial_account_id": account["id"], "amount_paisa": amount, "description": f"Repair {amount}"}  # fmt: skip
            return await d.send(c, "POST", "/finance/cashbook", body)

        async def book() -> dict:
            return await d.send(office.c, "GET", f"/finance/cashbook?period_key={TODAY:%Y-%m}")

        assert (await spend(principal, 500_000))["status"] == "posted"  # small ones post at once
        assert await d.requests(principal) == []
        # The principal sent it, so may not decide the first stage, and the owner may not jump the queue.
        mine = await spend(principal, 600_000)
        req = await d.one(principal, "expense")
        assert "PKR 6,000" in req["title"] and req["total_steps"] == 2
        assert "someone else" in req["cannot_decide_reason"]
        await d.decide(principal, req, status=403)
        await d.send(office.c, "POST", f"/finance/cashbook/{mine['id']}/approve", status=403)

        theirs = await spend(office.c, 700_000)
        req = next(r for r in await d.requests(principal, "expense") if r["target_id"] == theirs["id"])
        # The module's own button is the same decision: the first of two.
        half = await d.send(principal, "POST", f"/finance/cashbook/{theirs['id']}/approve", status=200)
        assert half["status"] == "pending_approval"
        assert "Refresh" in await d.decide(principal, req, status=409)
        now = next(r for r in await d.requests(office.c, "expense") if r["id"] == req["id"])
        assert [s["state"] for s in now["stages"]] == ["approved", "current"]
        await d.decide(office.c, now, status=403)  # the owner sent it
        assert (await book())["pending_expenses_paisa"] == 1_300_000

        # One person doing both jobs is possible only when the school says so.
        await d.rule("expense", PRINCIPAL, OWNER, self_ok=True)
        last = await spend(principal, 800_000)
        req = next(r for r in await d.requests(principal, "expense") if r["target_id"] == last["id"])
        first = await d.decide(principal, req)
        assert (first["status"], first["current_step"]) == ("pending", 2)
        assert (await d.decide(office.c, first))["status"] == "approved"
        got = await book()
        assert got["total_expenses_paisa"] == 1_300_000 and got["pending_expenses_paisa"] == 1_300_000
        assert await d.audits("finance.cashbook.approved") == 1

        # Requests left under the replaced rule can be sent again under the new one, once.
        stuck = next(r for r in await d.requests(principal, "expense") if r["target_id"] == mine["id"])
        assert stuck["can_resubmit"]
        fresh = await d.send(principal, "POST", f"/approval-requests/{stuck['id']}/resubmit")
        assert fresh["can_decide"] and fresh["id"] != stuck["id"]
        await d.send(principal, "POST", f"/approval-requests/{stuck['id']}/resubmit", status=409)
        await d.decide(principal, fresh, "rejected", "Too costly")
        entry = next(e for e in (await book())["entries"] if e["id"] == mine["id"])
        assert entry["status"] == "rejected"
        assert (await book())["total_expenses_paisa"] == 1_300_000


async def test_discounts_leave_and_expiry(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher), world.client() as parent:
        # Without a rule a discount still counts at once, as before.
        gift = {"student_id": d.student, "concession_type": "sibling", "amount_paisa": 50_000, "reason": "Two brothers"}
        assert (await d.send(office.c, "POST", "/finance/concessions", gift))["status"] == "approved"
        await d.rule("discount", PRINCIPAL)
        await d.rule("leave", PRINCIPAL)
        gift["amount_paisa"] = 90_000
        codes = await asyncio.gather(
            *(office.c.post(f"{d.base}/finance/concessions", json={**gift, "status": "approved"}) for _ in range(3))
        )
        assert sorted(r.status_code for r in codes) == [200, 409, 409]
        req = await d.one(principal, "discount")
        assert "PKR 900" in req["title"] and req["requester_name"] == "Owner"
        await d.decide(principal, req)
        listed = await d.send(office.c, "GET", "/finance/concessions")
        assert {c["amount_paisa"]: c["status"] for c in listed} == {50_000: "approved", 90_000: "approved"}

        # Staff leave: no longer lost, refused leave changes nothing, approved leave is shown but is not attendance.
        ask = {"staff_id": d.ids["t1"], "leave_type": "casual", "start_date": str(TODAY), "end_date": str(TODAY), "reason": "Unwell"}  # fmt: skip
        await d.send(office.c, "POST", "/staff-ops/leave-requests", ask)
        await d.send(office.c, "POST", "/staff-ops/leave-requests", ask, 409)
        req = await d.one(principal, "leave")
        assert req["title"] == "Casual leave for Teacher t1"
        await d.decide(principal, req, "rejected", "Exam day")
        assert (await d.send(office.c, "GET", "/staff-ops/leave-requests"))[0]["status"] == "rejected"
        again = await d.send(office.c, "POST", "/staff-ops/leave-requests", ask)
        await d.send(office.c, "POST", f"/staff-ops/leave-requests/{again['id']}/approve", status=403)
        ok = await d.send(principal, "POST", f"/staff-ops/leave-requests/{again['id']}/approve")
        assert ok["status"] == "approved"
        assert await d.send(office.c, "GET", "/staff-ops/attendance") == []
        day = await d.send(office.c, "GET", "/staff-ops/attendance/day")
        assert {r["full_name"]: r["leave_type"] for r in day["rows"]}["Teacher t1"] == "casual"
        gone = await d.send(office.c, "POST", "/staff-ops/leave-requests", {**ask, "start_date": str(TODAY + timedelta(2)), "end_date": str(TODAY + timedelta(2))})  # fmt: skip
        await d.send(office.c, "POST", f"/staff-ops/leave-requests/{gone['id']}/cancel")
        assert {r["target_id"]: r["status"] for r in await d.requests(principal, "leave")}[gone["id"]] == "cancelled"

        # A parent asks for their child's leave and sees only their own request.
        async with world.db() as db:
            link = await db.scalar(select(StudentGuardianLink).where(StudentGuardianLink.student_id == uuid.UUID(d.student)))
            guardian = await db.get(Guardian, link.guardian_id)
            link.is_verified = True
            gid, email = str(guardian.id), guardian.email
            await db.commit()
        assert (await accept(parent, await office.invite(gid))).status_code == 201
        await parent.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": office.school.sid, "context_type": "guardian"})
        body = {"starts_on": str(TODAY), "ends_on": str(TODAY + timedelta(1)), "reason": "Wedding"}
        leave = await d.send(parent, "POST", f"/family/children/{d.student}/leave-requests", body, 201)
        await d.send(parent, "POST", f"/family/children/{d.student}/leave-requests", body, 409)
        [seen] = await d.requests(parent)
        assert seen["target_id"] == leave["id"] and not seen["can_decide"]
        await d.decide(parent, seen, status=403)
        assert (await parent.get(f"{d.base}/approval-setup")).status_code == 403

        # Too late: it is not decided, it does not stay hidden, and it can be sent again.
        async with world.db() as db:
            await db.execute(update(ApprovalRequest).where(ApprovalRequest.id == uuid.UUID(seen["id"]))
                             .values(expires_at=datetime.now(timezone.utc) - timedelta(hours=1)))  # fmt: skip
            await db.commit()
        late = next(r for r in await d.requests(principal, "leave") if r["id"] == seen["id"])
        assert (late["status"], late["can_decide"], late["can_resubmit"]) == ("expired", False, True)
        assert "time" in await d.decide(principal, late, status=409)
        await d.send(teacher, "POST", f"/approval-requests/{seen['id']}/resubmit", status=403)
        fresh = await d.send(principal, "POST", f"/approval-requests/{seen['id']}/resubmit")
        assert fresh["requester_name"] == seen["requester_name"]
        await d.decide(principal, fresh)
        rows = await d.send(office.c, "GET", "/leave-requests")
        assert [r["status"] for r in rows if r["id"] == leave["id"]] == ["approved"]


@patch("app.modules.notifications.service.portal_release_time", new=lambda now, *_: now)
async def test_attendance_changes_and_announcements(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        await d.rule("attendance_change", PRINCIPAL)
        rule = await d.rule("announcement", PRINCIPAL)
        reg_url = f"/sections/{d.ids['a']}/registers/{TODAY}"
        roster = await d.send(office.c, "GET", reg_url)
        enr = roster["enrolments"][0]["enrolment_id"]
        sent = await d.send(office.c, "POST", "/registers/submit", {
            "section_id": d.ids["a"], "date": str(TODAY), "roster_version": roster["roster_version"],
            "expected_version": 0, "marks": [{"enrolment_id": enr, "status": "A"}],
        }, 201)  # fmt: skip
        fix = {"expected_version": sent["version"], "reason": "Came late", "changes": [{"enrolment_id": enr, "status": "P"}]}
        url = f"/registers/{sent['id']}/corrections"
        got = await d.send(office.c, "POST", url, fix)
        assert got["pending_approval"] and got["counts"] == {"A": 1}
        alerts = "/notifications/deliveries"
        assert [r["purpose"] for r in await d.send(principal, "GET", alerts)] == ["attendance.portal_absence"]
        assert "already waiting" in await d.send(office.c, "POST", url, fix, 409)
        req = await d.one(principal, "attendance_change")
        assert "Absent → Present" in [f["value"] for f in req["facts"] if f["label"].startswith("Sarim Khan")]
        await d.send(office.c, "POST", f"{url}/{got['revision_id']}/approve", status=403)
        await d.decide(principal, req, "rejected", "He was absent")
        assert (await d.send(office.c, "GET", reg_url))["enrolments"][0]["current_status"] == "A"
        got = await d.send(office.c, "POST", url, fix)
        done = await d.send(principal, "POST", f"{url}/{got['revision_id']}/approve")
        assert not done["pending_approval"] and done["counts"] == {"P": 1}
        assert [r["purpose"] for r in await d.send(principal, "GET", alerts)] == [
            "attendance.portal_correction", "attendance.portal_absence",
        ]

        # Nobody but the writers sees an announcement before it is approved.
        note = {"title": "Sports day", "body": "On Friday"}
        circ = await d.send(principal, "POST", "/circulars", note, 201)
        assert circ["status"] == "pending_approval"
        assert await d.send(teacher, "GET", "/circulars") == []
        assert len(await d.send(principal, "GET", "/circulars")) == 1
        request = await d.one(office.c, "announcement")
        await d.decide(principal, request, status=403)
        await d.decide(office.c, request, "rejected", "Wrong day")
        await d.send(principal, "PATCH", f"/circulars/{circ['id']}", {"title": "Sports day", "body": "On Monday"})
        waiting = next(r for r in await d.requests(office.c, "announcement") if r["status"] == "pending")
        await d.decide(office.c, waiting)
        assert [c["body"] for c in await d.send(teacher, "GET", "/circulars")] == ["On Monday"]
        # Changed wording waits while parents keep the approved one.
        edit = {"title": "Sports day", "body": "On Tuesday"}
        assert (await d.send(principal, "PATCH", f"/circulars/{circ['id']}", edit))["change_waiting"]
        assert [c["body"] for c in await d.send(teacher, "GET", "/circulars")] == ["On Monday"]
        await d.send(principal, "PATCH", f"/circulars/{circ['id']}", {**edit, "body": "On Sunday"}, 409)
        waiting = next(r for r in await d.requests(office.c, "announcement") if r["status"] == "pending")
        facts = {f["label"]: f["value"] for f in waiting["facts"]}
        assert (facts["Message"], facts["Message now"]) == ("On Tuesday", "On Monday")
        await d.decide(office.c, waiting)
        assert [(c["body"], c["version"]) for c in await d.send(teacher, "GET", "/circulars")] == [("On Tuesday", 3)]
        direct = await d.send(office.c, "POST", "/circulars", note, 201)
        assert direct["status"] == "published"
        pending = await d.send(principal, "POST", "/circulars", note, 201)
        url = f"/circulars/{pending['id']}"
        assert (await d.send(office.c, "PATCH", url, note))["status"] == "published"
        assert (await d.send(principal, "PATCH", url, edit))["change_waiting"]
        revised = await d.send(office.c, "PATCH", url, {"body": "New date"})
        assert revised["body"] == "New date" and not revised["change_waiting"]
        assert not any(r["status"] == "pending" for r in await d.requests(office.c, "announcement"))
        draft = await d.send(office.c, "POST", "/circulars", {**note, "draft": True}, 201)
        assert (await d.send(office.c, "PATCH", f"/circulars/{draft['id']}", note))["status"] == "published"
        await d.send(principal, "POST", f"/approval-policies/{rule['id']}/turn-off", None, 403)
        settings = {
            "domain": "announcement", "name": "Staff circulars", "mode": "direct",
            "steps": [{"step_order": 1, **PRINCIPAL}], "principal_requires_owner": False,
        }
        await d.send(principal, "POST", "/approval-policies", settings, 403)
        rule = await d.send(office.c, "POST", "/approval-policies", settings, 201)
        assert (await d.send(principal, "POST", "/circulars", note, 201))["status"] == "published"
        # With the rule off, announcements go out at once again.
        await d.send(office.c, "POST", f"/approval-policies/{rule['id']}/turn-off")
        assert (await d.send(office.c, "POST", "/circulars", {**note, "title": "Holiday"}, 201))["status"] == "published"


async def test_each_person_sees_only_what_concerns_them(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        await ready(d)
        await d.rule("results", PRINCIPAL)
        await d.e.submit(office.c)
        assert await d.requests(teacher) == []
        assert (await teacher.get(f"{d.base}/approval-setup")).status_code == 403
        assert "approvals" not in [m["key"] for m in (await d.send(teacher, "GET", "/context"))["menu_items"]]
        # A principal of another campus only cannot see or decide it.
        sid = uuid.UUID(office.school.sid)
        async with world.db() as db:
            other = Campus(school_id=sid, code="north", name="North")
            db.add(other)
            await db.flush()
            role = select(Role.id).where(Role.school_id == sid, Role.code == "principal").scalar_subquery()
            await db.execute(update(RoleGrant).where(RoleGrant.school_id == sid, RoleGrant.role_id == role)
                             .values(campus_id=other.id))  # fmt: skip
            await db.commit()
        [req] = await d.requests(office.c, "results")
        assert req["stages"][0]["approver_names"] == []
        assert await d.requests(principal) == []
        await d.decide(principal, req, status=403)
        # Another school sees nothing and cannot touch it by its id.
        async with world.operator() as op:
            far = await make_school(world, op, starts=TODAY, ends=TODAY + timedelta(days=90))
        async with world.client() as stranger:
            await signed_in(far, stranger, "owner")
            assert (await stranger.get(f"/schools/{far.sid}/approval-requests")).json() == []
            body = {"decision": "approved", "expected_target_version": 1, "expected_step": 1}
            r = await stranger.post(f"/schools/{far.sid}/approval-requests/{req['id']}/decide", json=body)
            assert r.status_code == 404
            r = await stranger.get(f"{d.base}/approval-requests")
            assert r.status_code in (403, 404)
        async with world.db() as db:
            assert await db.scalar(select(ResultSnapshot.status).where(ResultSnapshot.school_id == sid)) == "submitted"


async def test_admission_goes_through_two_stages_and_can_be_sent_back(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        body = {"name": "Ayesha Noor", "phone": "+923001234567", "consent": True, "form_version": 0, "answers": {}}
        r = await office.c.post(f"{d.base}/applications", json=body, headers={"Idempotency-Key": uuid.uuid4().hex})
        assert r.status_code == 200, r.text

        async def row() -> dict:
            return (await d.send(office.c, "GET", "/applications"))["items"][0]

        async def ask(status=204):
            now = await row()
            r = await office.c.post(f"{d.base}/applications/{now['id']}/review", json={"expected_version": now["version"]})
            assert r.status_code == status, r.text

        await ask(404)  # nobody was chosen to approve admissions
        await d.rule("admissions", PRINCIPAL, OWNER, self_ok=True)
        await ask()
        await ask(409)
        req = await d.one(principal, "admissions")
        assert req["title"] == "Admission of Ayesha Noor" and req["can_return"]
        assert await d.requests(teacher) == []
        await d.decide(teacher, req, status=403)
        await d.decide(principal, req, "returned", "Phone is wrong")
        assert (await row())["status"] == "returned"
        await ask()
        req = next(r for r in await d.requests(principal, "admissions") if r["status"] == "pending")
        req = await d.decide(principal, req)
        assert (await row())["status"] == "pending", "one of two approvals is not enough"
        await d.decide(principal, req, status=403)
        assert (await d.decide(office.c, req))["status"] == "approved"
        now = await row()
        assert now["status"] == "approved"
        admit = {"expected_version": now["version"], "admission_no": "ADM-9", "section_id": d.ids["b"],
                 "starts_on": str(TODAY), "roll_no": "1"}  # fmt: skip
        assert (await d.send(office.c, "POST", f"/applications/{now['id']}/admit", admit))["student_id"]
        assert (await row())["status"] == "admitted"
