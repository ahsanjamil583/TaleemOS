"""Saving something a second time must work, over HTTP against a disposable database."""

import uuid

from sqlalchemy import select
from tests.test_guardian_invites_live import address, office  # noqa: F401
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.setup.models import SchoolSetting


async def test_any_text_can_be_saved_previewed_and_published(world, office) -> None:  # noqa: F811
    url = f"{office.base}/notification-templates"
    for text in ("Light School wrote about Sarim.", "Any {words} {at all}, 50% {student_name} }"):
        body = {"template_key": "attendance.absence", "locale": "en", "channel": "sms", "body": text}
        saved = await office.c.post(url, json={**body, "required_placeholders": ["date"]})
        assert saved.status_code == 201, saved.text
        one = f"{url}/{saved.json()['id']}"
        r = await office.c.post(f"{one}/preview", json={})
        assert r.status_code == 200 and r.json()["rendered_body"] == text, r.text
        assert (await office.c.post(f"{one}/publish")).json()["status"] == "published"
    assert saved.json()["version"] == 2


async def test_other_settings_can_be_saved_twice(world, office) -> None:  # noqa: F811
    guardian = await office.guardian(email=address("parent"))
    for sms in (True, False):
        r = await office.c.put(f"{office.base}/guardians/{guardian}/preferences", json={"consent_sms": sms})
        assert r.status_code == 200 and r.json()["consent_sms"] is sms, r.text
    for days in (90, 120):
        r = await office.c.put(f"{office.base}/retention/audit_events", json={"retention_days": days})
        assert r.status_code == 200 and r.json()["retention_days"] == days, r.text
    async with world.db() as db:
        found = await db.scalar(
            select(SchoolSetting.version).where(
                SchoolSetting.school_id == uuid.UUID(office.school.sid), SchoolSetting.key == "notification_policy"
            )
        )
    seen = found or 0
    for start in ("21:00", "22:00"):
        body = {"value": {"quiet_hours_start": start}, "expected_version": seen}
        r = await office.c.patch(f"{office.base}/settings/notification_policy", json=body)
        assert r.status_code == 200, r.text
        seen = r.json()["version"]
    assert seen == (found or 0) + 2
