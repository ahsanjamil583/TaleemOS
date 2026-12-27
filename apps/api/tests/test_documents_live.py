"""Issuing cards and certificates over HTTP against a disposable database."""

import base64
import io
import uuid
from datetime import timedelta

from PIL import Image
from pypdf import PdfReader
from sqlalchemy import func, select
from tests.test_guardian_invites_live import office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401

from app.modules.documents.models import IssuedDocument
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment, Student


def words(pdf: bytes) -> str:
    return " ".join(" ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages).split())


async def pupil(world, office) -> str:  # noqa: F811
    guardian = await office.guardian(email=f"{uuid.uuid4().hex[:8]}@example.test")
    await office.child(guardian)
    async with world.db() as db:
        sid = uuid.UUID(office.school.sid)
        student = await db.scalar(select(Student).where(Student.school_id == sid))
        section = await db.get(Section, uuid.UUID(office.school.ids["a"]))
        db.add(
            Enrolment(
                school_id=sid, student_id=student.id, section_id=section.id, roll_no="7",
                school_year_id=section.school_year_id, starts_on=TODAY - timedelta(days=30),
            )
        )  # fmt: skip
        await db.commit()
        return str(student.id)


async def logo(office, content=None) -> str:  # noqa: F811
    out = io.BytesIO()
    Image.new("RGB", (40, 40), "blue").save(out, "PNG")
    kind, raw = content or ("image/png", out.getvalue())
    body = {"filename": "logo.png", "content_type": kind, "content_base64": base64.b64encode(raw).decode()}
    r = await office.c.post(f"{office.base}/files", json=body)
    assert r.status_code == 201, r.text
    return f"file:{r.json()['id']}"


async def test_documents_carry_the_students_details_and_the_logo(world, office) -> None:  # noqa: F811
    student = await pupil(world, office)
    url = await logo(office)
    docs = f"{office.base}/documents"
    for kind in ("id_card", "character_certificate"):
        template = {
            "doc_type": kind, "name": "T1", "header_text": "Light School Attock", "logo_url": url,
            "authorized_signer_name": "   Muhammad Kashif",
        }  # fmt: skip
        r = await office.c.post(f"{docs}/templates", json=template)
        assert r.status_code == 200, r.text
    cards = (await office.c.post(f"{docs}/id-cards/batch", json={"subject_type": "student"})).json()
    assert len(cards) == 1
    pdf = (await office.c.get(f"{docs}/issued/{cards[0]['id']}/pdf")).content
    seen = words(pdf)
    for text in ("Sarim Khan", "Khan Baba", "Light School Attock", "Muhammad Kashif", cards[0]["document_number"][:12]):
        assert text in seen, text
    assert PdfReader(io.BytesIO(pdf)).pages[0].images
    for kind in ("character_certificate", "admission_letter", "achievement_award"):
        body = {"doc_type": kind, "subject_id": student, "remarks": "Winning the science fair"}
        r = await office.c.post(f"{docs}/certificates", json=body)
        assert r.status_code == 200, r.text
        seen = words((await office.c.get(f"{docs}/issued/{r.json()['id']}/pdf")).content)
        assert "Sarim Khan" in seen and "Winning the science fair" in seen, kind
    for kind in ("id_card", "character_certificate", "exam_slip"):
        batch = {"batch_key": f"B-{kind}", "doc_type": kind}
        assert (await office.c.post(f"{docs}/bulk-batches", json=batch)).json()["newly_issued_count"] == 1
        assert (await office.c.post(f"{docs}/bulk-batches", json=batch)).json()["newly_issued_count"] == 0


async def test_preview_saves_nothing_and_refuses_bad_logos(world, office) -> None:  # noqa: F811
    docs = f"{office.base}/documents"
    r = await office.c.post(
        f"{docs}/templates/preview", json={"doc_type": "report_card", "header_text": "Preview School"}
    )
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(r.content)).height == 1200
    async with world.db() as db:
        issued = select(func.count()).where(IssuedDocument.school_id == uuid.UUID(office.school.sid))
        assert await db.scalar(issued) == 0
    text_file = await logo(office, ("text/plain", b"hello"))
    for url in (f"file:{uuid.uuid4()}", "file:../../secret", text_file):
        body = {"doc_type": "id_card", "name": "T1", "header_text": "School", "logo_url": url}
        assert (await office.c.post(f"{docs}/templates", json=body)).status_code == 422, url
    async with world.client() as stranger:
        r = await stranger.post(f"{docs}/templates/preview", json={"doc_type": "id_card"})
        assert r.status_code == 401


async def test_exam_slip_and_published_report_card(world, office) -> None:  # noqa: F811
    student = await pupil(world, office)
    ids, c, base = office.school.ids, office.c, office.base
    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(office.school.sid)))
        plan = await db.get(Plan, current.plan_id)
        with_exams = Plan(
            code=f"t-{uuid.uuid4().hex[:8]}", name="With exams", monthly_price_paisa=0, is_active=False, included_modules=[*plan.included_modules, "exams"],
            max_students=plan.max_students, max_campuses=plan.max_campuses,
        )  # fmt: skip
        db.add(with_exams)
        await db.flush()
        current.plan_id = with_exams.id
        await db.commit()

    async def send(method: str, path: str, body: dict) -> dict:
        r = await c.request(method, f"{base}{path}", json=body)
        assert r.status_code == 200, f"{path}: {r.text}"
        return r.json()

    bands = [{"label": "F", "min_percent": 0, "max_percent": 50}, {"label": "A", "min_percent": 50, "max_percent": 100}]
    scale = await send("POST", "/exams/grading-scales", {"name": "Scale", "bands": bands})
    session = await send(
        "POST", "/exams/sessions",
        {"name": "First Term 2027", "term": "First", "grading_scale_id": scale["id"], "require_approval": False},
    )  # fmt: skip
    for title, kind, marks in (("Algebra", "final", 41), ("Geometry", "class_test", None)):
        paper = await send(
            "POST", "/exams/assessments",
            {"exam_session_id": session["id"], "section_id": ids["a"], "subject_id": ids["maths"], "title": title,
             "assessment_type": kind, "exam_date": str(TODAY), "theory_max_marks": 50, "weight_percent": 50},
        )  # fmt: skip
        entry = {"student_id": student, "status": "absent" if marks is None else "scored", "theory_marks": marks}
        await send("PUT", f"/exams/assessments/{paper['id']}/scores", {"entries": [entry]})
    slip = await c.get(f"{base}/exams/sessions/{session['id']}/roll-slips/{student}/pdf")
    assert slip.status_code == 200
    for text in ("Sarim Khan", "First Term 2027", "Algebra", "Class test", "To be announced"):
        assert text in words(slip.content), text
    result = {"exam_session_id": session["id"], "student_id": student, "teacher_comment": "Works hard"}
    snap = await send("POST", "/results/submit", result)
    published = await send("POST", f"/results/{snap['id']}/publish", {})
    card = await c.get(f"{base}/results/{snap['id']}/report-card.pdf")
    assert card.status_code == 200
    for text in ("Sarim Khan", "First Term 2027", "82%", "Absent", "Works hard", f"{published['percentage_text']}%"):
        assert text in words(card.content), text
