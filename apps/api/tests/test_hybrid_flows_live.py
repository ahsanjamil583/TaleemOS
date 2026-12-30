"""End-to-end checks of both hybrid flows over HTTP against a real PostgreSQL.

These commit data, so they run only when TALEEMOS_TEST_DATABASE_URL points at a
disposable, migrated database whose name ends in "_test". Otherwise they skip.
"""

import asyncio
import os
import re
import smtplib
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.engine import make_url

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.adapter import LocalTestIdentityAdapter
from app.modules.auth.models import AuthThrottleAttempt, OtpChallenge
from app.modules.auth.totp import _hotp_value
from app.modules.platform.models import Plan, Subscription
from app.modules.registration.models import OwnerActivation, SchoolRegistrationRequest
from app.modules.tenancy.models import Membership, School, User

TEST_URL = os.environ.get("TALEEMOS_TEST_DATABASE_URL", "")

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.skipif(
        not TEST_URL or not (make_url(TEST_URL).database or "").endswith("_test"),
        reason="TALEEMOS_TEST_DATABASE_URL is not set to a disposable *_test database",
    ),
]

PASSWORD = "Correct-Horse-9"
APP_PASSWORD = "abcd efgh ijkl mnop"
OTP_SECRET = "live-test-otp-secret-" + "x" * 32


class FakeSMTP:
    """Stands in for smtplib.SMTP. No test here can reach a real mail server."""

    inbox: list = []
    steps: list = []
    fail: Exception | None = None

    def __init__(self, host, port, timeout) -> None:
        FakeSMTP.steps = [("connect", host, port)]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def starttls(self, context) -> None:
        self.steps.append(("starttls", context.check_hostname))

    def login(self, user, password) -> None:
        self.steps.append(("login", user, password))
        if FakeSMTP.fail:
            raise FakeSMTP.fail

    def send_message(self, message, to_addrs) -> None:
        self.steps.append(("send", to_addrs))
        FakeSMTP.inbox.append(message)


class World:
    def __init__(self, app) -> None:
        self.app = app
        self.tag = uuid.uuid4().hex[:8]
        self._n = 0
        self.mfa_steps: dict[str, int] = {}

    def db(self):
        return self.app.state.db_session_factory()

    @asynccontextmanager
    async def client(self):
        # A distinct address per client keeps one test's throttle out of another's.
        self._n += 1
        transport = httpx.ASGITransport(app=self.app, client=(f"{self.tag}-{self._n}", 1))
        async with httpx.AsyncClient(transport=transport, base_url="http://test/api/v1") as c:

            async def csrf(request):
                token = c.cookies.get("taleemos_csrf")
                if token:
                    request.headers["X-CSRF-Token"] = token

            c.event_hooks["request"].append(csrf)
            yield c

    async def add_user(self, name: str, **fields) -> str:
        email = f"{name}-{self.tag}@example.test"
        async with self.db() as db:
            db.add(
                User(
                    email=email,
                    full_name=name,
                    account_state="active",
                    password_hash=LocalTestIdentityAdapter().hash_password(PASSWORD),
                    **fields,
                )
            )
            await db.commit()
        return email

    async def enrol(self, c) -> str:
        enrolled = await c.post("/sessions/mfa/enroll")
        assert enrolled.status_code == 200, enrolled.text
        secret = enrolled.json()["secret"]
        step = int(time.time() // 30)
        done = await c.post("/sessions/mfa/confirm", json={"code": _hotp_value(secret, step)})
        assert done.status_code == 200, done.text
        assert done.json()["mfa_verified"] is True
        return secret

    @asynccontextmanager
    async def operator(self):
        email = await self.add_user(f"op{self._n}", is_platform_operator=True)
        async with self.client() as c:
            r = await c.post(
                "/sessions",
                json={"identifier": email, "password": PASSWORD, "audience": "platform"},
            )
            assert r.status_code == 200, r.text
            await self.enrol(c)
            yield c

    def application(self, name: str, **overrides) -> dict:
        return {
            "school_name": f"{name} School",
            "requested_slug": f"{name}-{self.tag}",
            "owner_full_name": "Ayesha Khan",
            "owner_email": f"{name}-{self.tag}@example.test",
            "plan_code": f"plan-{self.tag}",
            **overrides,
        }

    async def apply(self, c, name: str, **overrides) -> dict:
        r = await c.post("/registration/requests", json=self.application(name, **overrides))
        assert r.status_code == 201, r.text
        return r.json()

    async def request_code(self, c, sub: dict) -> str:
        """Press "Send verification code" and read the message that arrives."""
        r = await c.post("/registration/requests/send-code", json=track(sub))
        assert r.status_code == 200, r.text
        if sub["contact_channel"] == "phone":
            return r.json()["dev_verification_code"]
        code = re.search(r"\b\d{6}\b", FakeSMTP.inbox[-1].get_content())[0]
        assert r.json()["delivery"] == "sent" and r.json()["dev_verification_code"] is None
        assert code not in r.text
        return code

    async def verify(self, c, sub: dict, code: str):
        return await c.post("/registration/requests/verify", json={**track(sub), "code": code})

    async def challenges(self, name: str) -> list[OtpChallenge]:
        async with self.db() as db:
            rows = await db.scalars(
                select(OtpChallenge)
                .where(OtpChallenge.destination == f"{name}-{self.tag}@example.test")
                .order_by(OtpChallenge.created_at)
            )
            return list(rows)

    async def skip_cooldown(self) -> None:
        async with self.db() as db:
            await db.execute(
                update(OtpChallenge).values(
                    created_at=OtpChallenge.created_at - timedelta(seconds=31)
                )
            )
            await db.commit()

    async def apply_and_verify(self, c, name: str, **overrides) -> dict:
        sub = await self.apply(c, name, **overrides)
        r = await self.verify(c, sub, await self.request_code(c, sub))
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "pending_review"
        return sub

    async def school_count(self, slug: str) -> int:
        async with self.db() as db:
            return await db.scalar(
                select(func.count()).select_from(School).where(School.slug == slug)
            )


def track(sub: dict) -> dict:
    return {"tracking_ref": sub["tracking_ref"], "tracking_token": sub["tracking_token"]}


def other_code(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


def token_from(activation: dict) -> str:
    """The link is emailed, and shown to the operator only when nothing was sent."""
    if activation["channel"] == "phone":
        return activation["dev_activation_url"].split("#token=")[1]
    assert activation["delivery"] == "sent" and activation["dev_activation_url"] is None
    mail = next(m for m in reversed(FakeSMTP.inbox) if m["To"] == activation["destination"])
    return re.search(r"#token=(\S+)", mail.get_content())[1]


@pytest.fixture
async def world(monkeypatch):
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    FakeSMTP.inbox, FakeSMTP.fail = [], None
    settings = Settings(
        database_url=TEST_URL,
        runtime_database_url=None,
        app_env="test",
        external_delivery_enabled=False,
        allow_dev_verification_codes=True,
        allow_test_mfa_fallback=False,
        mfa_enforced=True,
        # Always overridden: the developer's own .env may hold a real account.
        smtp_host="smtp.gmail.com",
        smtp_port=587,
        smtp_username="sender@example.test",
        smtp_app_password=APP_PASSWORD,
        smtp_from="sender@example.test",
        otp_hmac_secret=OTP_SECRET,
        anthropic_api_key=None,
        groq_api_key=None,
        nvidia_api_key=None,
        ocr_provider=None,
        ocr_model=None,
    )
    app = create_app(settings)
    w = World(app)
    async with w.db() as db:
        db.add(
            Plan(
                code=f"plan-{w.tag}",
                name="Test plan",
                monthly_price_paisa=100_000,
                max_students=500,
                max_campuses=2,
                included_modules=["attendance"],
                is_active=True,
            )
        )
        await db.commit()
    yield w
    await app.state.db_engine.dispose()


# ------------------------------------------------------ hybrid auth ----


async def test_admin_login_refuses_non_operators_and_issues_no_session(world) -> None:
    email = await world.add_user("teacher")
    async with world.client() as c:
        r = await c.post(
            "/sessions", json={"identifier": email, "password": PASSWORD, "audience": "platform"}
        )
        assert r.status_code == 403
        assert "taleemos_session" not in c.cookies
        # The same credentials work on the school page.
        r = await c.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 200
        assert r.json()["audience"] == "school"


async def test_operator_needs_mfa_and_the_admin_page(world) -> None:
    email = await world.add_user("operator", is_platform_operator=True)
    async with world.client() as c:
        r = await c.post(
            "/sessions", json={"identifier": email, "password": PASSWORD, "audience": "platform"}
        )
        body = r.json()
        assert body["mfa_required"] and not body["mfa_verified"]
        assert body["mfa_enrollment_required"] is True
        # Password alone opens nothing.
        assert (await c.get("/platform/schools")).status_code == 403
        assert (await c.get("/platform/registration-requests")).status_code == 403

        await world.enrol(c)
        assert (await c.get("/platform/schools")).status_code == 200
        me = (await c.get("/me")).json()
        assert me["audience"] == "platform" and me["is_platform_operator"] is True

    # MFA-verified, but through the school page: still refused.
    async with world.client() as c:
        async with world.db() as db:
            await db.execute(
                update(User)
                .where(User.email == email)
                .values(mfa_enabled=False, mfa_secret=None)
            )
            await db.commit()
        r = await c.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 200
        await world.enrol(c)
        r = await c.get("/platform/schools")
        assert r.status_code == 403
        assert "administrator page" in r.json()["detail"]


async def test_password_alone_cannot_replace_an_enrolled_authenticator(world) -> None:
    email = await world.add_user("mfaowner", is_platform_operator=True)
    login = {"identifier": email, "password": PASSWORD, "audience": "platform"}
    async with world.client() as c:
        await c.post("/sessions", json=login)
        await world.enrol(c)
    async with world.client() as c:
        r = await c.post("/sessions", json=login)
        assert r.json()["mfa_enrollment_required"] is False
        assert (await c.post("/sessions/mfa/enroll")).status_code == 403
        assert (await c.post("/sessions/mfa/confirm", json={"code": "000000"})).status_code == 403


async def test_mfa_guesses_are_capped_across_fresh_sign_ins(world) -> None:
    email = await world.add_user("brute", is_platform_operator=True)
    login = {"identifier": email, "password": PASSWORD, "audience": "platform"}
    async with world.client() as c:
        await c.post("/sessions", json=login)
        await world.enrol(c)
    codes = []
    for _ in range(12):
        async with world.client() as c:
            codes.append(
                (await c.post("/sessions", json={**login, "mfa_code": "not-it"})).status_code
            )
    assert codes[:10] == [401] * 10
    assert codes[10:] == [429, 429]


async def test_mfa_can_be_switched_off_and_back_on(world) -> None:
    email = await world.add_user("nomfa", is_platform_operator=True)
    login = {"identifier": email, "password": PASSWORD, "audience": "platform"}
    settings = world.app.state.settings
    async with world.client() as c:
        await c.post("/sessions", json=login)
        await world.enrol(c)

    settings.mfa_enforced = False
    async with world.client() as c:
        r = await c.post("/sessions", json=login)
        assert r.status_code == 200 and r.json()["mfa_required"] is False
        assert (await c.get("/platform/schools")).status_code == 200
        assert (await c.get("/me")).json()["mfa_required"] is False
        # A password alone still cannot replace the enrolled authenticator.
        assert (await c.post("/sessions/mfa/enroll")).status_code == 403
        # Back on, the session that is already open is asked for a code.
        settings.mfa_enforced = True
        assert (await c.get("/platform/schools")).status_code == 403
        # Production ignores the switch.
        settings.mfa_enforced, settings.app_env = False, "production"
        assert (await c.get("/platform/schools")).status_code == 403


# ------------------------------------------- method B: self-registration ----


async def test_full_self_registration_flow(world) -> None:
    slug = f"crescent-{world.tag}"
    async with world.client() as applicant, world.operator() as op:
        options = (await applicant.get("/registration/options")).json()
        assert {"channel": "email", "mode": "external"} in options["channels"]

        sub = await world.apply(applicant, "crescent")
        # Applying sends nothing; the applicant asks for the code.
        assert FakeSMTP.inbox == []
        code = await world.request_code(applicant, sub)
        r = await world.verify(applicant, sub, code)
        assert r.status_code == 200 and r.json()["status"] == "pending_review"
        assert r.json()["email_verified"] is True and r.json()["email_verified_at"]

        # Nothing exists yet: no school and no account.
        assert await world.school_count(slug) == 0
        async with world.db() as db:
            assert (
                await db.scalar(
                    select(User.id).where(User.email == f"crescent-{world.tag}@example.test")
                )
            ) is None

        # Operator asks a question, applicant answers.
        rid = sub["request_id"]
        base = f"/platform/registration-requests/{rid}"
        assert (await op.post(f"{base}/request-info", json={})).status_code == 422
        r = await op.post(f"{base}/request-info", json={"note": "Which board?"})
        assert r.status_code == 200
        st = (await applicant.post("/registration/requests/status", json=track(sub))).json()
        assert st["status"] == "info_requested" and st["review_note"] == "Which board?"
        r = await applicant.post(
            "/registration/requests/respond", json={**track(sub), "message": "Punjab board"}
        )
        assert r.json()["status"] == "pending_review"
        listed = (
            await op.get("/platform/registration-requests?status_filter=pending_review")
        ).json()
        mine = next(x for x in listed if x["id"] == rid)
        assert mine["applicant_response"] == "Punjab board"
        assert mine["existing_account"] is False

        # Two approvals at the same moment provision exactly one school.
        results = await asyncio.gather(
            *(op.post(f"{base}/approve", json={"subscription_status": "trial"}) for _ in range(2))
        )
        assert sorted(r.status_code for r in results) == [200, 409]
        assert await world.school_count(slug) == 1
        approved = next(r for r in results if r.status_code == 200).json()
        assert (await op.post(f"{base}/reject", json={"note": "late"})).status_code == 409
        async with world.db() as db:
            assert (
                await db.scalar(
                    select(Subscription.status).where(
                        Subscription.school_id == uuid.UUID(approved["school_id"])
                    )
                )
            ) == "trial"

        email = f"crescent-{world.tag}@example.test"
        # Not usable until activated, and password reset is not a way round it.
        r = await applicant.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 401
        sent = len(FakeSMTP.inbox)
        r = await applicant.post("/auth/password/reset-request", json={"email": email})
        assert r.status_code == 200 and len(FakeSMTP.inbox) == sent
        st = (await applicant.post("/registration/requests/status", json=track(sub))).json()
        assert st["status"] == "approved" and st["activation_pending"] is True
        assert "token" not in str({k: v for k, v in st.items() if k != "tracking_ref"}).lower()

        # A reissued link replaces the first one.
        old = token_from(approved["owner_activation"])
        r = await op.post(f"/platform/schools/{approved['school_id']}/owner-activation")
        assert r.status_code == 200, r.text
        new = token_from(r.json())
        body = {"password": PASSWORD}
        assert (
            await applicant.post("/registration/activate", json={**body, "token": old})
        ).status_code == 401
        r = await applicant.post("/registration/activate", json={**body, "token": new})
        assert r.status_code == 200 and r.json()["login_identifier"] == email
        assert (
            await applicant.post("/registration/activate", json={**body, "token": new})
        ).status_code == 401
        r = await op.post(f"/platform/schools/{approved['school_id']}/owner-activation")
        assert r.status_code == 409

    # The owner signs in on the ordinary page and reaches the setup wizard.
    async with world.client() as owner:
        r = await owner.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 200 and r.json()["mfa_enrollment_required"] is True
        await world.enrol(owner)
        me = (await owner.get("/me")).json()
        assert me["memberships"][0]["roles"] == ["owner"]
        assert me["email_verified"] is True
        sid = approved["school_id"]
        r = await owner.get(f"/schools/{sid}/setup/state")
        assert r.status_code == 200, r.text
        assert r.json()["all_completed"] is False
        r = await owner.post(
            f"/schools/{sid}/setup/campuses", json={"code": "NORTH", "name": "North Campus"}
        )
        assert r.status_code in (200, 201), r.text
        assert (await owner.get("/platform/schools")).status_code == 403


async def test_phone_verified_owner_signs_in_with_the_phone(world) -> None:
    digits = str(uuid.uuid4().int)[:9]
    async with world.client() as c, world.operator() as op:
        r = await c.post(
            "/registration/requests", json=world.application("nophone", contact_channel="phone")
        )
        assert r.status_code == 422
        sub = await world.apply_and_verify(
            c, "phone", contact_channel="phone", owner_phone=f"03{digits[:2]}-{digits[2:]}"
        )
        r = await op.post(
            f"/platform/registration-requests/{sub['request_id']}/approve", json={}
        )
        assert r.status_code == 200, r.text
        act = r.json()["owner_activation"]
        assert act["channel"] == "phone"
        r = await c.post(
            "/registration/activate",
            json={"token": token_from(act), "password": PASSWORD},
        )
        assert r.json()["login_identifier"] == f"03{digits}"
        r = await c.post(
            "/sessions",
            json={"identifier": f"03{digits[:2]}-{digits[2:]}", "password": PASSWORD},
        )
        assert r.status_code == 200, r.text
    async with world.db() as db:
        user = await db.scalar(select(User).where(User.phone == f"03{digits}"))
        # The unproven email is not turned into an identity.
        assert user.email is None and user.phone_verified_at and not user.email_verified_at


async def test_existing_user_is_attached_only_when_the_operator_opts_in(world) -> None:
    email = await world.add_user("veteran")
    async with world.client() as c, world.operator() as op:
        sub = await world.apply_and_verify(c, "second", owner_email=email)
        listed = (await op.get("/platform/registration-requests")).json()
        assert next(x for x in listed if x["id"] == sub["request_id"])["existing_account"] is True
        url = f"/platform/registration-requests/{sub['request_id']}/approve"
        assert (await op.post(url, json={})).status_code == 409
        assert await world.school_count(f"second-{world.tag}") == 0
        r = await op.post(url, json={"reuse_existing_user": True})
        assert r.status_code == 200, r.text
        assert r.json()["owner_activation"] is None
        # Their own password is untouched.
        r = await c.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 200


async def test_an_operator_account_cannot_become_a_school_owner(world) -> None:
    email = await world.add_user("opapplicant", is_platform_operator=True)
    async with world.client() as c, world.operator() as op:
        # Refused once the address is proven, before it reaches the review list.
        sub = await world.apply(c, "opschool", owner_email=email)
        r = await world.verify(c, sub, await world.request_code(c, sub))
        assert r.status_code == 409 and "cannot be used" in r.json()["detail"]

        # Became an operator while the application was already waiting.
        late = await world.add_user("lateop")
        sub = await world.apply_and_verify(c, "lateschool", owner_email=late)
        async with world.db() as db:
            await db.execute(update(User).where(User.email == late).values(is_platform_operator=True))
            await db.commit()
        r = await op.post(
            f"/platform/registration-requests/{sub['request_id']}/approve",
            json={"reuse_existing_user": True},
        )
        assert r.status_code == 409 and "cannot be used" in r.json()["detail"]

        # The operator's own "create school" form.
        r = await op.post(
            "/platform/schools",
            json={
                "slug": f"byhand-{world.tag}",
                "name": "By Hand School",
                "plan_code": f"plan-{world.tag}",
                "subscription_status": "active",
                "owner_email": email.upper(),
                "owner_name": "Bilal Ahmed",
                "reuse_existing_user": True,
            },
        )
        assert r.status_code == 409 and "cannot be used" in r.json()["detail"]
    for slug in ("opschool", "lateschool", "byhand"):
        assert await world.school_count(f"{slug}-{world.tag}") == 0


async def test_unverified_rejected_and_duplicate_applications(world) -> None:
    async with world.client() as c, world.operator() as op:
        unverified = await world.apply(c, "draft")
        base = "/platform/registration-requests"
        r = await op.post(f"{base}/{unverified['request_id']}/approve", json={})
        assert r.status_code == 409

        # An unverified application does not block the real owner of the address.
        real = await world.apply_and_verify(c, "draft")
        await world.skip_cooldown()
        code = await world.request_code(c, unverified)
        r = await world.verify(c, unverified, code)
        assert r.status_code == 409 and "under review" in r.json()["detail"]
        # Refused for another reason, so the code itself is not spent.
        assert (await world.challenges("draft"))[-1].status == "pending"

        r = await op.post(f"{base}/{real['request_id']}/reject", json={"note": "Not a school"})
        assert r.json()["status"] == "rejected"
        r = await op.post(f"{base}/{real['request_id']}/approve", json={})
        assert r.status_code == 409
    assert await world.school_count(f"draft-{world.tag}") == 0


async def test_expired_activation_is_refused(world) -> None:
    async with world.client() as c, world.operator() as op:
        ok = await world.apply_and_verify(c, "late2")
        r = await op.post(f"/platform/registration-requests/{ok['request_id']}/approve", json={})
        token = token_from(r.json()["owner_activation"])
        async with world.db() as db:
            past = datetime.now(timezone.utc) - timedelta(minutes=1)
            await db.execute(update(OwnerActivation).values(expires_at=past))
            await db.commit()
        r = await c.post("/registration/activate", json={"token": token, "password": PASSWORD})
        assert r.status_code == 401


async def test_tracking_needs_the_token_and_guesses_are_capped(world) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "track")
        wrong = {"tracking_ref": sub["tracking_ref"], "tracking_token": "x" * 40}
        codes = [
            (await c.post("/registration/requests/status", json=wrong)).status_code
            for _ in range(21)
        ]
        assert codes == [404] * 20 + [429]
        async with world.db() as db:
            assert await db.scalar(select(func.count()).select_from(AuthThrottleAttempt)) > 0


# ----------------------------------------------- email verification codes ----


async def test_code_is_mailed_over_starttls_and_stored_only_as_a_mac(world, caplog) -> None:
    caplog.set_level("DEBUG")
    async with world.client() as c:
        sub = await world.apply(c, "mail")
        code = await world.request_code(c, sub)
        assert (await world.verify(c, sub, other_code(code))).status_code == 400
    # TLS with hostname checking comes before the password; spaces are removed.
    assert FakeSMTP.steps == [
        ("connect", "smtp.gmail.com", 587),
        ("starttls", True),
        ("login", "sender@example.test", "abcdefghijklmnop"),
        ("send", [f"mail-{world.tag}@example.test"]),
    ]
    row = (await world.challenges("mail"))[0]
    assert row.expires_at - row.created_at == timedelta(minutes=10)
    assert row.failed_attempts == 1 and row.status == "pending"
    assert len(row.code_mac) == 64 and code not in row.code_mac
    for secret in (code, "abcdefghijklmnop", APP_PASSWORD, OTP_SECRET):
        assert secret not in caplog.text


async def test_expired_code_is_refused_and_a_new_one_works(world) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "late")
        code = await world.request_code(c, sub)
        async with world.db() as db:
            past = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.execute(
                update(OtpChallenge)
                .where(OtpChallenge.destination == f"late-{world.tag}@example.test")
                .values(expires_at=past)
            )
            await db.commit()
        r = await world.verify(c, sub, code)
        assert r.status_code == 400 and "expired" in r.json()["detail"]
        st = (await c.post("/registration/requests/status", json=track(sub))).json()
        assert st["status"] == "pending_verification" and st["email_verified"] is False
        await world.skip_cooldown()
        assert (await world.verify(c, sub, await world.request_code(c, sub))).status_code == 200


async def test_resend_waits_30_seconds_and_cancels_the_old_code(world) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "again")
        first = await world.request_code(c, sub)
        r = await c.post("/registration/requests/send-code", json=track(sub))
        assert r.status_code == 429 and "Please wait" in r.json()["detail"]
        assert 1 <= int(r.headers["Retry-After"]) <= 30
        assert len(FakeSMTP.inbox) == 1

        await world.skip_cooldown()
        second = await world.request_code(c, sub)
        if first != second:
            assert (await world.verify(c, sub, first)).status_code == 400
        assert (await world.verify(c, sub, second)).status_code == 200
        assert [x.status for x in await world.challenges("again")] == ["superseded", "consumed"]


async def test_simultaneous_requests_send_one_code(world) -> None:
    async with world.client() as c:
        # Two applications for one address, so no application lock hides the race.
        subs = [await world.apply(c, "race") for _ in range(2)]
        results = await asyncio.gather(
            *(c.post("/registration/requests/send-code", json=track(s)) for s in subs)
        )
        assert sorted(r.status_code for r in results) == [200, 429]
        assert len(FakeSMTP.inbox) == 1


async def test_five_wrong_codes_lock_the_challenge(world) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "guess")
        code = await world.request_code(c, sub)
        replies = [await world.verify(c, sub, other_code(code)) for _ in range(5)]
        assert [r.status_code for r in replies] == [400] * 4 + [429]
        assert "4 attempts left" in replies[0].json()["detail"]
        # The right code no longer helps.
        assert (await world.verify(c, sub, code)).status_code == 400
        assert (await world.challenges("guess"))[0].status == "locked"
        await world.skip_cooldown()
        assert (await world.verify(c, sub, await world.request_code(c, sub))).status_code == 200


async def test_a_code_is_spent_once_even_by_concurrent_requests(world) -> None:
    async with world.client() as c:
        subs = [await world.apply(c, "once") for _ in range(2)]
        code = await world.request_code(c, subs[0])
        results = await asyncio.gather(*(world.verify(c, s, code) for s in subs))
        assert sorted(r.status_code for r in results) == [200, 400]
        winner = subs[0] if results[0].status_code == 200 else subs[1]
        assert (await world.verify(c, winner, code)).status_code == 409
        assert [x.status for x in await world.challenges("once")] == ["consumed"]


async def test_a_code_is_bound_to_its_address(world) -> None:
    async with world.client() as c:
        mine, theirs = await world.apply(c, "mine"), await world.apply(c, "theirs")
        code = await world.request_code(c, mine)
        if await world.request_code(c, theirs) != code:
            assert (await world.verify(c, theirs, code)).status_code == 400
        assert (await world.verify(c, mine, code)).status_code == 200


async def test_smtp_failure_is_reported_and_can_be_retried_at_once(world, caplog) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "down")
        FakeSMTP.fail = smtplib.SMTPAuthenticationError(535, b"sender@example.test rejected")
        r = await c.post("/registration/requests/send-code", json=track(sub))
        assert r.status_code == 502 and "could not send" in r.json()["detail"]
        assert "535" not in r.text and "sender@" not in r.text
        assert "SMTPAuthenticationError" in caplog.text and "sender@" not in caplog.text
        assert (await world.challenges("down"))[0].status == "delivery_failed"

        FakeSMTP.fail = None
        assert (await world.verify(c, sub, await world.request_code(c, sub))).status_code == 200


async def test_codes_per_address_are_capped_hourly(world) -> None:
    async with world.client() as c:
        sub = await world.apply(c, "flood")
        for _ in range(6):
            await world.request_code(c, sub)
            await world.skip_cooldown()
        r = await c.post("/registration/requests/send-code", json=track(sub))
        assert r.status_code == 429 and "hour" in r.json()["detail"]


async def test_one_address_field_cannot_name_two_recipients(world) -> None:
    async with world.client() as c:
        for address in ("a@x.example,b@y.example", "a,b@x.example", "<a@x.example>"):
            r = await c.post(
                "/registration/requests", json=world.application("multi", owner_email=address)
            )
            assert r.status_code == 422


async def test_without_smtp_email_is_closed_even_in_development(world) -> None:
    world.app.state.settings.smtp_app_password = None
    async with world.client() as c:
        channels = (await c.get("/registration/options")).json()["channels"]
        assert channels == [{"channel": "phone", "mode": "development"}]
        r = await c.post("/registration/requests", json=world.application("nosmtp"))
        assert r.status_code == 503


async def test_review_endpoints_are_closed_to_everyone_else(world) -> None:
    email = await world.add_user("nosy")
    rid = uuid.uuid4()
    async with world.client() as c:
        assert (await c.get("/platform/registration-requests")).status_code == 401
        await c.post("/sessions", json={"identifier": email, "password": PASSWORD})
        for path, body in (
            (f"/platform/registration-requests/{rid}/approve", {}),
            (f"/platform/registration-requests/{rid}/reject", {"note": "no"}),
            (f"/platform/registration-requests/{rid}/request-info", {"note": "no"}),
            (f"/platform/schools/{rid}/owner-activation", None),
        ):
            assert (await c.post(path, json=body)).status_code == 403


async def test_without_any_delivery_route_applications_are_closed(world) -> None:
    world.app.state.settings.allow_dev_verification_codes = False
    world.app.state.settings.smtp_username = None
    async with world.client() as c:
        assert (await c.get("/registration/options")).json()["channels"] == []
        r = await c.post("/registration/requests", json=world.application("closed"))
        assert r.status_code == 503


# ------------------------------------------------ method A: by operator ----


async def test_manual_registration_without_a_password(world) -> None:
    slug = f"manual-{world.tag}"
    email = f"manual-{world.tag}@example.test"
    payload = {
        "slug": slug,
        "name": "Manual School",
        "plan_code": f"plan-{world.tag}",
        "subscription_status": "active",
        "owner_email": email,
        "owner_name": "Bilal Ahmed",
    }
    async with world.client() as c, world.operator() as op:
        r = await op.post("/platform/schools", json=payload)
        assert r.status_code in (200, 201), r.text
        assert r.json()["subscription_status"] == "active"
        token = token_from(r.json()["owner_activation"])
        assert (await op.post("/platform/schools", json=payload)).status_code == 409

        async def pending() -> bool:
            rows = (await op.get("/platform/schools")).json()
            return next(x for x in rows if x["slug"] == slug)["owner_activation_pending"]

        assert await pending() is True
        r = await c.post(
            "/registration/activate", json={"token": token, "password": PASSWORD}
        )
        assert r.status_code == 200
        assert await pending() is False
        r = await c.post("/sessions", json={"identifier": email, "password": PASSWORD})
        assert r.status_code == 200

        # The older contract, with a password, still works and needs no link.
        r = await op.post(
            "/platform/schools",
            json={
                **payload,
                "slug": f"{slug}-2",
                "owner_email": f"m2-{world.tag}@example.test",
                "owner_password": PASSWORD,
            },
        )
        assert r.status_code in (200, 201) and r.json()["owner_activation"] is None


async def test_both_methods_provision_equivalent_schools(world) -> None:
    from app.modules.tenancy.models import Campus, Role, RolePermission

    async with world.client() as c, world.operator() as op:
        sub = await world.apply_and_verify(c, "viaself")
        r = await op.post(f"/platform/registration-requests/{sub['request_id']}/approve", json={})
        ids = [r.json()["school_id"]]
        r = await op.post(
            "/platform/schools",
            json={
                "slug": f"viaop-{world.tag}",
                "name": "Via operator",
                "plan_code": f"plan-{world.tag}",
                "owner_email": f"viaop-{world.tag}@example.test",
                "owner_name": "Via Operator",
            },
        )
        ids.append(r.json()["school_id"])

    shapes = []
    async with world.db() as db:
        for sid in map(uuid.UUID, ids):
            perms = await db.execute(
                select(Role.code, RolePermission.permission_key)
                .join(RolePermission, RolePermission.role_id == Role.id)
                .where(Role.school_id == sid)
            )
            counts = [
                await db.scalar(select(func.count()).select_from(m).where(m.school_id == sid))
                for m in (Campus, Membership, Subscription)
            ]
            shapes.append((sorted(map(tuple, perms.all())), counts))
    assert shapes[0] == shapes[1]
    assert shapes[0][1] == [1, 1, 1]
