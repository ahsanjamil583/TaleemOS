"""Parent invitations over HTTP against real PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import asyncio
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update
from tests.test_homework_imports_live import TODAY, homework
from tests.test_hybrid_flows_live import PASSWORD, pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.guardians.models import Guardian, GuardianInvitation
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, User

PARENT_PASSWORD = "Parent!Pass123"


class Office:
    """A signed-in owner who creates guardians and issues their links."""

    def __init__(self, world, school, client) -> None:  # noqa: F811
        self.world, self.school, self.c = world, school, client
        self.base = f"/schools/{school.sid}"

    async def guardian(self, **contact) -> str:
        r = await self.c.post(f"{self.base}/guardians", json={"full_name": "Khan Baba", **contact})
        assert r.status_code == 201, r.text
        return r.json()["id"]

    async def child(self, guardian_id: str) -> None:
        async with self.world.db() as db:
            student = Student(
                school_id=uuid.UUID(self.school.sid),
                admission_no=uuid.uuid4().hex[:8],
                full_name="Sarim Khan",
            )
            db.add(student)
            await db.commit()
            student_id = str(student.id)
        r = await self.c.post(
            f"{self.base}/guardians/{guardian_id}/links",
            json={"student_id": student_id, "relationship_type": "father"},
        )
        assert r.status_code == 201, r.text
        r = await self.c.post(f"{self.base}/guardian-links/{r.json()['id']}/verify")
        assert r.status_code == 200, r.text

    async def invite(self, guardian_id: str) -> str:
        r = await self.c.post(f"{self.base}/guardians/{guardian_id}/invitations", json={})
        assert r.status_code == 201, r.text
        return r.json()["invite_token"]


@pytest.fixture
async def office(world):  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        school = await make_school(world, op, starts=today, ends=today + timedelta(days=200))
    async with world.client() as c:
        await school.sign_in(c, "owner")
        r = await c.post(
            "/sessions/context", json={"school_id": school.sid, "context_type": "staff"}
        )
        assert r.status_code == 200, r.text
        yield Office(world, school, c)


def address(name: str) -> str:
    return f"{name}-{uuid.uuid4().hex[:8]}@example.test"


async def accept(c, token: str, password: str = PARENT_PASSWORD):
    return await c.post("/guardian-invitations/accept", json={"token": token, "password": password})


async def preview(c, token: str):
    return await c.post("/guardian-invitations/preview", json={"token": token})


async def test_new_parent_joins_and_sees_only_the_family_portal(world, office) -> None:  # noqa: F811
    email = address("parent")
    guardian = await office.guardian(email=email)
    await office.child(guardian)
    token = await office.invite(guardian)
    async with world.client() as c:
        seen = await preview(c, token)
        assert seen.json() == {
            "school_name": "Timetable School",
            "guardian_name": "Khan Baba",
            "login_identifier": email,
            "has_account": False,
        }
        done = await accept(c, token)
        assert done.status_code == 201, done.text
        assert done.json()["account_created"] is True
        assert not c.cookies, "accepting must not open a session"
        r = await c.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        assert r.status_code == 200 and r.json()["mfa_required"] is False
        sid = office.school.sid
        r = await c.post("/sessions/context", json={"school_id": sid, "context_type": "guardian"})
        assert r.status_code == 200, r.text
        children = (await c.get("/family/children")).json()
        assert [child["full_name"] for child in children] == ["Sarim Khan"]
        staff = await c.post("/sessions/context", json={"school_id": sid, "context_type": "staff"})
        assert staff.status_code == 403
        assert (await c.get(f"/schools/{sid}/guardians")).status_code == 403
        assert (await accept(c, token)).status_code == 404, "a link works once"


async def test_parent_sees_homework_dates(world, office) -> None:  # noqa: F811
    email = address("homework")
    guardian = await office.guardian(email=email)
    await office.child(guardian)
    school = office.school
    async with world.db() as db:
        sid = uuid.UUID(school.sid)
        student = await db.scalar(select(Student).where(Student.school_id == sid))
        section = await db.get(Section, uuid.UUID(school.ids["a"]))
        db.add(
            Enrolment(
                school_id=sid,
                student_id=student.id,
                section_id=section.id,
                school_year_id=section.school_year_id,
                roll_no="1",
                starts_on=TODAY,
            )
        )
        await db.commit()
        child = str(student.id)
    end = TODAY + timedelta(days=5)
    r = await office.c.post(f"{office.base}/homework", json=homework(school, "a", end))
    assert r.status_code == 201, r.text
    token = await office.invite(guardian)
    async with world.client() as c:
        await accept(c, token)
        await c.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        await c.post("/sessions/context", json={"school_id": school.sid, "context_type": "guardian"})
        items = (await c.get(f"{office.base}/family/children/{child}/homework")).json()
        assert [(i["starts_on"], i["due_date"]) for i in items] == [
            (TODAY.isoformat(), end.isoformat())
        ]


async def test_phone_only_parent_can_join(world, office) -> None:  # noqa: F811
    phone = f"03{uuid.uuid4().int % 10**9:09d}"
    token = await office.invite(await office.guardian(phone=phone))
    async with world.client() as c:
        assert (await accept(c, token)).status_code == 201
        r = await c.post("/sessions", json={"identifier": phone, "password": PARENT_PASSWORD})
        assert r.status_code == 200, r.text


async def test_existing_account_needs_its_own_password(world, office) -> None:  # noqa: F811
    email = f"t1-{office.school.slug}@example.test"  # A teacher who is also a parent.
    guardian = await office.guardian(email=email)
    token = await office.invite(guardian)
    async with world.client() as c:
        assert (await preview(c, token)).json()["has_account"] is True
        wrong = await accept(c, token, "not-the-password")
        assert wrong.status_code == 401 and "current password" in wrong.json()["detail"]
        done = await accept(c, token, PASSWORD)
        assert done.status_code == 201 and done.json()["account_created"] is False
    async with world.db() as db:
        kinds = await db.scalars(
            select(Membership.context_type)
            .join(User, User.id == Membership.user_id)
            .where(User.email == email)
        )
        assert sorted(kinds) == ["guardian", "staff"]


async def test_accounts_that_must_not_be_taken_over(world, office) -> None:  # noqa: F811
    waiting = address("imported")
    async with world.db() as db:
        db.add(User(email=waiting, full_name="Imported", account_state="active"))
        await db.commit()
    operator = await world.add_user("operator", is_platform_operator=True)
    async with world.client() as c:
        for email in (waiting, operator):
            token = await office.invite(await office.guardian(email=email))
            assert (await preview(c, token)).status_code == 409
            assert (await accept(c, token, PASSWORD)).status_code == 409
    async with world.db() as db:
        user = await db.scalar(select(User).where(User.email == waiting))
        assert user.password_hash is None


async def test_old_expired_and_made_up_links_are_refused(world, office) -> None:  # noqa: F811
    guardian = await office.guardian(email=address("links"))
    old, new = await office.invite(guardian), await office.invite(guardian)
    async with world.client() as c:
        assert (await accept(c, old)).status_code == 404, "a new link cancels the old one"
        assert (await preview(c, new)).status_code == 200
        async with world.db() as db:
            await db.execute(
                update(GuardianInvitation)
                .where(GuardianInvitation.guardian_id == uuid.UUID(guardian))
                .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1))
            )
            await db.commit()
        assert (await accept(c, new)).status_code == 404
        codes = [(await preview(c, "tlm_ginv_made-up")).status_code for _ in range(19)]
        assert codes[-1] == 429 and codes[0] == 404
    async with world.db() as db:
        row = await db.scalar(select(Guardian).where(Guardian.id == uuid.UUID(guardian)))
        assert row.user_id is None


async def test_one_link_makes_one_account_even_at_the_same_moment(world, office) -> None:  # noqa: F811
    email = address("twice")
    token = await office.invite(await office.guardian(email=email))
    async with world.client() as a, world.client() as b:
        results = await asyncio.gather(accept(a, token), accept(b, token))
    assert sorted(r.status_code for r in results) == [201, 404]
    async with world.db() as db:
        count = select(func.count()).select_from(User).where(User.email == email)
        assert await db.scalar(count) == 1
