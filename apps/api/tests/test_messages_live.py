"""Messages in the school's own words, over HTTP against a disposable database and a fake mail server."""

import smtplib
import uuid
from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, patch

from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, address, office  # noqa: F401
from tests.test_hybrid_flows_live import FakeSMTP, pytestmark, world  # noqa: F401

from app.core.tenancy import set_transaction_school_context
from app.modules.files.models import AuditEvent
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.models import StaffMessageDelivery
from app.modules.notifications.service import portal_release_time
from app.modules.setup.schemas import NotificationPolicyValue
from app.modules.setup.models import Section
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment
from app.modules.tenancy.models import Membership, User


async def test_own_words_reach_the_chosen_parents(world, office) -> None:  # noqa: F811
    url, c = f"{office.base}/messages", office.c
    first, second, silent = address("first"), address("second"), address("silent")
    one, two = await office.guardian(email=first), await office.guardian(email=second)
    # New guardians require email. Keep coverage for existing phone-only records.
    async with world.db() as db:
        legacy = Guardian(school_id=uuid.UUID(office.school.sid), full_name="Legacy guardian", phone="03001234567")
        db.add(legacy)
        await db.commit()
        three = str(legacy.id)
    unlinked = await office.guardian(email=silent)
    for guardian in (one, two, three):
        await office.child(guardian)
    async with world.db() as db:
        links = {
            str(row.guardian_id): str(row.student_id)
            for row in await db.scalars(
                select(StudentGuardianLink).where(StudentGuardianLink.school_id == uuid.UUID(office.school.sid))
            )
        }
    token = await office.invite(one)
    FakeSMTP.inbox.clear()

    async def send(**body):
        return await c.post(url, json={"audience": "all", "body": "School is closed tomorrow.", **body})

    # Nothing but the message is needed, and odd brackets are kept as typed.
    text = "Kal chutti hai! {anything} {student_name} 100% {"
    r = await send(body=text)
    assert r.status_code == 201 and (r.json()["parents"], r.json()["emails_waiting"]) == (3, 0), r.text
    assert FakeSMTP.inbox == [], "no email unless it was chosen"
    assert (await send(body="   ")).status_code == 422
    counts = (await c.get(f"{url}/recipients", params={"audience": "all"})).json()
    assert counts == {"parents": 3, "with_login": 0, "staff": 0, "with_email": 2, "email_available": True}

    # By email: only to parents with an address who have not refused it.
    for consent in (True, False):
        r = await c.put(f"{office.base}/guardians/{two}/preferences", json={"consent_email": consent})
        assert r.status_code == 200
    r = await send(subject="Holiday\r\nBcc: other@example.test", by_email=True)
    assert r.status_code == 201, r.text
    [mail] = FakeSMTP.inbox
    assert mail["To"] == first and mail["Bcc"] is None and "School is closed tomorrow." in mail.get_content()
    sent = (await c.get(url)).json()
    assert [m["emails_sent"] for m in sent] == [1, 0]

    # A failed email is reported and can be sent again once.
    FakeSMTP.fail = smtplib.SMTPAuthenticationError(535, b"no")
    failed = (await send(audience="student", student_id=links[one], by_email=True, body="About {student_name}.")).json()
    assert failed["sent_to"] == "Parents of Sarim Khan" and failed["parents"] == 1
    assert (await c.get(url)).json()[0]["emails_failed"] == 1
    FakeSMTP.fail = None
    assert (await c.post(f"{url}/{failed['id']}/retry-emails")).status_code == 200
    assert "About Sarim Khan." in FakeSMTP.inbox[-1].get_content()
    assert (await c.get(url)).json()[0]["emails_sent"] == 1
    assert (await c.post(f"{url}/{failed['id']}/retry-emails")).status_code == 409
    assert (await send(audience="student", student_id=links[two], body="Only for the second.")).status_code == 201

    # One class: only the parents of pupils in it.
    async with world.db() as db:
        section = await db.scalar(select(Section).where(Section.school_id == uuid.UUID(office.school.sid)))
        section_id = str(section.id)
        db.add(
            Enrolment(
                school_id=section.school_id, student_id=uuid.UUID(links[two]), section_id=section.id,
                school_year_id=section.school_year_id,
                roll_no="1", starts_on=date.today(), status="active",
            )
        )  # fmt: skip
        await db.commit()
    r = await send(audience="section", section_id=section_id, body="For one class.")
    assert r.status_code == 201 and r.json()["parents"] == 1, r.text
    assert (await send(audience="section", section_id=str(uuid.uuid4()))).status_code == 404

    # The parent reads their own messages only, including those from before they joined.
    async with world.client() as parent, world.client() as teacher:
        assert (await accept(parent, token)).status_code in (200, 201)
        r = await parent.post("/sessions", json={"identifier": first, "password": PARENT_PASSWORD})
        assert r.status_code == 200, r.text
        body = {"school_id": office.school.sid, "context_type": "guardian"}
        assert (await parent.post("/sessions/context", json=body)).status_code == 200
        mine = f"{office.base}/family/messages"
        seen = (await parent.get(mine, params={"student_id": links[one]})).json()
        assert [m["body"] for m in seen] == [
            "About Sarim Khan.", "School is closed tomorrow.", "Kal chutti hai! {anything} Sarim Khan 100% {",
        ]  # fmt: skip
        assert (await parent.get(mine, params={"student_id": links[two]})).status_code == 403
        assert (await parent.post(url, json={"audience": "all", "body": "x"})).status_code == 403
        await signed_in(office.school, teacher, "t1")
        assert (await teacher.post(url, json={"audience": "all", "body": "x"})).status_code == 403
        assert (await teacher.get(url)).status_code == 403
    # The test-mode alert list stays separate.
    assert (await c.get(f"{office.base}/notifications/deliveries")).json() == []
    assert unlinked not in links
    async with world.db() as db:
        events = await db.scalars(select(AuditEvent.action).where(AuditEvent.school_id == uuid.UUID(office.school.sid)))
        assert "message.sent" in set(events)


async def test_one_place_also_reaches_staff(world, office) -> None:  # noqa: F811
    url, c, sid = f"{office.base}/messages", office.c, uuid.UUID(office.school.sid)
    parent_mail, clerk_mail = address("parent"), address("clerk")
    guardian = await office.guardian(email=parent_mail)
    await office.child(guardian)
    async with world.db() as db:
        # A clerk has a login but no staff record, and no teaching role.
        clerk = User(email=clerk_mail, full_name="Clerk One", account_state="active")
        left = User(email=address("left"), full_name="Left Already", account_state="active")
        db.add_all([clerk, left])
        await db.flush()
        for user, state in ((clerk, "active"), (left, "suspended")):
            db.add(Membership(school_id=sid, user_id=user.id, context_type="staff", status=state))
        await db.commit()
    FakeSMTP.inbox.clear()
    people = {p["full_name"]: p["membership_id"] for p in (await c.get(f"{url}/staff")).json()}
    assert {"Clerk One", "Teacher t1", "Teacher t2"} <= set(people) and "Left Already" not in people
    owner_name = (await c.get("/me")).json()["full_name"]
    assert owner_name not in people, "the sender is not a recipient"

    async def send(**body):
        r = await c.post(url, json={"body": "Staff meeting at 2pm. {date}", **body})
        assert r.status_code == 201, r.text
        return r.json()

    async def count(**params):
        r = (await c.get(f"{url}/recipients", params=params)).json()
        return r["parents"], r["staff"]

    everyone, teachers = len(people), len(people) - 1
    assert await count(audience="everyone") == (1, everyone)
    assert await count(audience="staff") == (0, everyone)
    assert await count(audience="teachers") == (0, teachers)
    assert await count(audience="all") == (1, 0)

    whole = await send(audience="everyone", subject="Meeting", by_email=True)
    assert (whole["parents"], whole["staff"], whole["sent_to"]) == (1, everyone, "Everyone")
    assert {parent_mail, clerk_mail} <= {m["To"] for m in FakeSMTP.inbox}
    FakeSMTP.fail = smtplib.SMTPAuthenticationError(535, b"no")
    one = await send(audience="staff_member", membership_id=people["Teacher t1"], body="Only for you.", by_email=True)
    assert (one["sent_to"], one["staff"]) == ("Teacher t1", 1)
    FakeSMTP.fail = None
    assert (await c.get(url)).json()[0]["emails_failed"] == 1
    assert (await c.post(f"{url}/{one['id']}/retry-emails")).status_code == 200
    assert (await c.get(url)).json()[0]["emails_sent"] == 1 and "Only for you." in FakeSMTP.inbox[-1].get_content()
    for bad in (str(uuid.uuid4()), None):
        r = await c.post(url, json={"audience": "staff_member", "membership_id": bad, "body": "x"})
        assert r.status_code == 404

    async with world.client() as t1, world.client() as t2:
        await signed_in(office.school, t1, "t1")
        await signed_in(office.school, t2, "t2")
        mine = (await t1.get(f"{url}/mine")).json()
        assert [(m["body"][:13], m["is_new"]) for m in mine] == [("Only for you.", True), ("Staff meeting", True)]
        assert "{date}" not in mine[1]["body"]
        theirs = (await t2.get(f"{url}/mine")).json()
        assert [m["subject"] for m in theirs] == ["Meeting"]
        # Nobody can mark another person's message as read.
        assert (await t2.post(f"{url}/mine/read", json={"ids": [mine[0]["id"]]})).status_code == 204
        assert (await c.get(url)).json()[0]["staff_read"] == 0
        assert (await t1.post(f"{url}/mine/read", json={"ids": [m["id"] for m in mine]})).status_code == 204
        assert [m["staff_read"] for m in (await c.get(url)).json()] == [1, 1]
        assert not any(m["is_new"] for m in (await t1.get(f"{url}/mine")).json())
        for path in (url, f"{url}/staff"):
            assert (await t1.get(path)).status_code == 403
        menu = {i["key"] for i in (await t1.get(f"{office.base}/context")).json()["menu_items"]}
        assert "my_messages" in menu and "notifications" not in menu
    menu = {i["key"] for i in (await c.get(f"{office.base}/context")).json()["menu_items"]}
    assert "notifications" in menu and "my_messages" not in menu

    # Another school sees none of it, even in the database under row security.
    async with world.db() as db:
        await set_transaction_school_context(db, uuid.uuid4(), use_runtime_role=True)
        assert (await db.scalars(select(StaffMessageDelivery.id))).all() == []
        await db.rollback()
        await set_transaction_school_context(db, sid, use_runtime_role=True)
        assert (await db.scalars(select(StaffMessageDelivery.id))).all() != []


async def test_absence_alerts_in_family_inbox(world, office) -> None:  # noqa: F811
    email = address("attendance")
    guardian = await office.guardian(email=email)
    await office.child(guardian)
    await office.child(guardian)
    sid, today = uuid.UUID(office.school.sid), date.today()
    async with world.db() as db:
        child, sibling = list(await db.scalars(select(StudentGuardianLink.student_id).where(
            StudentGuardianLink.school_id == sid, StudentGuardianLink.guardian_id == uuid.UUID(guardian),
        )))
        section = await db.get(Section, uuid.UUID(office.school.ids["a"]))
        enr = Enrolment(
            school_id=sid, student_id=child, section_id=section.id, school_year_id=section.school_year_id,
            roll_no="1", starts_on=today, status="active",
        )
        db.add(enr)
        profile = await db.get(StaffProfile, uuid.UUID(office.school.ids["t1"]))
        db.add(TeachingAssignment(school_id=sid, staff_profile_id=profile.id, section_id=section.id,
                                  subject_id=uuid.UUID(office.school.ids["maths"]), starts_on=today))
        await db.commit()

    base, owner = office.base, office.c
    token = await office.invite(guardian)
    async with world.client() as parent, world.client() as teacher:
        await signed_in(office.school, teacher, "t1")
        assert (await accept(parent, token)).status_code in (200, 201)
        assert (await parent.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})).status_code == 200
        assert (await parent.post("/sessions/context", json={"school_id": str(sid), "context_type": "guardian"})).status_code == 200

        async def inbox(student=child):
            response = await parent.get(f"{base}/family/messages", params={"student_id": str(student)})
            assert response.status_code == 200, response.text
            return [m for m in response.json() if m["subject"] in ("Student absence alert", "Attendance correction")]

        async def submit(day):
            roster = (await owner.get(f"{base}/sections/{section.id}/registers/{day}")).json()
            body = {"section_id": str(section.id), "date": str(day), "expected_version": 0,
                    "roster_version": roster["roster_version"], "marks": [{"enrolment_id": str(enr.id), "status": "A"}]}
            for _ in range(2):
                sent = await teacher.post(f"{base}/registers/submit", json=body, headers={"Idempotency-Key": str(day)})
                assert sent.status_code == 201, sent.text
            return sent.json()["id"]

        async def correct(rid):
            fix = await owner.post(f"{base}/registers/{rid}/corrections", json={
                "expected_version": 1, "reason": "Internal reason", "changes": [{"enrolment_id": str(enr.id), "status": "P"}],
            })
            assert fix.status_code == 200, fix.text

        FakeSMTP.inbox.clear()
        with patch("app.modules.notifications.service.portal_release_time", side_effect=lambda now, *_: now):
            first = await submit(today)
            [alert] = await inbox()
            assert "Sarim Khan" in alert["body"] and "marked absent" in alert["body"]
            assert await inbox(sibling) == []
            assert (await owner.post(f"{base}/notifications/dispatch")).json()["processed_events"] == 0
            await submit(today + timedelta(days=1))
            await correct(first)
            messages = await inbox()
            assert len(messages) == 3 and messages[0]["subject"] == "Attendance correction"
            assert today.strftime("%d %b %Y") in messages[0]["body"]
            assert "Internal reason" not in messages[0]["body"]

        with patch("app.modules.notifications.service.portal_release_time", side_effect=lambda now, *_: now + timedelta(hours=1)):
            waiting = await submit(today + timedelta(days=2))
            assert len(await inbox()) == 3
            await correct(waiting)
        response = await owner.put(f"{base}/guardians/{guardian}/preferences", json={"consent_portal": False})
        assert response.status_code == 200, response.text
        await submit(today + timedelta(days=3))
        history = (await owner.get(f"{base}/notifications/deliveries")).json()
        assert len(history) == 4 and sum(row["status"] == "cancelled" for row in history) == 1
        assert all(row["channel"] == "portal" for row in history)
        assert await inbox() == []
        assert (await owner.post(f"{base}/notifications/deliveries/{history[0]['id']}/retry")).status_code == 404
        from app.workers.models import OutboxEvent
        from app.workers.runner import process_single_event

        async with world.db() as db:
            internal = (await db.scalars(select(OutboxEvent).where(
                OutboxEvent.school_id == sid, OutboxEvent.event_type == "attendance.register_corrected",
            ))).first()
            internal.status = "processing"
            await db.commit()
        adapter = AsyncMock()
        outcome = await process_single_event(
            world.app.state.db_session_factory, internal.id, sid, adapter, enforce_runtime_role=False,
        )
        assert outcome == "skipped"
        adapter.deliver.assert_not_awaited()
        assert FakeSMTP.inbox == []


async def test_absence_quiet_hours_use_school_clock():
    policy = NotificationPolicyValue(quiet_hours_start="21:00", quiet_hours_end="07:00")
    # 21:00 in Karachi is 16:00 UTC. Delivery resumes at 02:00 UTC the next day.
    start = datetime(2026, 12, 30, 16, tzinfo=UTC)
    end = datetime(2026, 12, 31, 2, tzinfo=UTC)
    for instant, expected in [
        (start - timedelta(seconds=1), start - timedelta(seconds=1)),
        (start, end), (end - timedelta(minutes=5), end), (end, end),
    ]:
        assert portal_release_time(instant, policy, "Asia/Karachi") == expected
