"""Exam results from marks to the parent's report card, over HTTP against a disposable database."""

import io
import uuid
from datetime import date, timedelta

from PIL import Image
from sqlalchemy import select
from tests.test_documents_live import pupil, words
from tests.test_guardian_invites_live import PARENT_PASSWORD, accept, address, office  # noqa: F401
from tests.test_homework_imports_live import TODAY
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.files.models import AuditEvent
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.platform.models import Plan, Subscription


class Exam:
    """Two papers for section A, each wrongly given 100% as the old screen did."""

    def __init__(self, office, student: str) -> None:  # noqa: F811
        self.c, self.base, self.ids, self.student = office.c, office.base, office.school.ids, student

    async def send(self, method: str, path: str, body: dict | None = None, *, c=None, status: int = 200):
        r = await (c or self.c).request(method, f"{self.base}{path}", json=body)
        assert r.status_code == status, f"{path}: {r.status_code} {r.text}"
        return r.json() if status == 200 else r.json()["detail"]

    async def mark(self, paper: int, marks: int | None, state: str = "scored", status: int = 200):
        entry = {"student_id": self.student, "status": state, "theory_marks": marks}
        return await self.send(
            "PUT", f"/exams/assessments/{self.papers[paper]}/scores", {"entries": [entry]}, status=status
        )

    async def weigh(self, *weights, status: int = 200, c=None):
        rows = [{"assessment_id": p, "weight_percent": w} for p, w in zip(self.papers, weights, strict=False)]
        return await self.send("PUT", f"{self.place}/weights", {"weights": rows}, status=status, c=c)

    async def submit(self, c=None, status: int = 200):
        body = {"exam_session_id": self.session, "student_id": self.student, "teacher_comment": "Works hard"}
        return await self.send("POST", "/results/submit", body, c=c, status=status)

    async def row(self, c=None):
        rows = (await self.send("GET", f"{self.place}/results", c=c))["students"]
        return next(r for r in rows if r["student_id"] == self.student)


async def exam(world, office) -> Exam:  # noqa: F811
    e = Exam(office, await pupil(world, office))
    async with world.db() as db:
        current = await db.scalar(select(Subscription).where(Subscription.school_id == uuid.UUID(office.school.sid)))
        plan = await db.get(Plan, current.plan_id)
        with_exams = Plan(
            code=f"t-{uuid.uuid4().hex[:8]}", name="With exams", monthly_price_paisa=0, is_active=False,
            included_modules=[*plan.included_modules, "exams"],
            max_students=plan.max_students, max_campuses=plan.max_campuses,
        )  # fmt: skip
        db.add(with_exams)
        await db.flush()
        current.plan_id = with_exams.id
        await db.commit()
    bands = [{"label": "F", "min_percent": 0, "max_percent": 50}, {"label": "A", "min_percent": 50, "max_percent": 100}]
    scale = await e.send("POST", "/exams/grading-scales", {"name": "Scale", "bands": bands})
    body = {"name": "First Term 2027", "term": "First", "grading_scale_id": scale["id"]}
    e.session = (await e.send("POST", "/exams/sessions", body))["id"]
    e.place = f"/exams/sessions/{e.session}/sections/{e.ids['a']}"
    e.papers = []
    for title in ("Mathematics", "Urdu"):
        body = {
            "exam_session_id": e.session, "section_id": e.ids["a"], "subject_id": e.ids["maths"], "title": title,
            "assessment_type": "midterm", "exam_date": str(TODAY), "theory_max_marks": 100, "weight_percent": 100,
        }  # fmt: skip
        e.papers.append((await e.send("POST", "/exams/assessments", body))["id"])
    return e


async def signed_in(school, c, name: str):
    await school.sign_in(c, name)
    r = await c.post("/sessions/context", json={"school_id": school.sid, "context_type": "staff"})
    assert r.status_code == 200, r.text
    return c


async def test_result_goes_from_teacher_to_owner_to_parent(world, office) -> None:  # noqa: F811
    e = await exam(world, office)
    async with world.db() as db:
        link = await db.scalar(select(StudentGuardianLink).where(StudentGuardianLink.student_id == uuid.UUID(e.student)))
        guardian = await db.get(Guardian, link.guardian_id)
        link_id, guardian_id, email = link.id, str(guardian.id), guardian.email
    async with world.client() as teacher, world.client() as parent:
        await signed_in(office.school, teacher, "t1")
        await e.mark(0, 70)
        # The state the user was stuck in: 200%, so nothing can be submitted.
        assert "200%" in await e.submit(teacher, status=422)
        assert (await e.row(teacher))["missing"] == ["Urdu"]
        await e.weigh(50, 50, c=teacher, status=403)
        assert "110%" in await e.weigh(60, 50, status=422)
        await e.weigh(100, status=422)
        await e.weigh(50, 50)
        assert "missing" in await e.submit(teacher, status=409)
        await e.mark(1, 81)
        assert (await e.row())["percentage"] == "75.5"

        snap = await e.submit(teacher)
        assert snap["status"] == "submitted"
        path = f"/results/{snap['id']}"
        card = f"{e.base}{path}/report-card.pdf"
        await e.send("POST", f"{path}/approve", {}, c=teacher, status=403)
        await e.send("POST", f"{path}/reject", {"comment": "no"}, c=teacher, status=403)
        await e.send("POST", f"{path}/publish", c=teacher, status=403)
        await e.send("POST", f"{path}/publish", status=409)
        row = await e.row()
        assert (row["submitted_by"], row["submitted_by_me"], row["out_of_date"]) == ("t1", False, False)
        assert row["parents_with_access"] == 0
        draft = await office.c.get(f"{e.base}{path}/report-card/preview")
        assert draft.headers["content-type"] == "image/png" and Image.open(io.BytesIO(draft.content)).height == 1200
        assert "DRAFT" in words((await office.c.get(card)).content)

        token = await office.invite(guardian_id)
        assert (await accept(parent, token)).status_code == 201
        await parent.post("/sessions", json={"identifier": email, "password": PARENT_PASSWORD})
        await parent.post("/sessions/context", json={"school_id": office.school.sid, "context_type": "guardian"})
        family = f"{e.base}/family/children/{e.student}/results"
        for _ in range(2):  # hidden while submitted, and still while approved
            assert (await parent.get(family)).json() == []
            assert (await parent.get(card)).status_code == 404
            await office.c.post(f"{e.base}{path}/approve", json={"comment": "Checked"})
        assert (await e.row())["snapshot"]["status"] == "approved"

        await e.send("POST", f"{path}/publish")
        assert [r["id"] for r in (await parent.get(family)).json()] == [snap["id"]]
        pdf = await parent.get(card)
        assert pdf.status_code == 200
        text = words(pdf.content)
        assert all(w in text for w in ("Sarim Khan", "75.5%", "Works hard", "50%")) and "DRAFT" not in text
        assert (await e.row())["parents_with_access"] == 1
        await e.send("POST", f"{path}/reject", {"comment": "late"}, status=409)
        # Parents reach no staff list, draft tools or decisions.
        for method, p in (("GET", "/results"), ("GET", f"{e.place}/results"), ("POST", f"{path}/publish")):
            await e.send(method, p, c=parent, status=403)
        async with world.db() as db:
            (await db.get(StudentGuardianLink, link_id)).can_view_academics = False
            await db.commit()
        assert (await parent.get(family)).status_code == 403
        assert (await parent.get(card)).status_code == 403
    async with world.db() as db:
        actions = set(await db.scalars(select(AuditEvent.action).where(AuditEvent.school_id == uuid.UUID(office.school.sid))))
    assert {"exams.assessment_weights.updated", "exams.result_snapshot.published"} <= actions


async def test_self_approval_changed_marks_and_rejection(world, office) -> None:  # noqa: F811
    e = await exam(world, office)
    await e.weigh(50, 50)
    await e.mark(0, 70)
    await e.mark(1, 80)
    mine = await e.submit()
    assert "someone else" in await e.send("POST", f"/results/{mine['id']}/approve", {}, status=403)
    assert (await e.row())["submitted_by_me"] is True
    async with world.client() as teacher:
        await signed_in(office.school, teacher, "t1")
        for change in (lambda: e.mark(1, 90), lambda: e.weigh(40, 60)):
            snap = await e.submit(teacher)
            await change()
            assert (await e.row())["out_of_date"] is True
            assert "changed" in await e.send("POST", f"/results/{snap['id']}/approve", {}, status=409)
        snap = await e.submit(teacher)
        path = f"/results/{snap['id']}"
        await e.send("POST", f"{path}/reject", {"comment": "  "}, status=422)
        rejected = await e.send("POST", f"{path}/reject", {"comment": "Check Urdu"})
        assert (rejected["status"], rejected["review_comment"]) == ("rejected", "Check Urdu")
        await e.send("POST", f"{path}/publish", status=409)
        assert (await e.submit(teacher))["snapshot_version"] == snap["snapshot_version"] + 1


async def test_an_exempt_paper_gives_its_weight_to_the_others(world, office) -> None:  # noqa: F811
    e = await exam(world, office)
    await e.weigh(50, 50)
    await e.mark(0, 64)
    await e.mark(1, None, "exempt")
    assert (await e.submit())["percentage_text"] == "64.0"
    await e.mark(0, None, "exempt")
    assert "exempt" in await e.submit(status=422)


async def test_marks_need_the_right_class_and_schools_stay_apart(world, office) -> None:  # noqa: F811
    e = await exam(world, office)
    await e.weigh(50, 50)
    await e.mark(0, 60)
    await e.mark(1, 60)
    snap = await e.submit()
    stranger = {"student_id": str(uuid.uuid4()), "status": "scored", "theory_marks": 5}
    path = f"/exams/assessments/{e.papers[0]}/scores"
    assert "class" in await e.send("PUT", path, {"entries": [stranger]}, status=422)
    async with world.operator() as op:
        other = await make_school(world, op, starts=date.today(), ends=date.today() + timedelta(days=200))
    async with world.client() as c:
        await signed_in(other, c, "owner")
        for base in (e.base, f"/schools/{other.sid}"):
            for p in (f"/results/{snap['id']}/report-card.pdf", f"{e.place}/results"):
                assert (await c.get(f"{base}{p}")).status_code in (403, 404), p


async def test_a_school_may_skip_the_second_person(world, office) -> None:  # noqa: F811
    e = await exam(world, office)
    scales = await e.send("GET", "/exams/grading-scales")
    body = {"name": "Class test", "term": "First", "grading_scale_id": scales[0]["id"], "require_approval": False}
    session = await e.send("POST", "/exams/sessions", body)
    paper = {
        "exam_session_id": session["id"], "section_id": e.ids["a"], "subject_id": e.ids["maths"], "title": "Quiz",
        "assessment_type": "quiz", "exam_date": str(TODAY), "theory_max_marks": 10, "weight_percent": 100,
    }  # fmt: skip
    e.papers, e.session = [(await e.send("POST", "/exams/assessments", paper))["id"]], session["id"]
    await e.mark(0, 9)
    snap = await e.submit()
    assert snap["status"] == "approved"
    assert (await e.send("POST", f"/results/{snap['id']}/publish"))["status"] == "published"
