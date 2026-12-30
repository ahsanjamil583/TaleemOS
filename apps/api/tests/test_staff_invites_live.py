"""Staff invitations by email, over HTTP against a disposable database."""

import asyncio
import smtplib
import uuid
from datetime import date, timedelta

from sqlalchemy import func, select, update

from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.tenancy.models import Membership, Role, RoleGrant, StaffInvitation, User
from tests.test_guardian_invites_live import address, office  # noqa: F401
from tests.test_hybrid_flows_live import PASSWORD, FakeSMTP, pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

STAFF_PASSWORD = "Staff-Pass-42"


async def send(office, email: str, role: str = "principal"):  # noqa: F811
    async with office.world.db() as db:
        role_id = await db.scalar(
            select(Role.id).where(Role.school_id == uuid.UUID(office.school.sid), Role.code == role)
        )
    body = {"email": email, "full_name": "Kashif Ahmed", "role_id": str(role_id)}
    return await office.c.post(f"{office.base}/staff-invitations", json=body)


async def invite(office, email: str, role: str = "principal") -> str:  # noqa: F811
    r = await send(office, email, role)
    assert r.status_code == 201, r.text
    mail = FakeSMTP.inbox[-1]
    assert mail["To"] == email
    token = mail.get_content().split("/staff-invite#token=")[1].split()[0]
    assert r.json()["email_sent"] is True and r.json()["invite_url"] is None
    assert token not in r.text
    return token


async def preview(c, token: str):
    return await c.post("/staff-invitations/preview", json={"token": token})


async def accept(c, token: str, password: str = STAFF_PASSWORD):
    return await c.post("/staff-invitations/accept", json={"token": token, "password": password})


async def test_new_principal_joins_from_the_email(world, office) -> None:  # noqa: F811
    email = address("principal")
    token = await invite(office, email)
    text = FakeSMTP.inbox[-1].get_content()
    assert "Timetable School" in text and "Principal" in text
    async with world.client() as c:
        assert (await preview(c, token)).json() == {
            "school_name": "Timetable School",
            "full_name": "Kashif Ahmed",
            "role_name": "Principal",
            "login_identifier": email,
            "has_account": False,
        }
        assert (await accept(c, token, "short")).status_code == 422
        results = await asyncio.gather(*(accept(c, token) for _ in range(2)))
        assert sorted(r.status_code for r in results) == [201, 404]
        assert not c.cookies, "accepting must not open a session"
        r = await c.post("/sessions", json={"identifier": email, "password": STAFF_PASSWORD})
        assert r.status_code == 200, r.text
        r = await c.post(
            "/sessions/context", json={"school_id": office.school.sid, "context_type": "staff"}
        )
        assert r.status_code == 200, r.text
        mine = (await c.get("/me")).json()["memberships"]
        assert [(m["roles"], m["role_names"]) for m in mine] == [(["principal"], ["Principal"])]
        async with world.db() as db:
            ended = RoleGrant.__table__.update().where(
                RoleGrant.membership_id.in_(
                    select(Membership.id)
                    .join(User, User.id == Membership.user_id)
                    .where(User.email == email)
                )
            )
            await db.execute(ended.values(ends_on=date.today() - timedelta(days=1)))
            await db.commit()
        assert (await c.get("/me")).json()["memberships"][0]["role_names"] == []
    async with world.db() as db:
        roles = await db.scalars(
            select(Role.code)
            .join(RoleGrant, RoleGrant.role_id == Role.id)
            .join(Membership, Membership.id == RoleGrant.membership_id)
            .join(User, User.id == Membership.user_id)
            .where(User.email == email)
        )
        assert list(roles) == ["principal"]


async def test_existing_account_must_prove_its_password(world, office) -> None:  # noqa: F811
    email = await world.add_user("veteran")
    token = await invite(office, email, "teacher")
    async with world.client() as c:
        assert (await preview(c, token)).json()["has_account"] is True
        assert (await accept(c, token)).status_code == 401
        assert (await accept(c, token, PASSWORD)).status_code == 201
        for password, expected in ((STAFF_PASSWORD, 401), (PASSWORD, 200)):
            r = await c.post("/sessions", json={"identifier": email, "password": password})
            assert r.status_code == expected


async def test_sending_again_replaces_the_link_and_revoked_links_fail(world, office) -> None:  # noqa: F811
    email = address("again")
    first, second = await invite(office, email), await invite(office, email)
    async with world.client() as c:
        assert (await preview(c, first)).status_code == 404
        assert (await preview(c, second)).status_code == 200
        rows = (await office.c.get(f"{office.base}/staff-invitations")).json()
        mine = [i for i in rows if i["email"] == email and not i["revoked_at"]]
        assert len(mine) == 1
        r = await office.c.post(f"{office.base}/staff-invitations/{mine[0]['id']}/revoke")
        assert r.status_code == 204
        assert (await accept(c, second)).status_code == 404

        third = await invite(office, email)
        async with world.db() as db:
            await db.execute(
                update(StaffInvitation)
                .where(StaffInvitation.email == email)
                .values(expires_at=func.now() - timedelta(minutes=1))
            )
            await db.commit()
        assert (await accept(c, third)).status_code == 404


async def test_a_failed_email_gives_the_link_to_the_inviter(world, office) -> None:  # noqa: F811
    FakeSMTP.fail = smtplib.SMTPAuthenticationError(535, b"no")
    r = await send(office, address("nomail"))
    assert r.status_code == 201 and r.json()["email_sent"] is False
    token = r.json()["invite_url"].split("/staff-invite#token=")[1]
    async with world.client() as c:
        assert (await accept(c, token)).status_code == 201


async def test_accounts_that_must_not_be_taken_over(world, office) -> None:  # noqa: F811
    waiting, blocked, imported, own = (address(n) for n in ("wait", "block", "import", "own"))
    async with world.operator() as op:
        today = date.today()
        second = await make_school(world, op, starts=today, ends=today + timedelta(days=200))
    async with world.db() as db:
        db.add(User(email=waiting, full_name="W", account_state="invited"))
        db.add(
            User(
                email=blocked,
                full_name="B",
                account_state="suspended",
                password_hash=LocalTestIdentityAdapter().hash_password(PASSWORD),
            )
        )
        for email, school_id in ((imported, uuid.UUID(second.sid)), (own, uuid.UUID(office.school.sid))):
            user = User(email=email, full_name="I", account_state="active")
            db.add(user)
            await db.flush()
            db.add(
                Membership(
                    school_id=school_id, user_id=user.id, context_type="staff", status="active"
                )
            )
        await db.commit()
    async with world.client() as c:
        for email in (waiting, blocked, imported):
            token = await invite(office, email)
            assert (await preview(c, token)).status_code == 409
            assert (await accept(c, token, PASSWORD)).status_code == 409
        # This school's own imported person may choose a first password.
        assert (await accept(c, await invite(office, own))).status_code == 201
