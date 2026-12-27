"""Calendar, circulars, trips and parent meetings from planning to the parent, against a disposable database."""

import asyncio
import base64
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select, update
from tests.test_approvals_live import PRINCIPAL, desk
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, address, office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.core.tenancy import set_transaction_school_context
from app.modules.communications.meetings import slot_times
from app.modules.communications.models import Circular, MeetingSlot, ParentMeeting
from app.modules.guardians.models import StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment
from app.modules.tenancy.models import Campus, RoleGrant

SOON = TODAY + timedelta(days=10)


class Family:
    """A parent signed in to the Family Portal, with one child in one class."""

    def __init__(self, c, student: str) -> None:
        self.c, self.student = c, student


async def family(world, d, section: str, c, name: str) -> Family:  # noqa: F811
    office = d.office  # noqa: F811
    guardian = await office.guardian(email=(email := address(name)))
    await office.child(guardian)
    async with world.db() as db:
        student = await db.scalar(
            select(StudentGuardianLink.student_id).where(StudentGuardianLink.guardian_id == uuid.UUID(guardian))
        )
        place = await db.get(Section, uuid.UUID(d.ids[section]))
        db.add(
            Enrolment(
                school_id=place.school_id, student_id=student, section_id=place.id, roll_no=name,
                school_year_id=place.school_year_id, starts_on=TODAY, status="active",
            )
        )  # fmt: skip
        await db.commit()
    assert (await accept(c, await office.invite(guardian))).status_code in (200, 201)
    r = await c.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
    assert r.status_code == 200, r.text
    r = await c.post("/sessions/context", json={"school_id": office.school.sid, "context_type": "guardian"})
    assert r.status_code == 200, r.text
    return Family(c, str(student))


@asynccontextmanager
async def people(world, office):  # noqa: F811
    """The desk, a parent in class A and one in class B. Teacher t1 teaches A and principal t2 teaches B."""
    async with desk(world, office) as (d, principal, teacher), world.client() as pa, world.client() as pb:
        async with world.db() as db:
            for who, section in (("t1", "a"), ("t2", "b")):
                await db.execute(
                    update(TeachingAssignment)
                    .where(TeachingAssignment.staff_profile_id == uuid.UUID(d.ids[who]))
                    .values(revoked_at=datetime.now(timezone.utc))
                )
                db.add(
                    TeachingAssignment(
                        school_id=uuid.UUID(office.school.sid), staff_profile_id=uuid.UUID(d.ids[who]),
                        section_id=uuid.UUID(d.ids[section]), subject_id=uuid.UUID(d.ids["maths"]), starts_on=TODAY,
                    )
                )  # fmt: skip
            await db.commit()
        yield d, principal, teacher, await family(world, d, "a", pa, "pa"), await family(world, d, "b", pb, "pb")


async def told(d, who: Family) -> list[tuple[str, str]]:
    rows = await d.send(who.c, "GET", f"/family/messages?student_id={who.student}")
    return [(m["subject"], m["body"]) for m in rows]


async def staff_told(d, c) -> list[str]:
    return [m["subject"] for m in await d.send(c, "GET", "/messages/mine")]


def test_appointments_fit_the_time_and_leave_the_break_free() -> None:
    def plan(*args, **kw):
        return [f"{a:%H:%M}-{b:%H:%M}" for a, b in slot_times(*args, **kw)]

    assert plan(time(9), time(10), 20) == ["09:00-09:20", "09:20-09:40", "09:40-10:00"]
    assert plan(time(9), time(10), 20, 5) == ["09:00-09:20", "09:25-09:45"]
    assert plan(time(9), time(10, 30), 20, 0, (time(9, 30), time(9, 45))) == [
        "09:00-09:20", "09:45-10:05", "10:05-10:25",
    ]  # fmt: skip
    assert plan(time(9), time(9, 10), 20) == []


async def test_calendar_reaches_the_right_people_and_holidays_close_the_school(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b):
        day = str(SOON)
        event = {"event_type": "event", "title": "Sports day", "starts_on": day, "ends_on": day}

        async def titles(c, path="/calendar-events"):
            return [e["title"] for e in await d.send(c, "GET", path)]

        def home(f):
            return f"/family/children/{f.student}/calendar"

        timed = await d.send(
            principal, "POST", "/calendar-events",
            {**event, "starts_at": "09:00", "ends_at": "11:30", "section_ids": [d.ids["a"]], "audience": "parents"}, 201,
        )  # fmt: skip
        assert timed["goes_to"] == "Parents: Grade 7 - Section A" and timed["starts_at"] == "09:00:00"
        await d.send(principal, "POST", "/calendar-events", {**event, "title": "Training", "audience": "teachers"}, 201)
        assert await titles(a.c, home(a)) == ["Sports day"] and await titles(b.c, home(b)) == []
        assert await titles(teacher) == ["Training"]
        assert await titles(principal) == ["Training", "Sports day"], "whoever plans it sees all of it"
        [(subject, words)] = await told(d, a)
        assert subject == "Sports day" and "9:00 AM – 11:30 AM" in words
        assert await told(d, b) == [] and await staff_told(d, teacher) == ["Training"]

        # Changing and cancelling, also without telling anybody.
        moved = {**event, "title": "Sports week", "ends_on": str(SOON + timedelta(days=2)), "notify": False}
        await d.send(principal, "PUT", f"/calendar-events/{timed['id']}", moved)
        assert await titles(b.c, home(b)) == ["Sports week"] and len(await told(d, a)) == 1
        await d.send(principal, "POST", f"/calendar-events/{timed['id']}/cancel")
        assert await titles(a.c, home(a)) == [] and "cancelled" in (await told(d, a))[0][1]
        await d.send(principal, "POST", f"/calendar-events/{timed['id']}/cancel", status=404)

        # Mistakes and people who may not.
        for bad in (
            {"ends_on": str(TODAY)}, {"ends_at": "10:00"}, {"starts_at": "10:00", "ends_at": "09:00"},
            {"event_type": "holiday", "starts_at": "10:00"}, {"event_type": "holiday", "audience": "staff"},
        ):  # fmt: skip
            await d.send(principal, "POST", "/calendar-events", {**event, **bad}, 422)
        await d.send(principal, "POST", "/calendar-events", {**event, "section_ids": [str(uuid.uuid4())]}, 404)
        for c in (teacher, a.c):
            await d.send(c, "POST", "/calendar-events", event, 403)
        await d.send(a.c, "GET", home(b), status=403)

        # A holiday for one class closes only that class, and only while it stands.
        async def is_open(on):
            r = await d.send(principal, "GET", f"/principal/overview?date={on}")
            return r["is_school_day"]

        weekday = next(SOON + timedelta(days=n) for n in range(7) if (SOON + timedelta(days=n)).weekday() == 2)
        assert await is_open(weekday)
        off = {"event_type": "holiday", "title": "Closed", "starts_on": str(weekday), "ends_on": str(weekday)}
        await d.send(principal, "POST", "/calendar-events", {**off, "section_ids": [d.ids["a"]]}, 201)
        assert await is_open(weekday)
        whole = await d.send(principal, "POST", "/calendar-events", off, 201)
        assert not await is_open(weekday)
        await d.send(principal, "POST", f"/calendar-events/{whole['id']}/cancel")
        assert await is_open(weekday)

        # Holidays from Guided Setup are shown too, days in a row as one.
        async with world.db() as db:
            year = str((await db.get(Section, uuid.UUID(d.ids["a"]))).school_year_id)
        days = [{"date": str(SOON + timedelta(days=20 + n)), "label": "Winter holidays"} for n in range(3)]
        body = {"school_year_id": year, "name": "Main", "working_days": ["mon", "tue", "wed"], "holidays": days}
        await d.send(office.c, "POST", "/setup/calendars", body)
        [winter] = [e for e in await d.send(b.c, "GET", home(b)) if e["source"] == "school_holiday"]
        assert (winter["starts_on"], winter["ends_on"]) == (days[0]["date"], days[2]["date"])


async def test_circular_from_draft_to_confirmation(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b):
        pdf = base64.b64encode(b"%PDF-1.4 notice").decode()
        file = {"filename": "notice.pdf", "content_type": "application/pdf", "content_base64": pdf}
        file_id = (await d.send(principal, "POST", "/files", file, 201))["id"]

        async def seen(c, student=None):
            rows = await d.send(c, "GET", "/circulars" + (f"?student_id={student}" if student else ""))
            return [r["title"] for r in rows]

        note = {
            "title": "Fee dates", "body": "Please read.", "audience": "everyone", "section_ids": [d.ids["a"]],
            "priority": "urgent", "attachment_ids": [file_id], "draft": True,
        }  # fmt: skip
        c1 = await d.send(principal, "POST", "/circulars", note, 201)
        path = f"/circulars/{c1['id']}"
        assert c1["status"] == "draft" and await seen(a.c) == [] and await told(d, a) == []
        c1 = await d.send(principal, "PATCH", path, {"body": "Please read this."})
        assert (c1["status"], c1["version"], c1["recipient_count"]) == ("published", 1, 3), c1
        assert await seen(a.c, a.student) == ["Fee dates"] == await seen(teacher)
        assert await seen(b.c) == [] and await told(d, b) == []
        assert (await told(d, a))[0][0] == "Urgent: Fee dates" and await staff_told(d, teacher) == ["Urgent: Fee dates"]

        # The file opens only for those it was sent to.
        link = f"{d.base}{path}/attachments/{file_id}"
        for c, status in ((a.c, 200), (teacher, 200), (principal, 200), (b.c, 404)):
            assert (await c.get(link)).status_code == status
        assert (await a.c.get(f"{d.base}/files/{file_id}")).status_code == 403
        assert (await a.c.get(f"{d.base}{path}/attachments/{uuid.uuid4()}")).status_code == 404

        # Confirming: once each, by parents and staff, and not by those it is not for.
        for c in (a.c, a.c):
            assert (await d.send(c, "POST", f"{path}/acknowledge"))["acknowledged_by_me"]
        await d.send(b.c, "POST", f"{path}/acknowledge", status=404)
        rows = await d.send(principal, "GET", f"{path}/recipients")
        assert [(r["kind"], r["acknowledged_at"] is not None) for r in rows] == [
            ("parent", False), ("staff", False), ("parent", True),
        ]  # fmt: skip
        assert await d.send(principal, "POST", f"{path}/remind") == {"reminded": 2}
        assert (await staff_told(d, teacher))[0] == "Reminder: Fee dates"
        assert (await d.send(teacher, "POST", f"{path}/acknowledge"))["acknowledged_by_me"]
        [row] = await d.send(principal, "GET", "/circulars")
        assert (row["acknowledgement_count"], row["recipient_count"]) == (2, 3)
        for c in (teacher, a.c):
            await d.send(c, "GET", f"{path}/recipients", status=403)
            await d.send(c, "POST", f"{path}/withdraw", status=403)

        # A change asks for a new confirmation.
        row = await d.send(principal, "PATCH", path, {"title": "New fee dates"})
        assert (row["version"], row["acknowledgement_count"]) == (2, 0)
        await d.send(principal, "PATCH", path, {"title": "New fee dates"}, 409)
        assert "changed" in (await told(d, a))[0][1]
        await d.send(principal, "POST", f"{path}/withdraw")
        assert await seen(a.c) == [] and (await a.c.get(link)).status_code == 404

        # Later: hidden with its notice until the time comes, and gone when withdrawn before.
        later = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        plan = await d.send(principal, "POST", "/circulars", {**note, "draft": False, "publish_at": later}, 201)
        before = await told(d, a)
        assert plan["scheduled"] and await seen(a.c) == [] and "Urgent: Fee dates" not in [m[0] for m in before[:1]]
        async with world.db() as db:
            await db.execute(
                update(Circular).where(Circular.id == uuid.UUID(plan["id"])).values(publish_at=datetime.now(timezone.utc))
            )
            await db.commit()
        assert await seen(a.c) == ["Fee dates"]
        await d.send(principal, "POST", f"/circulars/{plan['id']}/withdraw")
        assert await told(d, a) == before


async def test_circular_with_approval_keeps_every_field(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b):
        await d.rule("announcement", PRINCIPAL)
        note = {"title": "Trip money", "body": "Bring it.", "audience": "parents", "section_ids": [d.ids["a"]]}
        circ = await d.send(office.c, "POST", "/circulars", note, 201)
        assert circ["status"] == "pending_approval" and await told(d, a) == []
        await d.decide(principal, await d.one(principal, "announcement"))
        assert [m[0] for m in await told(d, a)] == ["Trip money"] and await told(d, b) == []
        change = {"section_ids": [d.ids["b"]], "priority": "important"}
        assert (await d.send(office.c, "PATCH", f"/circulars/{circ['id']}", change))["change_waiting"]
        assert len(await d.send(a.c, "GET", "/circulars")) == 1
        waiting = next(r for r in await d.requests(principal, "announcement") if r["status"] == "pending")
        facts = {f["label"]: f["value"] for f in waiting["facts"]}
        assert facts["Goes to"] == "Parents: Grade 7 - Section B" and facts["Priority"] == "Important"
        await d.decide(principal, waiting)
        assert await d.send(a.c, "GET", "/circulars") == []
        assert [(c["title"], c["priority"]) for c in await d.send(b.c, "GET", "/circulars")] == [("Trip money", "important")]


async def test_trip_from_plan_to_answers(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b):
        url = "/trip-consent-forms"
        trip = {
            "title": "Museum", "destination": "Lahore Museum", "event_date": str(SOON), "starts_at": "08:00",
            "ends_at": "14:00", "fee_paisa": 150_000, "respond_by": str(TODAY + timedelta(days=5)),
            "section_ids": [d.ids["a"]], "bring": "Lunch",
        }  # fmt: skip
        form = await d.send(principal, "POST", url, trip, 201)
        one = f"{url}/{form['id']}"
        assert (form["pending_count"], form["fee_paisa"], form["open"]) == (2, 150_000, True), form
        [seen] = await d.send(a.c, "GET", f"{url}?student_id={a.student}")
        assert seen["destination"] == "Lahore Museum" and seen["pending_count"] == 0, "counts are for the school"
        assert await d.send(b.c, "GET", f"{url}?student_id={b.student}") == []
        await d.send(a.c, "GET", url, status=403)
        assert "15" not in (await told(d, b) or [("", "")])[0][1] and (await told(d, a))[0][0] == "Museum"

        yes = {"student_id": a.student, "decision": "approved", "note": "He gets car sick"}
        assert (await d.send(a.c, "POST", f"{one}/respond", yes))["my_decision"] == "approved"
        await d.send(b.c, "POST", f"{one}/respond", {**yes, "student_id": b.student}, 404)
        await d.send(b.c, "POST", f"{one}/respond", yes, 403)
        assert (await d.send(a.c, "POST", f"{one}/respond", {**yes, "decision": "declined"}))["my_decision"] == "declined"
        for c in (principal, teacher):
            rows = await d.send(c, "GET", f"{one}/pupils")
            assert [r["decision"] for r in rows] == [None, "declined"] and rows[1]["note"] == "He gets car sick"
        await d.send(a.c, "GET", f"{one}/pupils", status=403)
        [mine] = await d.send(teacher, "GET", url)
        assert (mine["declined_count"], mine["pending_count"], mine["can_manage"]) == (1, 1, False)
        assert (await d.send(principal, "POST", f"{one}/remind"))["reminded"] == 1

        # A changed trip needs a new answer; a closed one takes none.
        form = await d.send(principal, "PUT", one, {**trip, "fee_paisa": 200_000})
        assert (form["version"], form["pending_count"], form["declined_count"]) == (2, 2, 0)
        await d.send(principal, "POST", f"{one}/close")
        assert "over" in await d.send(a.c, "POST", f"{one}/respond", yes, 409)
        await d.send(principal, "POST", f"{one}/cancel")
        assert "cancelled" in (await told(d, a))[0][1]
        # The calendar shows trips by itself, until they are cancelled.
        await d.send(principal, "POST", url, {**trip, "title": "Zoo"}, 201)
        shown = await d.send(a.c, "GET", f"/family/children/{a.student}/calendar")
        assert [(e["title"], e["source"]) for e in shown] == [("Zoo", "trip")]

        for bad in ({"respond_by": str(SOON + timedelta(days=1))}, {"event_date": str(TODAY - timedelta(days=1)), "respond_by": None}):
            await d.send(principal, "POST", url, {**trip, **bad}, 422)
        await d.send(teacher, "POST", url, trip, 403)


async def test_meetings_cannot_be_booked_twice(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b), world.client() as pc:
        c = await family(world, d, "a", pc, "pc")
        day = {
            "title": "First term PTM", "meeting_date": str(SOON), "starts_at": "09:00", "ends_at": "10:00",
            "slot_minutes": 20, "section_ids": [d.ids["a"], d.ids["b"]], "location": "Hall",
        }  # fmt: skip
        found = await d.send(principal, "GET", f"/meetings/teachers?section_id={d.ids['a']}")
        assert [(t["full_name"], t["subjects"]) for t in found][0] == ("Teacher t1", ["Mathematics"])
        m = await d.send(principal, "POST", "/meetings", day, 201)
        assert (m["slots"], m["booked"], m["teachers"]) == (6, 0, ["Teacher t1", "Teacher t2"]), m
        assert "already has meetings" in await d.send(principal, "POST", "/meetings", {**day, "starts_at": "09:30"}, 409)

        async def home(f):
            [meeting] = await d.send(f.c, "GET", f"/family/children/{f.student}/meetings")
            return meeting

        # Only the child's own teacher is offered.
        [t1] = (await home(a))["teachers"]
        assert t1["full_name"] == "Teacher t1" and [s["state"] for s in t1["slots"]] == ["free"] * 3
        [t2] = (await home(b))["teachers"]
        assert t2["full_name"] == "Teacher t2"
        assert (await told(d, a))[0][0] == "First term PTM" and "First term PTM" in await staff_told(d, teacher)

        # Two parents press the same time at the same moment: exactly one gets it.
        first, second, third = [f"/meetings/slots/{s['id']}" for s in t1["slots"]]
        both = await asyncio.gather(
            *(f.c.post(f"{d.base}{first}/book", json={"student_id": f.student}) for f in (a, c))
        )
        assert sorted(r.status_code for r in both) == [200, 409], [r.text for r in both]
        won, lost = (a, c) if both[0].status_code == 200 else (c, a)
        # One parent presses two times of the same teacher at once: only one is kept.
        two = await asyncio.gather(
            *(lost.c.post(f"{d.base}{path}/book", json={"student_id": lost.student}) for path in (second, third))
        )
        assert sorted(r.status_code for r in two) == [200, 409], [r.text for r in two]
        states = [s["state"] for s in (await home(won))["teachers"][0]["slots"]]
        assert states[0] == "mine" and sorted(states[1:]) == ["free", "taken"]

        # Not for another class, another family's child, or a teacher of another class.
        free = second if two[0].status_code == 409 else third
        for who, student, status in ((b, b.student, 403), (b, a.student, 403), (won, b.student, 403)):
            await d.send(who.c, "POST", f"{free}/book", {"student_id": student}, status)
        await d.send(won.c, "POST", f"/meetings/slots/{t2['slots'][0]['id']}/book", {"student_id": won.student}, 403)
        await d.send(won.c, "GET", "/meetings/slots", status=403)
        await d.send(teacher, "POST", f"{free}/book", {"student_id": won.student}, 403)
        await d.send(lost.c, "POST", f"{first}/cancel", status=403)

        # The teacher sees names, their own only, and is told about each booking.
        mine = await d.send(teacher, "GET", f"/meetings/slots?meeting_id={m['id']}")
        assert len(mine) == 3 and {s["teacher_name"] for s in mine} == {"Teacher t1"}
        assert (await staff_told(d, teacher)).count("Meeting booked") == 2
        # A cancelled time is free again, and can be booked by the office for a parent.
        await d.send(won.c, "POST", f"{first}/cancel")
        assert "Meeting cancelled" in await staff_told(d, teacher)
        assert (await d.send(principal, "POST", f"{first}/book", {"student_id": won.student}))["status"] == "booked"
        assert (await home(won))["teachers"][0]["slots"][0]["state"] == "mine"

        # Notes: the parent reads what was agreed, not the internal part.
        note = {"agreed_actions": "Read daily", "internal_notes": "Private", "follow_up_date": str(SOON)}
        assert (await d.send(teacher, "PATCH", f"{first}/notes", note))["status"] == "completed"
        kept = await home(won)
        assert kept["teachers"][0]["agreed_actions"] == "Read daily" and "Private" not in str(kept)
        await d.send(teacher, "PATCH", f"/meetings/slots/{t2['slots'][0]['id']}/notes", note, 403)
        await d.send(teacher, "POST", f"{free}/cancel?remove=true")
        assert len((await home(won))["teachers"][0]["slots"]) == 2
        await d.send(teacher, "POST", f"/meetings/{m['id']}/cancel", status=403)
        assert (await d.send(principal, "POST", f"/meetings/{m['id']}/cancel"))["status"] == "cancelled"
        assert not (await home(b))["open"] and "cancelled" in (await told(d, b))[0][1]
        assert (await d.send(principal, "POST", "/meetings", {**day, "section_ids": [d.ids["b"]]}, 201))["slots"] == 3


async def test_other_campuses_and_schools_stay_apart(world, office) -> None:  # noqa: F811
    async with people(world, office) as (d, principal, teacher, a, b):
        sid = uuid.UUID(office.school.sid)
        async with world.db() as db:
            north = Campus(school_id=sid, code="north", name="North")
            db.add(north)
            await db.flush()
            north_id = str(north.id)
            member = await db.scalar(select(StaffProfile.membership_id).where(StaffProfile.id == uuid.UUID(d.ids["t2"])))
            await db.execute(update(RoleGrant).where(RoleGrant.membership_id == member).values(campus_id=north.id))
            await db.commit()
        # A principal of North writes for North only.
        note = {"title": "North only", "body": "Hello"}
        await d.send(principal, "POST", "/circulars", note, 403)
        await d.send(principal, "POST", "/circulars", {**note, "section_ids": [d.ids["a"]]}, 403)
        await d.send(principal, "POST", "/circulars", {**note, "campus_id": north_id}, 201)
        assert await d.send(a.c, "GET", "/circulars") == []
        mine = await d.send(office.c, "POST", "/circulars", {**note, "title": "All"}, 201)
        await d.send(principal, "POST", f"/circulars/{mine['id']}/withdraw", status=403)

        day = {"title": "PTM", "meeting_date": str(SOON), "starts_at": "09:00", "ends_at": "10:00", "slot_minutes": 20}
        m = await d.send(office.c, "POST", "/meetings", {**day, "section_ids": [d.ids["a"]]}, 201)
        async with world.operator() as op:
            far = await make_school(world, op, starts=TODAY, ends=TODAY + timedelta(days=90))
        async with world.client() as stranger:
            await signed_in(far, stranger, "owner")
            other = f"/schools/{far.sid}"
            for path in ("circulars", "calendar-events", "trip-consent-forms", "meetings", "meetings/slots"):
                assert (await stranger.get(f"{other}/{path}")).json() == []
                assert (await stranger.get(f"{d.base}/{path}")).status_code in (403, 404)
            assert (await stranger.post(f"{other}/meetings/{m['id']}/cancel")).status_code == 404
            assert (await stranger.post(f"{other}/circulars/{mine['id']}/withdraw")).status_code == 404
        async with world.db() as db:
            await set_transaction_school_context(db, uuid.UUID(far.sid), use_runtime_role=True)
            assert (await db.scalars(select(ParentMeeting.id))).all() == []
            assert (await db.scalars(select(MeetingSlot.id))).all() == []
        assert "/office/communications" in {i["path"] for i in (await d.send(teacher, "GET", "/context"))["menu_items"]}
