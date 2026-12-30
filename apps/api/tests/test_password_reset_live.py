"""Forgot password by emailed code, over HTTP against a disposable database."""

import asyncio
import re
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.models import OtpChallenge, PasswordResetToken
from app.modules.tenancy.models import User
from tests.test_hybrid_flows_live import (  # noqa: F401
    PASSWORD,
    FakeSMTP,
    other_code,
    pytestmark,
    world,
)

NEW = "Brand-New-Pass-7"
REQUEST, VERIFY, CONFIRM = (f"/auth/password/reset-{step}" for step in ("request", "verify", "confirm"))


def mails(email: str) -> list:
    return [m for m in FakeSMTP.inbox if m["To"] == email]


async def ask(c, email: str) -> str:
    """Request a code and read it from the inbox, the only place it may appear."""
    r = await c.post(REQUEST, json={"email": email})
    assert r.status_code == 200, r.text
    code = re.search(r"\b\d{6}\b", mails(email)[-1].get_content())[0]
    assert r.json() == {"expires_in_seconds": 600, "resend_after_seconds": 30}
    return code


async def token_for(c, email: str) -> str:
    r = await c.post(VERIFY, json={"email": email, "code": await ask(c, email)})
    assert r.status_code == 200, r.text
    return r.json()["reset_token"]


async def sign_in(c, email: str, password: str) -> int:
    return (await c.post("/sessions", json={"identifier": email, "password": password})).status_code


async def test_reset_with_emailed_code(world) -> None:  # noqa: F811
    email = await world.add_user("forgot")
    async with world.client() as phone, world.client() as c:
        assert await sign_in(phone, email, PASSWORD) == 200
        for _ in range(5):
            assert await sign_in(c, email, "Wrong-guess-1") == 401
        assert await sign_in(c, email, PASSWORD) == 429

        code = await ask(c, email)
        assert (await c.post(VERIFY, json={"email": email, "code": other_code(code)})).status_code == 400
        r = await c.post(VERIFY, json={"email": f" {email.upper()} ", "code": code})
        assert r.status_code == 200, r.text
        token = r.json()["reset_token"]
        # The code is spent.
        assert (await c.post(VERIFY, json={"email": email, "code": code})).status_code == 400

        assert (await c.post(CONFIRM, json={"token": token, "new_password": "short"})).status_code == 422
        # Two at once: only one may use the token.
        body = {"token": token, "new_password": NEW}
        results = await asyncio.gather(*(c.post(CONFIRM, json=body) for _ in range(2)))
        assert sorted(r.status_code for r in results) == [204, 400]

        assert (await phone.get("/me")).status_code == 401
        notice = mails(email)[-1]
        assert notice["Subject"] == "Your TaleemOS password was changed"
        assert NEW not in notice.get_content()
        # The earlier wrong tries no longer block this person.
        assert await sign_in(c, email, PASSWORD) == 401
        assert await sign_in(c, email, NEW) == 200


async def test_answers_never_reveal_an_account(world) -> None:  # noqa: F811
    real = await world.add_user("real")
    admin = await world.add_user("boss", is_platform_operator=True)
    blocked = await world.add_user("blocked")
    async with world.db() as db:
        await db.execute(update(User).where(User.email == blocked).values(account_state="suspended"))
        await db.commit()
    unknown = f"nobody-{world.tag}@example.test"
    answers = []
    for email in (real, admin, blocked, unknown):
        async with world.client() as c:
            steps = [await c.post(REQUEST, json={"email": email}) for _ in range(2)]
            wrong = "000000"
            if mails(email):
                wrong = other_code(re.search(r"\b\d{6}\b", mails(email)[-1].get_content())[0])
            steps += [await c.post(VERIFY, json={"email": email, "code": wrong}) for _ in range(6)]
            answers.append([(r.status_code, re.sub(r"wait \d+", "wait N", r.text)) for r in steps])
    assert [s for s, _ in answers[0]] == [200, 429, 400, 400, 400, 400, 429, 400]
    assert all(a == answers[0] for a in answers)
    assert len(mails(real)) == 1
    assert not mails(admin) and not mails(blocked) and not mails(unknown)


async def test_expired_replaced_and_foreign_codes_fail(world) -> None:  # noqa: F811
    email, other = await world.add_user("slow"), await world.add_user("other")
    async with world.client() as c:
        first = await ask(c, email)
        # A code for one address does nothing for another.
        await ask(c, other)
        assert (await c.post(VERIFY, json={"email": other, "code": first})).status_code == 400
        async with world.db() as db:
            await db.execute(
                update(OtpChallenge)
                .where(OtpChallenge.destination == email)
                .values(created_at=OtpChallenge.created_at - timedelta(minutes=11),
                        expires_at=OtpChallenge.expires_at - timedelta(minutes=11))
            )
            await db.commit()
        r = await c.post(VERIFY, json={"email": email, "code": first})
        assert r.status_code == 400 and "expired" in r.json()["detail"]

        token = await token_for(c, email)
        async with world.db() as db:
            user_id = await db.scalar(select(User.id).where(User.email == email))
            await db.execute(
                update(PasswordResetToken)
                .where(PasswordResetToken.user_id == user_id)
                .values(expires_at=PasswordResetToken.expires_at - timedelta(minutes=11))
            )
            await db.commit()
        assert (await c.post(CONFIRM, json={"token": token, "new_password": NEW})).status_code == 400
        assert await sign_in(c, email, PASSWORD) == 200


async def test_a_new_operator_cannot_finish_an_old_reset(world) -> None:  # noqa: F811
    email = await world.add_user("promoted")
    async with world.client() as c:
        token = await token_for(c, email)
        async with world.db() as db:
            await db.execute(update(User).where(User.email == email).values(is_platform_operator=True))
            await db.commit()
        assert (await c.post(CONFIRM, json={"token": token, "new_password": NEW})).status_code == 400


async def test_without_email_the_page_says_so(world) -> None:  # noqa: F811
    email = await world.add_user("nomail")
    world.app.state.settings.smtp_username = None
    async with world.client() as c:
        r = await c.post(REQUEST, json={"email": email})
        assert r.status_code == 503 and "school office" in r.json()["detail"]


async def test_production_refuses_codes_on_screen(world) -> None:  # noqa: F811
    settings = Settings(
        **{**world.app.state.settings.model_dump(), "app_env": "production", "allow_dev_verification_codes": True}
    )
    with pytest.raises(RuntimeError, match="ALLOW_DEV_VERIFICATION_CODES"):
        create_app(settings)
