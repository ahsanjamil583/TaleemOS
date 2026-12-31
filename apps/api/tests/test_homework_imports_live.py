"""Publishing homework and importing a roster, over HTTP against real PostgreSQL.

Runs only against a disposable *_test database; see test_hybrid_flows_live.
Requests carry an Idempotency-Key, as the web app's do.
"""

import base64
import uuid
from datetime import date, timedelta

import pytest
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F401
from tests.test_timetable_live import school  # noqa: F401

from app.modules.setup.models import Section
from app.modules.staff.models import TeachingAssignment
from app.modules.students.models import Enrolment, Student

TODAY = date.today()


async def enrol(world, school, section: str, starts: date) -> None:  # noqa: F811
    async with world.db() as db:
        sid = uuid.UUID(school.sid)
        sec = await db.get(Section, uuid.UUID(school.ids[section]))
        student = Student(school_id=sid, admission_no=uuid.uuid4().hex[:8], full_name="Pupil")
        db.add(student)
        await db.flush()
        db.add(
            Enrolment(
                school_id=sid,
                student_id=student.id,
                section_id=sec.id,
                school_year_id=sec.school_year_id,
                roll_no=student.admission_no,
                starts_on=starts,
            )
        )
        await db.commit()


async def assign(world, school, section: str) -> None:  # noqa: F811
    async with world.db() as db:
        db.add(
            TeachingAssignment(
                school_id=uuid.UUID(school.sid),
                staff_profile_id=uuid.UUID(school.ids["t1"]),
                section_id=uuid.UUID(school.ids[section]),
                starts_on=TODAY,
            )
        )
        await db.commit()


def homework(school, section: str, due: date) -> dict:  # noqa: F811
    return {
        "section_id": school.ids[section],
        "title": "Task 1",
        "instructions": "Write a short note on yourself",
        "due_date": due.isoformat(),
    }


async def test_teacher_publishes_homework_and_marks_it(world, school) -> None:  # noqa: F811
    await assign(world, school, "a")
    await enrol(world, school, "a", TODAY)
    url = f"/schools/{school.sid}/homework"
    key = {"Idempotency-Key": uuid.uuid4().hex}
    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        body = homework(school, "a", TODAY + timedelta(days=2))
        r = await t1.post(url, json=body, headers=key)
        assert r.status_code == 201, r.text
        assert r.json()["frozen_recipient_count"] == 1
        # A retried click returns the first result and does not publish twice.
        again = await t1.post(url, json=body, headers=key)
        assert (again.status_code, again.json()) == (201, r.json())
        assert len((await t1.get(url)).json()) == 1

        done = f"{url}/{r.json()['id']}/completions"
        row = (await t1.get(done)).json()[0]
        r = await t1.put(
            done,
            json={
                "items": [{"enrolment_id": row["enrolment_id"], "completion_status": "completed"}]
            },
        )
        assert r.status_code == 200, r.text
        assert r.json()[0]["completion_status"] == "completed"

        r = await t1.post(
            url, json=homework(school, "b", TODAY), headers={"Idempotency-Key": uuid.uuid4().hex}
        )
        assert r.status_code == 403


async def test_homework_has_a_start_and_an_end_date(world, school) -> None:  # noqa: F811
    await assign(world, school, "a")
    await enrol(world, school, "a", TODAY)
    url = f"/schools/{school.sid}/homework"
    start, end = TODAY + timedelta(days=1), TODAY + timedelta(days=5)
    body = homework(school, "a", end)
    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        r = await t1.post(url, json=body)
        assert (r.status_code, r.json()["starts_on"]) == (201, TODAY.isoformat())
        r = await t1.post(url, json={**body, "starts_on": start.isoformat()})
        assert r.status_code == 201, r.text
        made = r.json()
        assert (made["starts_on"], made["due_date"]) == (start.isoformat(), end.isoformat())
        backwards = {**body, "starts_on": (end + timedelta(days=1)).isoformat()}
        r = await t1.post(url, json=backwards)
        assert r.status_code == 422 and "on or after the start date" in r.text
        amend = {"expected_version": 1, "title": "Task 1", "instructions": "Shorter"}
        r = await t1.patch(f"{url}/{made['id']}", json={**amend, "due_date": TODAY.isoformat()})
        assert r.status_code == 422
        r = await t1.patch(f"{url}/{made['id']}", json={**amend, "due_date": start.isoformat()})
        assert r.status_code == 200 and r.json()["due_date"] == start.isoformat()


async def test_homework_before_term_goes_to_pupils_enrolled_by_the_due_date(world, school) -> None:  # noqa: F811
    await assign(world, school, "a")
    starts = TODAY + timedelta(days=30)
    await enrol(world, school, "a", starts)
    url = f"/schools/{school.sid}/homework"
    async with world.client() as t1:
        await school.sign_in(t1, "t1")
        r = await t1.post(url, json=homework(school, "a", starts))
        assert r.status_code == 201, r.text
        assert r.json()["frozen_recipient_count"] == 1
        r = await t1.post(url, json=homework(school, "a", starts - timedelta(days=1)))
        assert r.status_code == 422
        assert "No students are enrolled" in r.json()["detail"]
        assert len((await t1.get(url)).json()) == 1


@pytest.mark.parametrize("import_type", ["students", "staff"])
async def test_owner_imports_a_roster_once(world, school, import_type) -> None:  # noqa: F811
    url = f"/schools/{school.sid}/imports"
    csv = (
        b"admission_no,student_name,year,section,roll_no\n"
        b"A-1,Pupil One,Year,Grade 7 Section A,1\nA-2,Pupil Two,Year,Grade 7 Section A,2\n"
    )
    if import_type == "staff":
        tag = uuid.uuid4().hex
        csv = (
            "employee_code,full_name,email,phone,designation,qualification\n"
            f"EMP-501,Staff One,one-{tag}@example.org,,Teacher,BA\n"
            f"EMP-502,Staff Two,two-{tag}@example.org,,Teacher,MA\n"
        ).encode()
    body = {
        "import_type": import_type,
        "filename": "roster.csv",
        "content_base64": base64.b64encode(csv).decode(),
    }
    async with world.client() as owner:
        await school.sign_in(owner, "owner")
        key = {"Idempotency-Key": uuid.uuid4().hex}
        r = await owner.post(url, json=body, headers=key)
        assert r.status_code == 201, r.text
        assert (await owner.post(url, json=body, headers=key)).json() == r.json()
        batch = r.json()["batch"]
        r = await owner.post(
            f"{url}/{batch['id']}/map",
            json={"column_mapping": batch["column_mapping"]},
        )
        assert r.status_code == 200, r.text
        assert r.json()["batch"]["valid_rows"] == 2, r.text
        r = await owner.post(f"{url}/{batch['id']}/approve")
        assert r.status_code == 200, r.text
        r = await owner.post(f"{url}/{batch['id']}/commit", headers=key)
        assert r.status_code == 200, r.text
        assert r.json()["committed_rows"] == 2
        again = await owner.post(f"{url}/{batch['id']}/commit", headers=key)
        assert (again.status_code, again.json()) == (200, r.json())
