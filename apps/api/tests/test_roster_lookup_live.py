"""Roster import accepts year/section names or codes, and never guesses between two.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import base64
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import school  # noqa: F401

from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, SchoolYear

TODAY = date.today()


async def add_year(world, school, code: str, name: str) -> str:  # noqa: F811
    async with world.db() as db:
        year = SchoolYear(
            school_id=uuid.UUID(school.sid),
            code=code,
            name=name,
            starts_on=TODAY + timedelta(days=400),
            ends_on=TODAY + timedelta(days=700),
        )
        db.add(year)
        await db.commit()
        return str(year.id)


async def add_section(world, school, code, name, *, level=None, year=None, campus=None) -> str:  # noqa: F811
    """Copy section A, changing only what is given (level/campus are new names)."""
    async with world.db() as db:
        sid = uuid.UUID(school.sid)
        base = await db.get(Section, uuid.UUID(school.ids["a"]))
        level_id, campus_id = base.class_level_id, base.campus_id
        if level:
            row = ClassLevel(school_id=sid, code=level, name=level, sort_order=8)
            db.add(row)
            await db.flush()
            level_id = row.id
        if campus:
            row = Campus(school_id=sid, code=campus[:3], name=campus)
            db.add(row)
            await db.flush()
            campus_id = row.id
        section = Section(
            school_id=sid,
            campus_id=campus_id,
            school_year_id=uuid.UUID(year) if year else base.school_year_id,
            class_level_id=level_id,
            code=code,
            name=name,
        )
        db.add(section)
        await db.commit()
        return str(section.id)


async def upload(client, school, csv: str, kind: str = "students") -> dict:  # noqa: F811
    """Stage and validate a file; returns {batch, rows}."""
    url = f"/schools/{school.sid}/imports"
    r = await client.post(
        url,
        json={
            "import_type": kind,
            "filename": "roster.csv",
            "content_base64": base64.b64encode(csv.encode()).decode(),
        },
    )
    assert r.status_code == 201, r.text
    batch = r.json()["batch"]
    r = await client.post(
        f"{url}/{batch['id']}/map", json={"column_mapping": batch["column_mapping"]}
    )
    assert r.status_code == 200, r.text
    return r.json()


async def check(client, school, *pairs: tuple[str, str]) -> list[dict]:  # noqa: F811
    lines = [f"A-{i},Pupil {i},{y},{s},{i}" for i, (y, s) in enumerate(pairs, 1)]
    header = "admission_no,student_name,year,section,roll_no"
    return (await upload(client, school, "\n".join([header, *lines]) + "\n"))["rows"]


@pytest.mark.parametrize(
    ("year", "section"),
    [
        ("Year", "Section A"),
        ("Y", "a"),
        ("Year", "a"),
        ("Y", "Section A"),
        ("  yEaR ", " SECTION   a "),
        ("y", "A"),
        ("Year", "Grade 7 Section A"),
        ("Year", "Grade 7-Section A"),
        ("Y", "grade 7 A"),
    ],
)
async def test_names_and_codes_import_into_the_right_section(world, school, year, section) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        csv = (
            "admission_no,student_name,year,section,roll_no\n"
            f"A-1,Pupil One,{year},{section},1\n"
        )
        result = await upload(owner, school, csv)
        assert result["rows"][0]["errors"] == []
        url = f"/schools/{school.sid}/imports/{result['batch']['id']}"
        # Nothing is written before approval, and a second commit adds nothing.
        assert (await owner.post(f"{url}/commit")).status_code in (400, 409, 422)
        assert (await owner.post(f"{url}/approve")).status_code == 200
        assert (await owner.post(f"{url}/commit")).json()["committed_rows"] == 1
        assert (await owner.post(f"{url}/commit")).json()["already_committed"] is True
    async with world.db() as db:
        found = (
            await db.scalars(
                select(Enrolment.section_id).where(Enrolment.school_id == uuid.UUID(school.sid))
            )
        ).all()
        assert [str(s) for s in found] == [school.ids["a"]]


async def test_unknown_values_list_what_is_available(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        rows = await check(owner, school, ("1999", "Section A"), ("Y", "Z"))
        assert rows[0]["errors"] == [
            'Unknown school year: 1999. Available academic years: "Year" (code Y)'
        ]
        [error] = rows[1]["errors"]
        assert error.startswith("Unknown section: Z. Available sections: ")
        assert '"Section A" (code a, Grade 7, ' in error
        assert '"Section B" (code b, Grade 7, ' in error


async def test_ambiguous_year_is_rejected(world, school) -> None:  # noqa: F811
    await add_year(world, school, "Y2", "YEAR")
    await add_year(world, school, "Year ", "Third")  # one year's code is another's name
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        by_name, by_code = await check(owner, school, ("Year", "Section A"), ("Y", "Section A"))
        [error] = by_name["errors"]
        assert error.startswith("Ambiguous school year: Year matches 3 school years: ")
        assert '"YEAR" (code Y2)' in error
        assert by_name["normalized_data"]["school_year_id"] is None
        assert by_code["errors"] == []


async def test_ambiguous_section_is_rejected_until_it_is_made_specific(world, school) -> None:  # noqa: F811
    other_class = await add_section(world, school, "8a", "Section A", level="Grade 8")
    other_campus = await add_section(world, school, "a", "Section A", campus="North Campus")
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        rows = await check(
            owner,
            school,
            ("Y", "Section A"),
            ("Y", "Grade 7 Section A"),
            ("Y", "Grade 8 Section A"),
            ("Y", "north campus grade 7 a"),
        )
        for row, count in ((rows[0], 3), (rows[1], 2)):
            [error] = row["errors"]
            assert "Ambiguous section: " in error and f"matches {count} sections" in error
            assert "North Campus" in error
            assert row["normalized_data"]["section_id"] is None
        assert rows[2]["errors"] == rows[3]["errors"] == []
        assert rows[2]["normalized_data"]["section_id"] == other_class
        assert rows[3]["normalized_data"]["section_id"] == other_campus


async def test_section_is_looked_up_inside_the_rows_year(world, school) -> None:  # noqa: F811
    year = await add_year(world, school, "NEXT", "Next Year")
    next_a = await add_section(world, school, "a", "Section A", year=year)
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        rows = await check(owner, school, ("Y", "a"), ("NEXT", "a"), ("NEXT", "Section B"))
        assert rows[0]["normalized_data"]["section_id"] == school.ids["a"]
        assert rows[1]["normalized_data"]["section_id"] == next_a
        assert "belongs to another academic year, not Next Year" in rows[2]["errors"][0]


async def test_other_schools_are_never_matched_or_listed(world, school) -> None:  # noqa: F811
    async with world.db() as db:
        foreign = (
            await db.execute(
                select(SchoolYear.code, SchoolYear.name)
                .where(SchoolYear.school_id != uuid.UUID(school.sid), SchoolYear.code != "Y")
                .limit(1)
            )
        ).first()
    assert foreign, "the test database should hold another school's year"
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        rows = await check(owner, school, (foreign.code, "Section A"), (foreign.name, "Section A"))
        for row in rows:
            assert row["errors"][0].endswith('Available academic years: "Year" (code Y)')


async def test_sample_file_is_accepted_as_it_is(world, school) -> None:  # noqa: F811
    # Section names shared by two campuses: the sample must still pick a clear one.
    await add_section(world, school, "a", "Section A", campus="North Campus")
    url = f"/schools/{school.sid}/imports/sample.csv"
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        for kind, count in (("students", 2), ("staff", 1)):
            r = await owner.get(url, params={"import_type": kind})
            assert r.status_code == 200, r.text
            assert f"sample-{kind}-import.csv" in r.headers["content-disposition"]
            batch = (await upload(owner, school, r.text, kind))["batch"]
            assert (batch["valid_rows"], batch["error_rows"]) == (count, 0)
        assert (await owner.get(url, params={"import_type": "fees"})).status_code == 422
    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        assert (await t1.get(url)).status_code == 403
    async with world.client() as visitor:
        assert (await visitor.get(url)).status_code == 401
    async with world.db() as db:
        count = select(func.count()).where(Student.school_id == uuid.UUID(school.sid))
        assert await db.scalar(count) == 0
