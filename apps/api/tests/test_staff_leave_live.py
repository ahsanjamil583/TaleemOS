"""Staff ask for their own leave and follow it; the chosen approver decides, over HTTP."""

import asyncio
from datetime import timedelta

from sqlalchemy import select
from tests.test_approvals_live import OWNER, PRINCIPAL, desk
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.files.models import AuditEvent


def ask(first: int, last: int | None = None, kind: str = "casual") -> dict:
    # Fixed days of next year, so the yearly allowance never splits over two years.
    start = TODAY.replace(year=TODAY.year + 1, month=3, day=1)
    end = first if last is None else last
    return {"leave_type": kind, "start_date": str(start + timedelta(first)), "end_date": str(start + timedelta(end)), "reason": "Family matter"}  # fmt: skip


async def test_teacher_asks_and_follows_the_principals_decision(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        mine = "/staff-ops/my-leave"
        assert "/my-leave" in {m["path"] for m in (await d.send(teacher, "GET", "/context"))["menu_items"]}
        # Before an approver is chosen the request is kept, and joins Approvals once one is.
        first = await d.send(teacher, "POST", mine, ask(0, 1), 201)
        got = await d.send(teacher, "GET", mine)
        assert not got["approver_chosen"] and got["requests"][0]["approval"] is None
        assert {b["leave_type"]: b["remaining_days"] for b in got["balances"]} == {"casual": 12, "sick": 12, "earned": 12}
        await d.rule("leave", PRINCIPAL)
        req = await d.one(principal, "leave")
        assert (req["target_id"], req["requester_name"], req["title"]) == (first["id"], "t1", "Casual leave for Teacher t1")
        row = (await d.send(teacher, "GET", mine))["requests"][0]
        assert row["status"] == "pending" and row["approval"]["stages"][0]["approver_names"] == ["t2"]

        # Overlaps, impossible dates and too many days are refused at once, and a double click counts once.
        assert "waiting" in await d.send(teacher, "POST", mine, ask(1, 3), 409)
        await d.send(teacher, "POST", mine, ask(9, 8), 422)
        assert "Only 12 casual" in await d.send(teacher, "POST", mine, ask(20, 32), 409)
        clicks = await asyncio.gather(*(teacher.post(f"{d.base}{mine}", json=ask(5)) for _ in range(3)))
        assert sorted(r.status_code for r in clicks) == [201, 409, 409]
        # The teacher reaches nobody else's leave, and decides nothing.
        await d.send(teacher, "GET", "/staff-ops/leave-requests", status=403)
        await d.send(teacher, "POST", "/staff-ops/leave-requests", {"staff_id": d.ids["t2"], **ask(7)}, 403)
        await d.send(teacher, "POST", f"/staff-ops/leave-requests/{first['id']}/approve", status=403)
        await d.decide(teacher, req, status=403)
        assert (await d.send(principal, "GET", mine))["requests"] == []
        await d.send(principal, "POST", f"{mine}/{first['id']}/withdraw", status=404)

        await d.decide(principal, req, "rejected", "Exams that week")
        second = next(r for r in await d.requests(principal, "leave") if r["status"] == "pending")
        await d.decide(principal, second)
        rows = {r["id"]: r for r in (await d.send(teacher, "GET", mine))["requests"]}
        refused = rows[first["id"]]
        assert (refused["status"], refused["approval"]["stages"][0]["comment"]) == ("rejected", "Exams that week")
        assert rows[second["target_id"]]["status"] == "approved"
        year = TODAY.year + 1
        left = (await d.send(teacher, "GET", f"{mine}?year={year}"))["balances"][0]
        assert (left["used_days"], left["remaining_days"]) == (1, 11)
        assert "approved" in await d.send(teacher, "POST", f"{mine}/{second['target_id']}/withdraw", status=409)

        # A waiting request can be taken back, and then nobody can approve it.
        third = await d.send(teacher, "POST", mine, ask(10), 201)
        waiting = next(r for r in await d.requests(principal, "leave") if r["status"] == "pending")
        assert (await d.send(teacher, "POST", f"{mine}/{third['id']}/withdraw"))["status"] == "cancelled"
        await d.decide(principal, waiting, status=409)
        async with world.db() as db:
            actions = set(await db.scalars(select(AuditEvent.action).where(AuditEvent.target_id == third["id"])))
        assert actions == {"staff_ops.leave.requested", "staff_ops.leave.cancelled"}


async def test_nobody_approves_their_own_leave_unless_the_rule_allows_it(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        mine = "/staff-ops/my-leave"
        # No rule yet: the manager's own approve call is still refused for their own leave.
        own = await d.send(principal, "POST", mine, ask(0), 201)
        await d.send(principal, "POST", f"/staff-ops/leave-requests/{own['id']}/approve", status=403)
        await d.rule("leave", PRINCIPAL)
        req = await d.one(principal, "leave")
        assert not req["can_decide"] and req["nobody_can_decide"]
        await d.decide(principal, req, status=403)
        # Having the owner send it does not turn it into someone else's leave.
        await d.send(principal, "POST", f"{mine}/{own['id']}/withdraw")
        await d.send(office.c, "POST", "/staff-ops/leave-requests", {"staff_id": d.ids["t2"], **ask(2)})
        req = next(r for r in await d.requests(principal, "leave") if r["status"] == "pending")
        assert "for you" in req["cannot_decide_reason"] and req["requester_name"] == "Owner"
        await d.decide(principal, req, status=403)
        assert (await d.send(principal, "GET", mine))["requests"][0]["approval"]["requester_name"] == "Owner"

        # The owner as approver settles it, and a rule that allows it lets one person do both.
        await d.rule("leave", OWNER)
        await d.send(principal, "POST", mine, ask(4), 201)
        req = next(r for r in await d.requests(office.c, "leave") if r["can_decide"])
        assert not req["nobody_can_decide"]
        assert (await d.decide(office.c, req))["status"] == "approved"
        await d.rule("leave", PRINCIPAL, self_ok=True)
        await d.send(principal, "POST", mine, ask(6), 201)
        req = next(r for r in await d.requests(principal, "leave") if r["can_decide"])
        assert (await d.decide(principal, req))["status"] == "approved"
        # The owner has no staff profile, so there is no leave page and no leave to ask for.
        await d.send(office.c, "GET", mine, status=404)
        assert "/my-leave" not in {m["path"] for m in (await d.send(office.c, "GET", "/context"))["menu_items"]}
