"""Year-End Rollover live end-to-end integration test."""

import uuid
from datetime import date, timedelta

from sqlalchemy import select

from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, SchoolYear
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school


async def test_rollover_full_lifecycle(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    tag = uuid.uuid4().hex[:6]

    async with world.operator() as op:
        s1 = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=30))
        sid = uuid.UUID(s1.sid)
        src_sec_id = uuid.UUID(s1.ids["a"])

    async with world.db() as db:
        src_sec = await db.get(Section, src_sec_id)
        assert src_sec is not None
        from_year_id = src_sec.school_year_id
        campus = await db.scalar(select(Campus).where(Campus.school_id == sid))
        assert campus is not None

        # Create next academic year & target section
        next_year = SchoolYear(
            school_id=sid,
            code=f"NEXT-{tag}",
            name=f"Academic Year {tag}",
            starts_on=today + timedelta(days=31),
            ends_on=today + timedelta(days=395),
        )
        db.add(next_year)
        await db.flush()
        cls_next = ClassLevel(school_id=sid, code=f"G7-{tag}", name="Grade 7", sort_order=7)
        db.add(cls_next)
        await db.flush()
        target_sec = Section(
            school_id=sid,
            school_year_id=next_year.id,
            campus_id=campus.id,
            class_level_id=cls_next.id,
            code=f"7A-{tag}",
            name="7-A",
        )
        db.add(target_sec)
        await db.flush()

        # Two active students in source year
        st_promo = Student(school_id=sid, admission_no=f"P-{tag}", full_name="Ali Promote", current_status="active")
        st_grad = Student(school_id=sid, admission_no=f"G-{tag}", full_name="Sara Graduate", current_status="active")
        db.add_all([st_promo, st_grad])
        await db.flush()

        enr_promo = Enrolment(
            school_id=sid,
            student_id=st_promo.id,
            section_id=src_sec.id,
            school_year_id=from_year_id,
            roll_no="10",
            status="active",
            starts_on=today - timedelta(days=10),
        )
        enr_grad = Enrolment(
            school_id=sid,
            student_id=st_grad.id,
            section_id=src_sec.id,
            school_year_id=from_year_id,
            roll_no="11",
            status="active",
            starts_on=today - timedelta(days=10),
        )
        db.add_all([enr_promo, enr_grad])
        await db.commit()

        to_year_id = str(next_year.id)
        from_year_str = str(from_year_id)
        target_sec_str = str(target_sec.id)
        st_promo_id, enr_promo_id = str(st_promo.id), str(enr_promo.id)
        st_grad_id, enr_grad_id = str(st_grad.id), str(enr_grad.id)

    async with world.client() as owner:
        await signed_in(s1, owner, "owner")

        # 1. /rollovers/years returns both years
        years = (await owner.get(f"/schools/{sid}/rollovers/years")).json()
        year_ids = {y["id"] for y in years}
        assert from_year_str in year_ids and to_year_id in year_ids

        # 2. /rollovers/candidates returns both active students
        cands = (await owner.get(f"/schools/{sid}/rollovers/candidates?from_year_id={from_year_str}")).json()
        cand_ids = {c["student_id"] for c in cands}
        assert st_promo_id in cand_ids and st_grad_id in cand_ids

        # 3. /rollovers/sections returns target section
        secs = (await owner.get(f"/schools/{sid}/rollovers/sections?year_id={to_year_id}")).json()
        assert any(sec["id"] == target_sec_str for sec in secs)

        # 4. Same-year preview rejected (422)
        same = await owner.post(
            f"/schools/{sid}/rollovers/preview",
            json={
                "batch_key": f"SAME-{tag}",
                "from_year_id": from_year_str,
                "to_year_id": from_year_str,
                "items": [{"student_id": st_promo_id, "source_enrolment_id": enr_promo_id, "decision": "promote", "target_section_id": target_sec_str, "target_roll_no": "1"}],
            },
        )
        assert same.status_code == 422

        # 5. Preview with missing destination flags exception & blocks commit (409); delete draft works
        bad_prev = await owner.post(
            f"/schools/{sid}/rollovers/preview",
            json={
                "batch_key": f"BAD-{tag}",
                "from_year_id": from_year_str,
                "to_year_id": to_year_id,
                "items": [{"student_id": st_promo_id, "source_enrolment_id": enr_promo_id, "decision": "promote"}],
            },
        )
        assert bad_prev.status_code == 200
        bad_id = bad_prev.json()["id"]
        assert len(bad_prev.json()["exceptions_json"]) == 1
        assert (await owner.post(f"/schools/{sid}/rollovers/{bad_id}/commit")).status_code == 409
        assert (await owner.delete(f"/schools/{sid}/rollovers/{bad_id}")).status_code == 204

        # 6. Clean preview -> commit (promote Ali, graduate Sara)
        good_prev = await owner.post(
            f"/schools/{sid}/rollovers/preview",
            json={
                "batch_key": f"GOOD-{tag}",
                "from_year_id": from_year_str,
                "to_year_id": to_year_id,
                "items": [
                    {"student_id": st_promo_id, "source_enrolment_id": enr_promo_id, "decision": "promote", "target_section_id": target_sec_str, "target_roll_no": "1"},
                    {"student_id": st_grad_id, "source_enrolment_id": enr_grad_id, "decision": "graduate"},
                ],
            },
        )
        assert good_prev.status_code == 200
        assert good_prev.json()["exceptions_json"] == []
        batch_id = good_prev.json()["id"]

        committed = await owner.post(f"/schools/{sid}/rollovers/{batch_id}/commit")
        assert committed.status_code == 200
        assert committed.json()["status"] == "committed"

        async with world.db() as db:
            g_row = await db.get(Student, uuid.UUID(st_grad_id))
            assert g_row is not None and g_row.status == "graduated" and g_row.current_status == "graduated"

        # 7. Reverse restores enrolments and student status
        rev = await owner.post(f"/schools/{sid}/rollovers/{batch_id}/reverse")
        assert rev.status_code == 200
        assert rev.json()["status"] == "reversed"

        async with world.db() as db:
            g_row2 = await db.get(Student, uuid.UUID(st_grad_id))
            assert g_row2 is not None and g_row2.status == "active" and g_row2.current_status == "active"

        # 8. Audit History browse endpoint filters rollover events & populates actor_name
        audit = await owner.get(f"/schools/{sid}/audit-events/browse?search=rollover")
        assert audit.status_code == 200
        body = audit.json()
        assert body["total"] >= 3
        assert any(it["action"] == "rollover.batch.committed" and it["actor_name"] for it in body["items"])
        assert any(it["action"] == "rollover.batch.reversed" for it in body["items"])
