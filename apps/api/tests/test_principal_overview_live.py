"""The principal overview and monthly register, checked against rows in PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
"""

import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select
from tests.test_homework_imports_live import assign, enrol
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import make_school

from app.modules.setup.models import SchoolCalendar, SchoolSetting, Section
from app.modules.tenancy.models import SchoolYear

TODAY = date.today()
# Last month: complete, so nothing in it depends on the day the test runs.
LAST = TODAY.replace(day=1) - timedelta(days=1)
STARTS = LAST.replace(day=10)
MONTH = LAST.strftime("%Y-%m")
SIX_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat"]


def days(first: date, last: date) -> list[date]:
    return [first + timedelta(days=n) for n in range((last - first).days + 1)]


OPEN = [d for d in days(STARTS, LAST) if d.weekday() != 6]
HOLIDAY, MARKED = OPEN[2], OPEN[4]
SUNDAY = next(d for d in days(STARTS, LAST) if d.weekday() == 6)


@pytest.fixture
async def school(world):  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    async with world.operator() as op:
        s = await make_school(world, op, starts=STARTS, ends=TODAY + timedelta(days=300))
    sid = uuid.UUID(s.sid)
    async with world.db() as db:
        section = await db.get(Section, uuid.UUID(s.ids["a"]))
        old = SchoolYear(
            school_id=sid,
            code="OLD",
            name="Old",
            starts_on=STARTS - timedelta(days=365),
            ends_on=STARTS - timedelta(days=1),
        )
        db.add(old)
        await db.flush()
        rows = [
            (old.id, None, ["sun"], []),
            (section.school_year_id, None, ["mon"], []),
            # This campus's own calendar is the one that applies.
            (section.school_year_id, section.campus_id, SIX_DAYS, [HOLIDAY]),
        ]
        for year, campus, working, off in rows:
            db.add(
                SchoolCalendar(
                    school_id=sid,
                    school_year_id=year,
                    campus_id=campus,
                    name="Calendar",
                    working_days=working,
                    holidays=[{"date": d.isoformat(), "label": "Holiday"} for d in off],
                    version=1,
                )
            )
        await db.commit()
    await assign(world, s, "a")
    for _ in range(2):
        await enrol(world, s, "a", STARTS)
    await enrol(world, s, "b", STARTS)
    return s


async def overview(c, school, day: date) -> dict:
    r = await c.get(f"/schools/{school.sid}/principal/overview", params={"date": day.isoformat()})
    assert r.status_code == 200, r.text
    return r.json()


async def monthly(c, school, month: str = MONTH) -> dict:
    r = await c.get(
        f"/schools/{school.sid}/sections/{school.ids['a']}/reports/monthly",
        params={"month": month, "min_absences": 1},
    )
    assert r.status_code == 200, r.text
    return r.json()


async def submit(c, school, day: date, statuses: tuple[str, ...]) -> dict:
    url = f"/schools/{school.sid}"
    roster = (await c.get(f"{url}/sections/{school.ids['a']}/registers/{day}")).json()
    r = await c.post(
        f"{url}/registers/submit",
        json={
            "section_id": school.ids["a"],
            "date": day.isoformat(),
            "roster_version": roster["roster_version"],
            "expected_version": 0,
            "marks": [
                {"enrolment_id": p["enrolment_id"], "status": s}
                for p, s in zip(roster["enrolments"], statuses, strict=True)
            ],
        },
    )
    assert r.status_code == 201, r.text
    return {**r.json(), "pupils": roster["enrolments"]}


async def test_daily_overview_follows_the_registers_and_the_calendar(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        await submit(owner, school, MARKED, ("P", "A"))
        got = await overview(owner, school, MARKED)
        assert got["is_school_day"] is True
        assert got["completion_label"] == "1/2"
        assert [(c["section_name"], c["enrolled_count"]) for c in got["unsubmitted_classes"]] == [
            ("Grade 7 - Section B", 1)
        ]
        assert [(c["section_name"], c["counts"]) for c in got["submitted_registers"]] == [
            ("Grade 7 - Section A", {"P": 1, "A": 1})
        ]
        # Nobody is "missing" on a holiday, a Sunday or before the year starts.
        for day in (HOLIDAY, SUNDAY, STARTS - timedelta(days=1)):
            got = await overview(owner, school, day)
            assert got["is_school_day"] is False, day
            assert got["unsubmitted_classes"] == [], day
            assert got["completion_label"] == "No sessions"


async def test_monthly_report_counts_only_real_school_days(world, school) -> None:  # noqa: F811
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        await submit(owner, school, MARKED, ("P", "A"))
        got = await monthly(owner, school)
        assert got["expected_school_days"] == len(OPEN) - 1
        assert got["confirmed_sessions"] == 1
        assert got["missing_register_days"] == len(OPEN) - 2
        assert got["totals"] == {"P": 1, "A": 1, "L": 0, "LV": 0, "H": 0}
        assert sorted((p["display_rate"], p["repeated_absence"]) for p in got["pupils"]) == [
            ("0.0%", True),
            ("100.0%", False),
        ]
        # The month before the year began has no school days at all.
        before = await monthly(owner, school, (LAST.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"))
        assert (before["expected_school_days"], before["missing_register_days"]) == (0, 0)
        assert before["pupils"] == []
        # Days still to come are expected, but not missing yet.
        later = await monthly(owner, school, (TODAY + timedelta(days=62)).strftime("%Y-%m"))
        assert later["expected_school_days"] > 0
        assert later["missing_register_days"] == 0


async def test_teacher_correction_waits_for_the_principal(world, school) -> None:  # noqa: F811
    async with world.db() as db:
        row = await db.scalar(
            select(SchoolSetting).where(
                SchoolSetting.school_id == uuid.UUID(school.sid),
                SchoolSetting.key == "attendance_policy",
            )
        )
        if row is None:
            db.add(
                SchoolSetting(
                    school_id=uuid.UUID(school.sid),
                    key="attendance_policy",
                    value={"require_correction_approval": True},
                    version=1,
                )
            )
        else:
            row.value = {**row.value, "require_correction_approval": True}
        await db.commit()
    async with world.client() as owner, world.client() as t1:
        await school.sign_in(owner, "owner")
        await school.sign_in(t1, "t1")
        reg = await submit(t1, school, TODAY, ("P", "A"))
        url = f"/schools/{school.sid}/registers/{reg['id']}/corrections"
        r = await t1.post(
            url,
            json={
                "expected_version": reg["version"],
                "reason": "Arrived later",
                "changes": [{"enrolment_id": reg["pupils"][1]["enrolment_id"], "status": "P"}],
            },
        )
        assert r.status_code == 200, r.text
        pending = (await overview(owner, school, TODAY))["pending_corrections"]
        assert [(p["reason"], p["changes_count"]) for p in pending] == [("Arrived later", 1)]
        r = await owner.post(f"{url}/{pending[0]['revision_id']}/approve")
        assert r.status_code == 200, r.text
        got = await overview(owner, school, TODAY)
        assert got["pending_corrections"] == []
        assert got["submitted_registers"][0]["counts"] == {"P": 2}
