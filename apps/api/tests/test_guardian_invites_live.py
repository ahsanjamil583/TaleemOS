"""Parent invitations over HTTP against real PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import asyncio
import base64
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select, update
from tests.test_homework_imports_live import TODAY, homework
from tests.test_hybrid_flows_live import PASSWORD, FakeSMTP, pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.guardians.models import Guardian, GuardianInvitation
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, User

PARENT_PASSWORD = "Parent!Pass123"


class Office:
    """A signed-in owner who creates guardians and issues their links."""

    def __init__(self, world, school, client) -> None:  # noqa: F811
        self.world, self.school, self.c = world, school, client
        self.base = f"/schools/{school.sid}"

    async def guardian(self, **contact) -> str:
        payload = {
            "full_name": "Khan Baba",
            "phone": f"03{uuid.uuid4().int % 10**9:09d}",
            **contact,
        }
        r = await self.c.post(f"{self.base}/guardians", json=payload)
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
    async with world.db() as db:
        g = Guardian(
            school_id=uuid.UUID(office.school.sid),
            full_name="Legacy Phone Guardian",
            phone=phone,
            email=None,
            status="active",
        )
        db.add(g)
        await db.commit()
        guardian_id = str(g.id)
    token = await office.invite(guardian_id)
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
    r = await office.c.post(
        f"{office.base}/guardians/{await office.guardian(email=operator)}/invitations", json={}
    )
    assert r.status_code == 409 and "cannot be used" in r.json()["detail"]
    later = await world.add_user("later")
    tokens = [await office.invite(await office.guardian(email=e)) for e in (waiting, later)]
    async with world.db() as db:
        await db.execute(update(User).where(User.email == later).values(is_platform_operator=True))
        await db.commit()
    async with world.client() as c:
        for token in tokens:
            assert (await preview(c, token)).status_code == 409
            assert (await accept(c, token, PASSWORD)).status_code == 409
    async with world.db() as db:
        user = await db.scalar(select(User).where(User.email == waiting))
        assert user.password_hash is None


async def test_an_operator_cannot_join_as_staff(world, office) -> None:  # noqa: F811
    operator = await world.add_user("staffop", is_platform_operator=True)
    later = await world.add_user("laterstaff")
    async with world.db() as db:
        role_id = await db.scalar(
            select(Role.id).where(
                Role.school_id == uuid.UUID(office.school.sid), Role.code == "teacher"
            )
        )

    async def invite(email: str):
        body = {"email": email, "full_name": "Sana Tariq", "role_id": str(role_id)}
        return await office.c.post(f"{office.base}/staff-invitations", json=body)

    r = await invite(operator.upper())
    assert r.status_code == 409 and "cannot be used" in r.json()["detail"]
    r = await invite(later)
    assert r.status_code == 201, r.text
    token = FakeSMTP.inbox[-1].get_content().split("#token=")[1].split()[0]
    async with world.db() as db:
        await db.execute(update(User).where(User.email == later).values(is_platform_operator=True))
        await db.commit()
    async with world.client() as c:
        r = await c.post("/staff-invitations/accept", json={"token": token, "password": PASSWORD})
        assert r.status_code == 409, r.text

    roster = f"employee_code,full_name,email\nE1,Sana Tariq,{operator}\n"
    r = await office.c.post(
        f"{office.base}/imports",
        json={
            "import_type": "staff",
            "filename": "staff.csv",
            "content_base64": base64.b64encode(roster.encode()).decode(),
        },
        headers={"Idempotency-Key": uuid.uuid4().hex},
    )
    assert r.status_code == 201, r.text
    batch = r.json()["batch"]
    r = await office.c.post(
        f"{office.base}/imports/{batch['id']}/map",
        json={"column_mapping": batch["column_mapping"]},
    )
    assert "cannot be used for a school account" in r.text, r.text
    async with world.db() as db:
        joined = await db.scalar(
            select(func.count())
            .select_from(Membership)
            .join(User, User.id == Membership.user_id)
            .where(User.email.in_((operator, later)))
        )
        assert joined == 0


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


async def test_guardian_email_invitation_send_revoke_and_status(world, office, monkeypatch) -> None:  # noqa: F811
    import re
    from app.modules.guardians.models import StudentGuardianLink

    # 1. Mandatory email & format validation on POST /guardians
    bad_no_email = await office.c.post(
        f"{office.base}/guardians",
        json={"full_name": "No Email", "phone": "03001234567", "email": ""},
    )
    assert bad_no_email.status_code == 422
    bad_fmt = await office.c.post(
        f"{office.base}/guardians",
        json={"full_name": "Bad Email", "phone": "03001234567", "email": "not-an-email"},
    )
    assert bad_fmt.status_code == 422

    # 2. Legacy guardian without email -> no_email -> PATCH .../email
    async with world.db() as db:
        legacy = Guardian(
            school_id=uuid.UUID(office.school.sid),
            full_name="Legacy Guardian",
            phone="03009998877",
            email=None,
            status="active",
        )
        db.add(legacy)
        await db.commit()
        gid = str(legacy.id)

    listed = (await office.c.get(f"{office.base}/guardians")).json()
    row = next(g for g in listed if g["id"] == gid)
    assert row["invitation_status"] == "no_email"

    email = address("email_invite")
    upd = await office.c.patch(f"{office.base}/guardians/{gid}/email", json={"email": email})
    assert upd.status_code == 200, upd.text
    assert upd.json()["email"] == email
    assert upd.json()["invitation_status"] == "no_student"

    # 3. Expired student link cannot qualify for sending
    async with world.db() as db:
        stu = Student(
            school_id=uuid.UUID(office.school.sid),
            admission_no=uuid.uuid4().hex[:8],
            full_name="Expired Child",
        )
        db.add(stu)
        await db.flush()
        db.add(
            StudentGuardianLink(
                school_id=uuid.UUID(office.school.sid),
                student_id=stu.id,
                guardian_id=uuid.UUID(gid),
                relationship_type="father",
                verification_status="pending",
                expires_at=datetime.now(timezone.utc) - timedelta(days=1),
            )
        )
        await db.commit()

    assert (await office.c.post(f"{office.base}/guardians/{gid}/invitations/send")).status_code == 422

    # 4. Add active pending link -> Send Invite via FakeSMTP
    async with world.db() as db:
        stu2 = Student(
            school_id=uuid.UUID(office.school.sid),
            admission_no=uuid.uuid4().hex[:8],
            full_name="Active Child",
        )
        db.add(stu2)
        await db.commit()
        stu2_id = str(stu2.id)

    lnk = await office.c.post(
        f"{office.base}/guardians/{gid}/links",
        json={"student_id": stu2_id, "relationship_type": "father"},
    )
    assert lnk.status_code == 201
    link_id = lnk.json()["id"]

    from pydantic import SecretStr
    FakeSMTP.inbox.clear()
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    monkeypatch.setattr(world.app.state.settings, "smtp_username", "noreply@example.test")
    monkeypatch.setattr(world.app.state.settings, "smtp_app_password", SecretStr("app-pass"))
    monkeypatch.setattr(world.app.state.settings, "smtp_from", "noreply@example.test")

    sent = await office.c.post(f"{office.base}/guardians/{gid}/invitations/send")
    assert sent.status_code == 201, sent.text
    assert sent.json()["email_sent"] is True
    assert sent.json()["delivery_status"] == "sent"
    assert len(FakeSMTP.inbox) == 1
    msg_body = FakeSMTP.inbox[0].get_body(preferencelist=("plain",)).get_content()
    html_body = FakeSMTP.inbox[0].get_body(preferencelist=("html",)).get_content()
    assert "Activate your account here:" in msg_body
    assert "Activate My Account" in html_body

    # 5. Directory loads cleanly with AuditEvent.occurred_at & shows 'sent'
    listed2 = (await office.c.get(f"{office.base}/guardians")).json()
    row2 = next(g for g in listed2 if g["id"] == gid)
    assert row2["invitation_status"] == "sent"

    # 6. Duplicate rapid send returns 429
    dup = await office.c.post(f"{office.base}/guardians/{gid}/invitations/send")
    assert dup.status_code == 429

    # 7. Revoke invitation -> status 'revoked', link stays pending, old token rejected
    rev = await office.c.post(f"{office.base}/guardians/{gid}/invitations/revoke")
    assert rev.status_code == 204
    listed3 = (await office.c.get(f"{office.base}/guardians")).json()
    row3 = next(g for g in listed3 if g["id"] == gid)
    assert row3["invitation_status"] == "revoked"
    assert any(lnk["id"] == link_id and lnk["verification_status"] == "pending" for lnk in row3["links"])

    m = re.search(r"tlm_ginv_[A-Za-z0-9_-]+", msg_body)
    assert m is not None
    old_token = m.group(0)
    async with world.client() as c:
        assert (await accept(c, old_token)).status_code == 404

    # 8. Re-send after revoke, accept -> account active, pending link still denies child until verified
    sent2 = await office.c.post(f"{office.base}/guardians/{gid}/invitations/send")
    assert sent2.status_code == 201
    msg2_body = FakeSMTP.inbox[-1].get_body(preferencelist=("plain",)).get_content()
    m2 = re.search(r"tlm_ginv_[A-Za-z0-9_-]+", msg2_body)
    assert m2 is not None
    new_token = m2.group(0)

    async with world.client() as c:
        assert (await accept(c, new_token)).status_code == 201
        await c.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        await c.post("/sessions/context", json={"school_id": office.school.sid, "context_type": "guardian"})
        assert (await c.get("/family/children")).json() == []

        # Verify link -> child visible
        assert (await office.c.post(f"{office.base}/guardian-links/{link_id}/verify")).status_code == 200
        children = (await c.get("/family/children")).json()
        assert len(children) == 1

    listed4 = (await office.c.get(f"{office.base}/guardians")).json()
    row4 = next(g for g in listed4 if g["id"] == gid)
    assert row4["invitation_status"] == "active"
