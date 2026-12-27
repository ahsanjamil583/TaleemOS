"""Multi-week lesson plans, their review and syllabus coverage, over HTTP against a disposable database."""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.setup.models import Section, Subject, Term
from app.modules.staff.models import TeachingAssignment

START = date.today()
DAY = lambda n: str(START + timedelta(days=n))  # noqa: E731


class Planner:
    def __init__(self, school, owner, teacher) -> None:
        self.school, self.owner, self.teacher = school, owner, teacher
        self.base = f"/schools/{school.sid}/planning"

    async def send(self, method: str, path: str, body=None, *, c=None, status: int = 200):
        r = await (c or self.teacher).request(method, f"{self.base}{path}", json=body)
        assert r.status_code == status, f"{path}: {r.status_code} {r.text}"
        return None if status == 204 else r.json() if status < 400 else r.json()["detail"]

    def plan(self, *weeks, submit=False, removed=(), section="a", subject="maths") -> dict:
        ids = self.school.ids
        return {
            "section_id": ids[section], "subject_id": ids[subject], "term_id": ids["term"],
            "submit_for_review": submit, "weeks": list(weeks), "removed_weeks": list(removed),
        }  # fmt: skip

    async def save(self, *weeks, c=None, status: int = 200, **more):
        return await self.send("POST", "/lesson-plans", self.plan(*weeks, **more), c=c, status=status)


def week(n: int, **more) -> dict:
    return {
        "week_number": n, "week_start": DAY(7 * n), "week_end": DAY(7 * n + 5), "topics": [{"title": f"Topic {n}"}],
        "objectives": "Line one\nLine two", "activities": "Group work", "resources": "Chart", "homework": "Page 4",
        "assessment": "Quiz", **more,
    }  # fmt: skip


def again(row: dict, **more) -> dict:
    keep = ("week_key", "week_number", "week_start", "week_end", "topics", "objectives", "activities")
    return {k: row[k] for k in (*keep, "resources", "homework", "assessment")} | {"base_version": row["version"]} | more


def fields(detail) -> dict:
    return {".".join(map(str, e["loc"][1:])): e["msg"] for e in detail}


@pytest.fixture
async def planner(world):  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    async with world.operator() as op:
        school = await make_school(world, op, starts=START, ends=START + timedelta(days=200))
    sid = uuid.UUID(school.sid)
    async with world.db() as db:
        section = await db.get(Section, uuid.UUID(school.ids["a"]))
        term = Term(school_id=sid, school_year_id=section.school_year_id, code="T1", name="First Term",
                    starts_on=START, ends_on=START + timedelta(days=90))  # fmt: skip
        urdu = Subject(school_id=sid, code="U", name="Urdu")
        db.add_all([term, urdu])
        await db.flush()
        school.ids |= {"term": str(term.id), "urdu": str(urdu.id)}
        db.add(
            TeachingAssignment(
                school_id=sid, staff_profile_id=uuid.UUID(school.ids["t1"]), section_id=section.id,
                subject_id=uuid.UUID(school.ids["maths"]), starts_on=START,
            )
        )  # fmt: skip
        await db.commit()
    async with world.client() as owner, world.client() as teacher:
        yield Planner(school, await signed_in(school, owner, "owner"), await signed_in(school, teacher, "t1"))


async def test_draft_edit_submit_return_and_review(world, planner) -> None:  # noqa: F811
    p = planner
    rows = await p.save(week(1), week(2, objectives="", activities="", topics=[]), week(3))
    assert [(r["week_number"], r["version"], r["status"]) for r in rows] == [(n, 1, "draft") for n in (1, 2, 3)]
    assert rows[0]["objectives"] == "Line one\nLine two" and rows[0]["created_by"] == "t1"
    # A draft may be incomplete, a submission may not.
    seen = fields(await p.save(*map(again, rows), submit=True, status=422))
    assert set(seen) == {"weeks.1.topics", "weeks.1.objectives", "weeks.1.activities"}
    rows = await p.save(again(rows[0]), again(rows[1], objectives="Add", activities="Sums", topics=[{"title": "topic 1"}, {"title": "New"}]),
                        again(rows[2]), submit=True)  # fmt: skip
    # Unchanged drafts are submitted as they are; the edited one is a new version.
    assert [(r["version"], r["status"]) for r in rows] == [(1, "submitted"), (2, "submitted"), (1, "submitted")]
    assert rows[1]["topics"][0] == rows[0]["topics"][0], "the same title is the same syllabus topic"

    first = f"/lesson-plans/{rows[0]['id']}/review"
    await p.send("POST", first, {}, status=403)
    assert fields(await p.send("POST", first, {"decision": "returned"}, c=p.owner, status=422)) == {
        "comment": "Tell the teacher what to change"
    }
    back = await p.send("POST", first, {"decision": "returned", "comment": "Add groups"}, c=p.owner)
    assert (back["status"], back["reviewed_by"]) == ("returned", "Owner")
    await p.send("POST", first, {}, c=p.owner, status=409)
    done = await p.send("POST", f"/lesson-plans/{rows[2]['id']}/review", {"comment": "Good"}, c=p.owner)
    assert done["status"] == "reviewed"

    rows = await p.save(again(rows[0], week_start=DAY(8)), again(rows[1]), again(rows[2]), submit=True)
    assert [(r["version"], r["status"]) for r in rows] == [(2, "submitted"), (2, "submitted"), (1, "reviewed")]
    history = await p.send("GET", f"/lesson-plans/{rows[0]['week_key']}/history")
    assert [(h["version"], h["status"], h["review_comment"]) for h in history] == [
        (2, "submitted", None), (1, "returned", "Add groups")]  # fmt: skip
    await p.send("POST", first, {}, c=p.owner, status=409)
    # Editing a reviewed week keeps the reviewed version in its history.
    rows = await p.save(again(rows[2], homework="Page 9"))
    assert rows[2]["status"] == "draft" and rows[2]["version"] == 2


async def test_week_dates_numbers_removal_and_stale_edits(world, planner) -> None:  # noqa: F811
    p = planner
    rows = await p.save(week(1), week(2))
    seen = fields(
        await p.save(
            week(1), week(4, week_end=DAY(1)), week(5, week_end=DAY(60)), week(6, week_start=DAY(15), week_end=DAY(16)),
            week(7), week(7, week_start=DAY(56), week_end=DAY(57), topics=[{"title": " "}]), status=422,
        )
    )  # fmt: skip
    assert seen == {
        "weeks.0.week_number": "Week 1 is already in this plan",
        "weeks.0.week_start": "These dates overlap with week 1",
        "weeks.1.week_end": "End date must be on or after the start date",
        "weeks.2.week_end": "A week can be at most 7 days long",
        "weeks.3.week_start": "These dates overlap with week 2",
        "weeks.5.week_number": "Week 7 is already in this plan",
        "weeks.5.topics": "A topic needs a title",
    }
    # Two weeks can swap dates in one save.
    a, b = rows
    swap = (again(a, week_start=b["week_start"], week_end=b["week_end"]), again(b, week_start=a["week_start"], week_end=a["week_end"]))
    rows = await p.save(*swap)
    assert [r["week_number"] for r in rows] == [2, 1]
    assert "changed since" in await p.save(again(a), status=409)
    rows = await p.save(removed=[a["week_key"]])
    assert [r["week_number"] for r in rows] == [2]
    assert "removed" in await p.save(again(a), status=409)
    assert (await p.save(week(1, week_start=DAY(14), week_end=DAY(18))))[1]["week_number"] == 1
    await p.save(status=422)


async def test_syllabus_topics_and_coverage(world, planner) -> None:  # noqa: F811
    p, ids = planner, planner.school.ids
    body = {"section_id": ids["a"], "subject_id": ids["maths"], "term_id": ids["term"], "title": " Fractions "}
    await p.send("POST", "/syllabus", body, status=403)
    topic = await p.send("POST", "/syllabus", body, c=p.owner)
    assert (topic["title"], topic["term"], topic["coverage_percent"]) == ("Fractions", "First Term", 0)
    assert "title" in fields(await p.send("POST", "/syllabus", {**body, "title": "fractions"}, c=p.owner, status=422))
    path = f"/syllabus/{topic['id']}"
    for bad in (-1, 101, 5.5):
        await p.send("PATCH", f"{path}/progress", {"coverage_percent": bad}, status=422)
    for good in (100, 0, 65):
        assert (await p.send("PATCH", f"{path}/progress", {"coverage_percent": good}))["coverage_percent"] == good
    rows = await p.save(week(1, topics=[{"id": topic["id"]}, {"title": "Decimals"}]))
    assert [t["title"] for t in rows[0]["topics"]] == ["Fractions", "Decimals"]
    assert [t["title"] for t in await p.send("GET", "/syllabus")] == ["Decimals", "Fractions"]
    assert "week 1" in await p.send("DELETE", path, c=p.owner, status=409)
    await p.save(again(rows[0], topics=[{"title": "Decimals"}]))
    await p.send("DELETE", path, status=403)
    await p.send("DELETE", path, c=p.owner, status=204)
    assert "weeks.0.topics" in fields(await p.save(week(2, topics=[{"id": topic["id"]}]), status=422))


async def test_teachers_keep_to_their_classes_and_schools_stay_apart(world, planner) -> None:  # noqa: F811
    p = planner
    mine = await p.save(week(1))
    for place in ({"section": "b"}, {"subject": "urdu"}):
        await p.save(week(1), status=403, **place)
        theirs = await p.save(week(1), c=p.owner, **place)
        assert len(theirs) == 1
    assert [r["id"] for r in await p.send("GET", "/lesson-plans")] == [mine[0]["id"]]
    assert len(await p.send("GET", "/lesson-plans", c=p.owner)) == 3
    assert await p.send("GET", f"/lesson-plans/{theirs[0]['week_key']}/history") == []
    other_topic = theirs[0]["topics"][0]["id"]
    await p.send("PATCH", f"/syllabus/{other_topic}/progress", {"coverage_percent": 5}, status=404)
    async with world.client() as c:
        await signed_in(p.school, c, "t2")
        assert await p.send("GET", "/lesson-plans", c=c) == []
        assert await p.send("GET", "/syllabus", c=c) == []
    async with world.operator() as op:
        other = await make_school(world, op, starts=START, ends=START + timedelta(days=200))
    async with world.client() as c:
        await signed_in(other, c, "owner")
        await p.send("GET", "/lesson-plans", c=c, status=403)
        away = Planner(other, c, c)
        assert await away.send("GET", "/lesson-plans") == []
        await away.send("POST", f"/lesson-plans/{mine[0]['id']}/review", {}, status=404)
        assert "section_id" in fields(await away.send("POST", "/lesson-plans", p.plan(week(1)), status=422))
        async with world.db() as db:
            assert await db.scalar(select(Term.id).where(Term.school_id == uuid.UUID(other.sid))) is None
        body = {**p.plan(week(1)), "section_id": other.ids["a"], "subject_id": other.ids["maths"]}
        assert "term_id" in fields(await away.send("POST", "/lesson-plans", body, status=422))
