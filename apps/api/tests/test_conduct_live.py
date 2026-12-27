"""Conduct cases from staff to parent, over HTTP against a disposable database."""

import uuid

from sqlalchemy import select
from tests.test_documents_live import pupil
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.guardians.models import Guardian, StudentGuardianLink


async def test_parent_reads_only_the_message_written_for_them(world, office) -> None:  # noqa: F811
    student = await pupil(world, office)
    async with world.db() as db:
        guardian = await db.scalar(
            select(Guardian)
            .join(StudentGuardianLink, StudentGuardianLink.guardian_id == Guardian.id)
            .where(StudentGuardianLink.student_id == uuid.UUID(student))
        )
        guardian_id, email = str(guardian.id), guardian.email
    cases = f"{office.base}/conduct/cases"
    body = {
        "student_id": student, "incident_date": str(TODAY), "category": "behaviour",
        "private_narrative": "Very bad behaviour", "guardian_summary": "  ", "share_with_guardian": True,
    }  # fmt: skip
    r = await office.c.post(cases, json=body)
    assert r.status_code == 422 and "message for the parent" in r.json()["detail"]
    r = await office.c.post(cases, json={**body, "share_with_guardian": False})
    assert r.status_code == 200, r.text
    case = f"{cases}/{r.json()['id']}"
    r = await office.c.post(f"{case}/actions", json={"action_taken": "Spoke with the class teacher"})
    assert r.status_code == 200, r.text

    async with world.client() as parent:
        assert (await accept(parent, await office.invite(guardian_id))).status_code == 201
        await parent.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": office.school.sid, "context_type": "guardian"})
        portal = f"{office.base}/family/children/{student}/conduct"
        r = await parent.get(portal)
        assert (r.status_code, r.json()) == (200, [])

        message = {"guardian_summary": "Please talk with your child", "share_with_guardian": True}
        assert (await parent.put(f"{case}/guardian-message", json=message)).status_code == 403
        assert (await office.c.put(f"{case}/guardian-message", json=message)).status_code == 204
        r = await parent.get(portal)
        assert [m["guardian_summary"] for m in r.json()] == ["Please talk with your child"]
        assert "Very bad" not in r.text and "class teacher" not in r.text
        assert (await parent.get(cases)).status_code == 403
        other = f"{office.base}/family/children/{uuid.uuid4()}/conduct"
        assert (await parent.get(other)).status_code == 403

        saved = (await office.c.get(cases)).json()[0]
        assert saved["student_name"] and saved["private_narrative"] == "Very bad behaviour"
        assert [a["action_taken"] for a in saved["actions"]] == ["Spoke with the class teacher"]
        r = await office.c.put(f"{case}/guardian-message", json={**message, "share_with_guardian": False})
        assert r.status_code == 204
        assert (await parent.get(portal)).json() == []
