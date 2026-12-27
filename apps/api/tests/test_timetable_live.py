"""Timetable building and the teacher's own view, over HTTP against real PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import asyncio
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select, update
from tests.test_hybrid_flows_live import PASSWORD, pytestmark, world  # noqa: F401

from app.modules.setup.models import ClassLevel, Section, Subject
from app.modules.staff.models import StaffProfile
from app.modules.tenancy.models import SchoolYear
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, User
from app.modules.timetable.models import TimetableSlot


class School:
    """A provisioned school with two sections, two teachers and an owner."""

    def __init__(self, world, sid: str, slug: str) -> None:  # noqa: F811
        self.world, self.sid, self.slug = world, sid, slug
        self.base = f"/schools/{sid}/timetable"
        self.ids: dict[str, str] = {}

    async def sign_in(self, c, name: str) -> None:
        r = await c.post(
            "/sessions",
            json={"identifier": f"{name}-{self.slug}@example.test", "password": PASSWORD},
        )
        assert r.status_code == 200, r.text

    def lesson(self, section="a", teacher="t1", room="r1", period="p1", days=(1,)) -> dict:
        return {
            "days": list(days),
            "period_id": self.ids[period],
            "section_id": self.ids[section],
            "subject_id": self.ids["maths"],
            "staff_id": self.ids[teacher],
            "room_id": self.ids[room],
        }


async def make_school(world, op, *, starts: date, ends: date) -> School:  # noqa: F811
    slug = f"tt-{uuid.uuid4().hex[:8]}"
    r = await op.post(
        "/platform/schools",
        json={
            "slug": slug,
            "name": "Timetable School",
            "plan_code": f"plan-{world.tag}",
            "owner_email": f"owner-{slug}@example.test",
            "owner_name": "Owner",
            "owner_password": PASSWORD,
        },
    )
    assert r.status_code in (200, 201), r.text
    school = School(world, r.json()["school_id"], slug)
    sid = uuid.UUID(school.sid)
    async with world.db() as db:
        campus = await db.scalar(select(Campus.id).where(Campus.school_id == sid))
        role = await db.scalar(select(Role.id).where(Role.school_id == sid, Role.code == "teacher"))
        password = await db.scalar(
            select(User.password_hash).where(User.email == f"owner-{slug}@example.test")
        )
        year = SchoolYear(school_id=sid, code="Y", name="Year", starts_on=starts, ends_on=ends)
        level = ClassLevel(school_id=sid, code="7", name="Grade 7", sort_order=7)
        maths = Subject(school_id=sid, code="M", name="Mathematics")
        db.add_all([year, level, maths])
        await db.flush()
        school.ids["maths"] = str(maths.id)
        for code in ("a", "b"):
            section = Section(
                school_id=sid,
                campus_id=campus,
                school_year_id=year.id,
                class_level_id=level.id,
                code=code,
                name=f"Section {code.upper()}",
            )
            db.add(section)
            await db.flush()
            school.ids[code] = str(section.id)
        for name in ("t1", "t2"):
            user = User(
                email=f"{name}-{slug}@example.test",
                full_name=name,
                account_state="active",
                password_hash=password,
            )
            db.add(user)
            await db.flush()
            member = Membership(
                school_id=sid, user_id=user.id, context_type="staff", status="active"
            )
            db.add(member)
            await db.flush()
            profile = StaffProfile(
                school_id=sid,
                membership_id=member.id,
                employee_code=name,
                full_name=f"Teacher {name}",
                designation="Teacher",
                status="active",
            )
            db.add_all([RoleGrant(school_id=sid, membership_id=member.id, role_id=role), profile])
            await db.flush()
            school.ids[name] = str(profile.id)
        await db.commit()
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        for n in (1, 2):
            r = await owner.post(
                f"{school.base}/periods",
                json={
                    "code": f"P{n}",
                    "label": f"Period {n}",
                    "starts_at": f"0{7 + n}:00",
                    "ends_at": f"0{7 + n}:40",
                },
            )
            assert r.status_code == 200, r.text
            school.ids[f"p{n}"] = r.json()["id"]
            r = await owner.post(f"{school.base}/rooms", json={"name": f"Room {n}"})
            school.ids[f"r{n}"] = r.json()["id"]
    return school


@pytest.fixture
async def school(world):  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        yield await make_school(
            world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=300)
        )


async def test_principal_builds_and_each_teacher_sees_only_their_own(world, school) -> None:  # noqa: F811
    async with world.client() as owner, world.client() as t1, world.client() as t2:
        await school.sign_in(owner, "owner")
        await school.sign_in(t1, "t1")
        await school.sign_in(t2, "t2")
        weekly = f"{school.base}/slots/weekly"
        r = await owner.post(weekly, json=school.lesson(days=(1, 3)))
        assert r.status_code == 201, r.text
        r = await owner.post(weekly, json=school.lesson("b", "t2", "r2"))
        assert r.status_code == 201, r.text

        mine = (await t1.get(f"{school.base}/mine")).json()
        assert [(e["day_of_week"], e["section_name"]) for e in mine["entries"]] == [
            (1, "Section A"),
            (3, "Section A"),
        ]
        assert [p["label"] for p in mine["periods"]] == ["Period 1", "Period 2"]
        other = (await t2.get(f"{school.base}/mine")).json()
        assert [e["section_name"] for e in other["entries"]] == ["Section B"]

        # A teacher cannot read the whole-school list or change anything.
        slot = mine["entries"][0]["id"]
        assert (await t1.get(f"{school.base}/slots")).status_code == 403
        assert (await t1.post(weekly, json=school.lesson(days=(5,)))).status_code == 403
        assert (await t1.delete(f"{school.base}/slots/{slot}")).status_code == 403
        change = {k: school.lesson()[k] for k in ("subject_id", "staff_id", "room_id")}
        assert (await t1.put(f"{school.base}/slots/{slot}", json=change)).status_code == 403

        def menu(r):
            return {m["path"] for m in r.json()["menu_items"]}

        assert "/my-timetable" in menu(await t1.get(f"/schools/{school.sid}/context"))
        assert "/office/timetable" in menu(await owner.get(f"/schools/{school.sid}/context"))


async def test_clashes_are_named_and_nothing_is_half_saved(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        weekly = f"{school.base}/slots/weekly"
        assert (await owner.post(weekly, json=school.lesson(days=(2,)))).status_code == 201
        for body, text in (
            (school.lesson("b", "t1", "r2", days=(1, 2)), "Teacher t1 is already teaching"),
            (school.lesson("b", "t2", "r1", days=(1, 2)), "Room 1 is already used"),
            (school.lesson("a", "t2", "r2", days=(1, 2)), "Section A already has a lesson"),
        ):
            r = await owner.post(weekly, json=body)
            assert r.status_code == 409 and text in r.json()["detail"], r.text
            assert "Tuesday, Period 1" in r.json()["detail"]
        # Monday was free each time, but was not saved on its own.
        assert len((await owner.get(f"{school.base}/slots")).json()) == 1


async def test_simultaneous_saves_cannot_double_book(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        results = await asyncio.gather(
            owner.post(f"{school.base}/slots/weekly", json=school.lesson("a", "t1", "r1")),
            owner.post(f"{school.base}/slots/weekly", json=school.lesson("b", "t1", "r2")),
        )
        assert sorted(r.status_code for r in results) == [201, 409]


async def test_changing_and_removing_lessons_keeps_past_ones(world, school) -> None:  # noqa: F811
    today = date.today()
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        r = await owner.post(f"{school.base}/slots/weekly", json=school.lesson(days=(1, 2)))
        first, second = (x["id"] for x in r.json())
        # As if it had been taught for ten days.
        async with world.db() as db:
            await db.execute(
                update(TimetableSlot)
                .where(TimetableSlot.id == uuid.UUID(first))
                .values(effective_from=today - timedelta(days=10))
            )
            await db.commit()
        change = {k: school.lesson(teacher="t2")[k] for k in ("subject_id", "staff_id", "room_id")}
        r = await owner.put(f"{school.base}/slots/{first}", json=change)
        assert r.status_code == 200, r.text
        async with world.db() as db:
            old = await db.get(TimetableSlot, uuid.UUID(first))
            new = await db.get(TimetableSlot, uuid.UUID(r.json()["id"]))
        assert (old.effective_to - today).days in (-2, -1, 0)
        assert str(old.staff_id) == school.ids["t1"] and str(new.staff_id) == school.ids["t2"]
        assert (await owner.put(f"{school.base}/slots/{first}", json=change)).status_code == 404

        # Never taught, so it goes completely, and the time is free again.
        assert (await owner.delete(f"{school.base}/slots/{second}")).status_code == 204
        r = await owner.post(f"{school.base}/slots/weekly", json=school.lesson("b", days=(2,)))
        assert r.status_code == 201, r.text


async def test_periods_and_rooms_are_guarded(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        periods, rooms = f"{school.base}/periods", f"{school.base}/rooms"
        p3 = {"code": "P3", "label": "Period 3", "starts_at": "08:30", "ends_at": "09:10"}
        r = await owner.post(periods, json=p3)
        assert r.status_code == 409 and "overlap" in r.json()["detail"]
        p3.update(starts_at="09:40", ends_at="10:20")
        pid = (await owner.post(periods, json=p3)).json()["id"]
        p3.update(ends_at="10:30")
        assert (await owner.put(f"{periods}/{pid}", json=p3)).json()["ends_at"] == "10:30:00"
        assert (await owner.delete(f"{periods}/{pid}")).status_code == 204
        assert (await owner.post(rooms, json={"name": "Room 1"})).status_code == 409

        await owner.post(f"{school.base}/slots/weekly", json=school.lesson())
        assert (await owner.delete(f"{periods}/{school.ids['p1']}")).status_code == 409
        assert (await owner.delete(f"{rooms}/{school.ids['r1']}")).status_code == 409
        assert (await owner.delete(f"{rooms}/{school.ids['r2']}")).status_code == 204


async def test_future_year_is_visible_early_and_schools_stay_separate(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    starts, ends = today + timedelta(days=60), today + timedelta(days=400)
    async with world.operator() as op, world.client() as owner, world.client() as teacher:
        one = await make_school(world, op, starts=starts, ends=ends)
        two = await make_school(world, op, starts=starts, ends=ends)
        await one.sign_in(owner, "owner")
        await one.sign_in(teacher, "t1")
        r = await owner.post(f"{one.base}/slots/weekly", json=one.lesson())
        assert (r.json()[0]["effective_from"], r.json()[0]["effective_to"]) == (
            starts.isoformat(),
            ends.isoformat(),
        )
        mine = (await teacher.get(f"{one.base}/mine")).json()
        assert mine["entries"][0]["effective_from"] == starts.isoformat()

        # Another school's teacher, room or address is refused.
        r = await owner.post(
            f"{one.base}/slots/weekly", json={**one.lesson(days=(2,)), "staff_id": two.ids["t1"]}
        )
        assert r.status_code == 404
        r = await owner.post(
            f"{one.base}/slots/weekly", json={**one.lesson(days=(2,)), "room_id": two.ids["r1"]}
        )
        assert r.status_code == 409
        assert (await owner.get(f"{two.base}/slots")).status_code in (403, 404)
        assert (await teacher.get(f"{two.base}/mine")).status_code in (403, 404)
