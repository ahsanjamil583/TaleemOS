"""Staff attendance by date, leave kept apart from it, and substitutes, over HTTP."""

import asyncio
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from tests.test_approvals_live import PRINCIPAL, desk
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.staff.models import StaffProfile
from app.modules.staff_ops.models import StaffAttendanceRecord
from app.modules.tenancy.models import Campus, Membership, RoleGrant, User

DAY = "/staff-ops/attendance/day?attendance_date="
BULK = "/staff-ops/attendance/bulk"


def marks(d, day, **who) -> dict:
    return {"attendance_date": str(day), "entries": [{"staff_id": d.ids[k], "status": v} for k, v in who.items()]}


def leave(day, last=None, kind="casual") -> dict:
    return {"leave_type": kind, "start_date": str(day), "end_date": str(last or day), "reason": "Family matter"}


async def rows(d, c, day) -> dict:
    return {r["full_name"]: r for r in (await d.send(c, "GET", f"{DAY}{day}"))["rows"]}


async def test_bulk_marking_and_corrections(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        yesterday = TODAY - timedelta(1)
        assert (await rows(d, principal, TODAY))["Teacher t1"]["record"] is None
        saves = await asyncio.gather(
            *(principal.post(f"{d.base}{BULK}", json=marks(d, TODAY, t1="late", t2="present")) for _ in range(3))
        )
        assert [r.status_code for r in saves] == [200] * 3
        assert await d.audits("staff_ops.attendance.recorded") == 1, "saving again changes nothing"
        got = await rows(d, principal, TODAY)
        assert got["Teacher t1"]["record"]["status"] == "late" and got["Teacher t1"]["record"]["check_in_at"]

        # An earlier day is separate, and its arrival time is not made up.
        await d.send(principal, "POST", BULK, marks(d, yesterday, t1="present"))
        got = await rows(d, principal, yesterday)
        assert got["Teacher t1"]["record"]["check_in_at"] is None and got["Teacher t2"]["record"] is None

        # A different mark is refused for the whole list; it needs a correction with a reason.
        said = await d.send(principal, "POST", BULK, marks(d, yesterday, t2="present", t1="absent"), 409)
        assert "Teacher t1" in said and (await rows(d, principal, yesterday))["Teacher t2"]["record"] is None
        fix = f"/staff-ops/attendance/{got['Teacher t1']['record']['id']}/correct"
        await d.send(principal, "POST", fix, {"status": "absent", "reason": ""}, 422)
        assert "no approved leave" in await d.send(principal, "POST", fix, {"status": "on_leave", "reason": "Was away"}, 422)
        assert (await d.send(principal, "POST", fix, {"status": "absent", "reason": "Wrong person"}))["status"] == "absent"

        await d.send(principal, "POST", BULK, marks(d, TODAY + timedelta(1), t1="present"), 422)
        assert "No approved leave" in await d.send(principal, "POST", BULK, marks(d, yesterday, t2="on_leave"), 422)
        for method, path, body in (
            ("GET", f"{DAY}{TODAY}", None),
            ("POST", BULK, marks(d, yesterday, t2="present")),
            ("POST", fix, {"status": "present", "reason": "Please"}),
            ("GET", "/staff-ops/leave-balances/all", None),
        ):
            await d.send(teacher, method, path, body, 403)


async def test_approved_leave_is_not_attendance(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        yesterday, tomorrow = TODAY - timedelta(1), TODAY + timedelta(1)
        await d.rule("leave", PRINCIPAL)
        await d.send(principal, "POST", BULK, marks(d, yesterday, t1="absent"))
        await d.send(teacher, "POST", "/staff-ops/my-leave", leave(yesterday, tomorrow, "unpaid"), 201)
        row = (await d.send(principal, "GET", "/staff-ops/leave-requests"))[0]
        assert row["staff_name"] == "Teacher t1" and row["approval"]["stages"][0]["approver_names"] == ["t2"]
        await d.decide(principal, await d.one(principal, "leave"))

        # Only the absence already marked turned into leave. Today and tomorrow have no attendance.
        async with world.db() as db:
            stored = list(await db.scalars(select(StaffAttendanceRecord).where(
                StaffAttendanceRecord.staff_id == uuid.UUID(d.ids["t1"]))))  # fmt: skip
        assert [(r.attendance_date, r.status) for r in stored] == [(yesterday, "on_leave")]
        for day in (TODAY, tomorrow):
            seen = (await rows(d, principal, day))["Teacher t1"]
            assert seen["record"] is None and seen["leave_type"] == "unpaid"
        await d.send(principal, "POST", BULK, marks(d, TODAY, t1="on_leave"))

        # Attendance written ahead by the older version is not shown as if it had happened.
        async with world.db() as db:
            db.add(StaffAttendanceRecord(
                school_id=uuid.UUID(d.office.school.sid), staff_id=uuid.UUID(d.ids["t1"]), attendance_date=tomorrow,
                status="on_leave", recorded_by_user_id=stored[0].recorded_by_user_id))  # fmt: skip
            await db.commit()
        assert (await rows(d, principal, tomorrow))["Teacher t1"]["record"] is None
        assert str(tomorrow) not in {r["attendance_date"] for r in await d.send(principal, "GET", "/staff-ops/attendance")}

        cancel = f"/staff-ops/leave-requests/{row['id']}/cancel"
        await d.send(principal, "POST", cancel)
        await d.send(principal, "POST", cancel, status=409)
        assert (await rows(d, principal, yesterday))["Teacher t1"]["record"]["status"] == "absent"
        seen = (await rows(d, principal, TODAY))["Teacher t1"]
        assert seen["record"] is None and seen["leave_type"] is None


async def test_on_behalf_goes_through_approvals_and_uses_the_balance(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        await d.rule("leave", PRINCIPAL)
        day = TODAY.replace(year=TODAY.year + 1, month=3, day=1)
        body = {"staff_id": d.ids["t1"], **leave(day, day + timedelta(1), "sick")}
        assert (await d.send(principal, "POST", "/staff-ops/leave-requests", body))["status"] == "pending"
        assert (await d.send(teacher, "GET", "/staff-ops/my-leave"))["requests"][0]["status"] == "pending"
        await d.send(principal, "POST", "/staff-ops/leave-requests", {**body, "staff_id": str(uuid.uuid4())}, 404)
        # The manager who asked does not also decide.
        await d.decide(principal, await d.one(principal, "leave"), status=403)
        await d.rule("leave", {"role_code": "owner", "permission_key": "setup.manage"})
        asked = await d.send(principal, "POST", "/staff-ops/leave-requests", {**body, **leave(day + timedelta(5), kind="sick")})
        req = next(r for r in await d.requests(office.c, "leave") if r["target_id"] == asked["id"])
        await d.decide(office.c, req)
        people = await d.send(principal, "GET", f"/staff-ops/leave-balances/all?year={day.year}")
        left = {p["full_name"]: {b["leave_type"]: b["remaining_days"] for b in p["balances"]} for p in people}
        assert left["Teacher t1"] == {"casual": 12, "sick": 11, "earned": 12} and left["Teacher t2"]["sick"] == 12


async def test_substitutes(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        weekly, covers = "/timetable/slots/weekly", "/timetable/covers"
        today = TODAY.isoweekday()
        lesson = (await d.send(office.c, "POST", weekly, office.school.lesson(days=(today,)), 201))[0]
        day = f"{covers}/day?cover_date={TODAY}"
        assert (await d.send(principal, "GET", day))["lessons"] == []
        await d.send(principal, "POST", BULK, marks(d, TODAY, t1="absent"))
        row = (await d.send(principal, "GET", day))["lessons"][0]
        assert (row["teacher_name"], row["reason"], row["class_name"]) == ("Teacher t1", "absent", "Grade 7 - Section A")
        assert [p["full_name"] for p in row["free"]] == ["Teacher t2"]

        body = {"timetable_slot_id": lesson["id"], "cover_date": str(TODAY), "substitute_staff_id": d.ids["t2"]}
        await d.send(teacher, "POST", covers, body, 403)
        await d.send(principal, "POST", covers, {**body, "cover_date": str(TODAY + timedelta(1))}, 404)
        await d.send(principal, "POST", covers, {**body, "cover_date": str(TODAY - timedelta(7))}, 422)
        await d.send(principal, "POST", covers, {**body, "substitute_staff_id": d.ids["t1"]}, 422)
        clicks = await asyncio.gather(*(principal.post(f"{d.base}{covers}", json=body) for _ in range(3)))
        assert sorted(r.status_code for r in clicks) == [200, 409, 409]
        row = (await d.send(principal, "GET", day))["lessons"][0]
        assert row["substitute_name"] == "Teacher t2" and row["free"] == []
        listed = await d.send(principal, "GET", f"{covers}?from_date={TODAY}")
        assert [(c["absent_name"], c["substitute_name"]) for c in listed] == [("Teacher t1", "Teacher t2")]

        await d.send(teacher, "POST", f"{covers}/{row['cover_id']}/cancel", status=403)
        await d.send(principal, "POST", f"{covers}/{row['cover_id']}/cancel")
        await d.send(principal, "POST", f"{covers}/{row['cover_id']}/cancel", status=409)
        # Teaching at that time, or away: not offered and not accepted.
        await d.send(office.c, "POST", weekly, office.school.lesson("b", "t2", "r2", days=(today,)), 201)
        assert (await d.send(principal, "GET", day))["lessons"][0]["free"] == []
        assert "conflicting" in await d.send(principal, "POST", covers, body, 409)
        await d.send(principal, "POST", BULK, marks(d, TODAY, t2="absent"))
        assert "away" in await d.send(principal, "POST", covers, body, 409)


async def test_a_campus_manager_stays_on_their_campus(world, office) -> None:  # noqa: F811
    async with desk(world, office) as (d, principal, teacher):
        sid = uuid.UUID(office.school.sid)
        async with world.db() as db:
            here = await db.scalar(select(Campus.id).where(Campus.school_id == sid))
            other = Campus(school_id=sid, code="OTHER", name="Other campus")
            db.add(other)
            await db.flush()
            await db.execute(
                update(StaffProfile).where(StaffProfile.id == uuid.UUID(d.ids["t1"])).values(campus_id=other.id)
            )
            member = select(Membership.id).join(User, User.id == Membership.user_id).where(
                Membership.school_id == sid, User.full_name == "t2")  # fmt: skip
            await db.execute(update(RoleGrant).where(RoleGrant.membership_id.in_(member)).values(campus_id=here))
            await db.commit()
        asked = await d.send(teacher, "POST", "/staff-ops/my-leave", leave(TODAY), 201)
        assert "Teacher t1" not in await rows(d, principal, TODAY)
        assert await d.send(principal, "GET", "/staff-ops/leave-requests") == []
        await d.send(principal, "POST", BULK, marks(d, TODAY, t1="present"), 404)
        await d.send(principal, "POST", "/staff-ops/leave-requests", {"staff_id": d.ids["t1"], **leave(TODAY)}, 404)
        for action in ("approve", "cancel"):
            await d.send(principal, "POST", f"/staff-ops/leave-requests/{asked['id']}/{action}", status=404)
        assert "Teacher t1" in await rows(d, office.c, TODAY)
