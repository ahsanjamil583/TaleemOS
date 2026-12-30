"""Early Support Review Flags live tests: auto-detection, exclusions, manual reporting, scope, review, and dashboard sync."""

import asyncio
import uuid
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from tests.test_exam_results_live import signed_in
from tests.test_hybrid_flows_live import pytestmark, world  # noqa: F811
from tests.test_timetable_live import make_school

from app.modules.attendance.models import AttendanceMark, AttendanceRegister, StudentLeaveRequest
from app.modules.communications.models import CalendarEvent
from app.modules.exams.models import ExamAssessment, ExamSession, GradingScale, ResultSnapshot, ScoreEntry
from app.modules.homework.models import HomeworkCompletion, HomeworkTask
from app.modules.notifications.models import NotificationDelivery, StaffMessageDelivery
from app.modules.planning import support_flags
from app.modules.planning.models import EarlySupportFlag
from app.modules.planning.support_flags import scan_all_schools_support_flags
from app.modules.platform.models import Plan, Subscription
from app.modules.setup.models import SchoolCalendar, Section, Subject
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Membership, Role, RoleGrant, School


async def test_only_open_flag_unique_violation_is_a_duplicate():
    original = Mock(sqlstate="23505")
    original.diag.constraint_name = "uq_esf_open_student_source"
    error = IntegrityError("insert", {}, original)
    assert support_flags._open_flag_conflict(error)
    original.diag.constraint_name = "another_unique_constraint"
    assert not support_flags._open_flag_conflict(error)
    original.sqlstate = "23503"
    original.diag.constraint_name = "uq_esf_open_student_source"
    assert not support_flags._open_flag_conflict(error)


async def test_support_flags_detection_manual_scope_workflow_and_dashboard_sync(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        school = await make_school(world, op, starts=today - timedelta(days=30), ends=today + timedelta(days=60))

    sid = uuid.UUID(school.sid)
    sec1_id = uuid.UUID(school.ids["a"])
    sec2_id = uuid.UUID(school.ids["b"])
    sub_id = uuid.UUID(school.ids["maths"])

    async with world.db() as db:
        any_uid = await db.scalar(select(Membership.user_id).where(Membership.school_id == sid).limit(1))
        assert any_uid is not None

        sec1 = await db.get(Section, sec1_id)
        sec2 = await db.get(Section, sec2_id)
        sub = await db.get(Subject, sub_id)
        assert sec1 and sec2 and sub

        # Configure 7-day working calendar so consecutive offsets are deterministic regardless of weekday.
        db.add(
            SchoolCalendar(
                school_id=sid,
                school_year_id=sec1.school_year_id,
                name="All Days Test Calendar",
                working_days=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                holidays=[],
            )
        )

        # Assign t1 to sec1
        t1_profile = await db.get(StaffProfile, uuid.UUID(school.ids["t1"]))
        db.add(
            TeachingAssignment(
                school_id=sid,
                staff_profile_id=t1_profile.id,
                section_id=sec1.id,
                subject_id=sub.id,
                starts_on=today - timedelta(days=30),
            )
        )

        # Create students s1 (in sec1), s2 (in sec1, on approved leave), s3 (in sec2)
        s1 = Student(school_id=sid, full_name="Ali Raza", admission_no="ADM-101", status="active")
        s2 = Student(school_id=sid, full_name="Zara Khan", admission_no="ADM-102", status="active")
        s3 = Student(school_id=sid, full_name="Hamza Noor", admission_no="ADM-103", status="active")
        db.add_all([s1, s2, s3])
        await db.flush()

        e1 = Enrolment(school_id=sid, student_id=s1.id, section_id=sec1.id, school_year_id=sec1.school_year_id, roll_no="1", starts_on=today - timedelta(days=30), status="active")
        e2 = Enrolment(school_id=sid, student_id=s2.id, section_id=sec1.id, school_year_id=sec1.school_year_id, roll_no="2", starts_on=today - timedelta(days=30), status="active")
        e3 = Enrolment(school_id=sid, student_id=s3.id, section_id=sec2.id, school_year_id=sec1.school_year_id, roll_no="1", starts_on=today - timedelta(days=30), status="active")
        db.add_all([e1, e2, e3])
        await db.flush()

        # Holiday on today - 2 (excluded from consecutive absence count)
        db.add(
            CalendarEvent(
                school_id=sid,
                event_type="holiday",
                title="Public Holiday",
                starts_on=today - timedelta(days=2),
                ends_on=today - timedelta(days=2),
                status="scheduled",
                created_by_user_id=any_uid,
            )
        )
        # Approved leave for s2 covering today - 1
        db.add(
            StudentLeaveRequest(
                school_id=sid,
                student_id=s2.id,
                starts_on=today - timedelta(days=1),
                ends_on=today - timedelta(days=1),
                reason="Family travel",
                status="approved",
            )
        )

        # 3 scheduled absent days for s1 (today-4, today-3, today-1; today-2 is holiday)
        # s2 is absent on same days, but today-1 is approved leave -> only 2 consecutive -> NOT flagged
        for d_off in (4, 3, 2, 1):
            reg_d = today - timedelta(days=d_off)
            reg = AttendanceRegister(
                school_id=sid,
                section_id=sec1.id,
                register_date=reg_d,
                slot_key="morning",
                state="confirmed",
                submitted_by_user_id=any_uid,
            )
            db.add(reg)
            await db.flush()
            db.add_all([
                AttendanceMark(school_id=sid, register_id=reg.id, enrolment_id=e1.id, student_id=s1.id, status="A"),
                AttendanceMark(school_id=sid, register_id=reg.id, enrolment_id=e2.id, student_id=s2.id, status="A"),
            ])

        # Enable exams module on the school's subscription plan
        current_sub = await db.scalar(select(Subscription).where(Subscription.school_id == sid))
        assert current_sub is not None
        plan = await db.get(Plan, current_sub.plan_id)
        assert plan is not None
        with_exams = Plan(
            code=f"ex-{uuid.uuid4().hex[:8]}",
            name="With Exams",
            monthly_price_paisa=0,
            is_active=False,
            included_modules=[*plan.included_modules, "exams"],
            max_students=plan.max_students,
            max_campuses=plan.max_campuses,
        )
        db.add(with_exams)
        await db.flush()
        current_sub.plan_id = with_exams.id

        # Unfinished homework for s1: 3 published overdue + 1 cancelled (excluded)
        for idx, st in enumerate(("published", "published", "published", "cancelled"), start=1):
            hw = HomeworkTask(
                school_id=sid, section_id=sec1.id, subject_id=sub.id,
                title=f"HW {idx}", instructions="Complete exercises",
                due_date=today - timedelta(days=idx), status=st, created_by_user_id=any_uid,
            )
            db.add(hw)
            await db.flush()
            db.add(
                HomeworkCompletion(
                    school_id=sid, homework_id=hw.id, enrolment_id=e1.id, student_id=s1.id,
                    completion_status="incomplete",
                )
            )
        await db.commit()

    base = f"/schools/{sid}"
    async with world.client() as owner_c, world.client() as t1_c:
        await signed_in(school, owner_c, "owner")
        await signed_in(school, t1_c, "t1")

        # Real exam workflow: create draft session, assessments, enter marks, submit, approve, publish ResultSnapshot.
        # ExamSession remains "draft" while ResultSnapshot becomes "published".
        scale_res = await owner_c.post(
            f"{base}/exams/grading-scales",
            json={
                "name": "Real Scale",
                "bands": [{"label": "F", "min_percent": 0, "max_percent": 60}, {"label": "A", "min_percent": 60, "max_percent": 100}],
            },
        )
        assert scale_res.status_code == 200, scale_res.text
        sess_res = await owner_c.post(
            f"{base}/exams/sessions",
            json={"name": "Term 1", "term": "T1", "grading_scale_id": scale_res.json()["id"]},
        )
        assert sess_res.status_code == 200, sess_res.text
        assert sess_res.json()["status"] == "draft"
        sess_id = sess_res.json()["id"]

        a1_res = await owner_c.post(
            f"{base}/exams/assessments",
            json={
                "exam_session_id": sess_id,
                "section_id": str(sec1_id),
                "subject_id": str(sub_id),
                "title": "Quiz 1",
                "assessment_type": "quiz",
                "exam_date": str(today - timedelta(days=10)),
                "theory_max_marks": 100,
                "weight_percent": 50,
            },
        )
        a2_res = await owner_c.post(
            f"{base}/exams/assessments",
            json={
                "exam_session_id": sess_id,
                "section_id": str(sec1_id),
                "subject_id": str(sub_id),
                "title": "Quiz 2",
                "assessment_type": "quiz",
                "exam_date": str(today - timedelta(days=3)),
                "theory_max_marks": 100,
                "weight_percent": 50,
            },
        )
        assert a1_res.status_code == 200 and a2_res.status_code == 200
        a1_id, a2_id = a1_res.json()["id"], a2_res.json()["id"]

        assert (
            await t1_c.put(
                f"{base}/exams/assessments/{a1_id}/scores",
                json={"entries": [{"student_id": str(s1.id), "status": "scored", "theory_marks": 80}]},
            )
        ).status_code == 200
        assert (
            await t1_c.put(
                f"{base}/exams/assessments/{a2_id}/scores",
                json={"entries": [{"student_id": str(s1.id), "status": "scored", "theory_marks": 50}]},
            )
        ).status_code == 200

        sub_res = await t1_c.post(
            f"{base}/results/submit",
            json={"exam_session_id": sess_id, "student_id": str(s1.id), "teacher_comment": "Needs support"},
        )
        assert sub_res.status_code == 200, sub_res.text
        snap_id = sub_res.json()["id"]
        assert (await owner_c.post(f"{base}/results/{snap_id}/approve", json={"comment": "OK"})).status_code == 200
        pub_res = await owner_c.post(f"{base}/results/{snap_id}/publish")
        assert pub_res.status_code == 200, pub_res.text
        assert pub_res.json()["status"] == "published"

        # Subsequently edit unpublished Quiz 2 score to 95: detection must still use immutable published snapshot (80 -> 50).
        assert (
            await t1_c.put(
                f"{base}/exams/assessments/{a2_id}/scores",
                json={"entries": [{"student_id": str(s1.id), "status": "scored", "theory_marks": 95}]},
            )
        ).status_code == 200

        # 1. Run automatic detection as owner: raises all 3 flags for s1, 0 for s2 (leave excluded).
        scan1 = await owner_c.post(f"{base}/planning/support-flags/scan")
        assert scan1.status_code == 200, scan1.text
        assert scan1.json()["created_count"] == 3

        # Re-scanning immediately creates 0 duplicates.
        scan2 = await owner_c.post(f"{base}/planning/support-flags/scan")
        assert scan2.status_code == 200
        assert scan2.json()["created_count"] == 0
        assert scan2.json()["skipped_duplicates"] == 3

        # 2. Teacher t1 sees s1's flags and student option, NOT s3 (sec2).
        t1_students = (await t1_c.get(f"{base}/planning/support-flags/students")).json()
        t1_student_ids = {st["student_id"] for st in t1_students}
        assert str(s1.id) in t1_student_ids and str(s3.id) not in t1_student_ids

        # Teacher cannot raise a flag for s3 (403) or update thresholds (403).
        assert (
            await t1_c.post(
                f"{base}/planning/support-flags",
                json={"student_id": str(s3.id), "source_type": "repeated_absences", "reason": "Outside scope"},
            )
        ).status_code == 403
        assert (
            await t1_c.put(
                f"{base}/planning/support-flags/thresholds",
                json={"repeated_absences_days": 4, "falling_scores_drop_pct": 25, "unfinished_work_count": 4},
            )
        ).status_code == 403

        # Manual flag creation for s2 succeeds; duplicate open flag of same type returns 409.
        manual_res = await t1_c.post(
            f"{base}/planning/support-flags",
            json={
                "student_id": str(s2.id),
                "source_type": "unfinished_work",
                "reason": "Missed two lab notebooks",
                "evidence_note": "Observed in class",
            },
        )
        assert manual_res.status_code == 200, manual_res.text
        manual_flag = manual_res.json()
        assert not manual_flag["can_dismiss"]
        assert (await t1_c.post(f"{base}/planning/support-flags/scan")).status_code == 403
        teacher_flags = (await t1_c.get(f"{base}/planning/support-flags")).json()
        assert teacher_flags and not any(f["can_dismiss"] for f in teacher_flags)
        assert (await t1_c.post(
            f"{base}/planning/support-flags/{manual_flag['id']}/decide",
            json={"status": "dismissed", "decision_note": "Unauthorized dismissal"},
        )).status_code == 403
        assert manual_flag["origin"] == "manual"
        assert manual_flag["student_name"] == "Zara Khan"

        dup_manual = await t1_c.post(
            f"{base}/planning/support-flags",
            json={"student_id": str(s2.id), "source_type": "unfinished_work", "reason": "Duplicate"},
        )
        assert dup_manual.status_code == 409

        # 3. Teacher dashboard synchronization: shows open flags for s1 and s2.
        dash_before = (await t1_c.get(f"{base}/dashboards/teacher")).json()
        att_ids = {item["student_id"] for item in dash_before["attention_students"]}
        assert str(s1.id) in att_ids and str(s2.id) in att_ids

        # 4. Review workflow: whitespace-only note rejected (422); reviewed -> family_contacted preserves history and sends no messages.
        assert (
            await owner_c.post(
                f"{base}/planning/support-flags/{manual_flag['id']}/decide",
                json={"status": "reviewed", "decision_note": "   "},
            )
        ).status_code == 422

        rev_res = await t1_c.post(
            f"{base}/planning/support-flags/{manual_flag['id']}/decide",
            json={"status": "reviewed", "decision_note": "Spoke with homeroom teacher"},
        )
        assert rev_res.status_code == 200
        assert rev_res.json()["status"] == "reviewed"
        assert len(rev_res.json()["history_json"]) == 1

        contact_res = await t1_c.post(
            f"{base}/planning/support-flags/{manual_flag['id']}/decide",
            json={"status": "family_contacted", "decision_note": "Called parent by phone"},
        )
        assert contact_res.status_code == 200
        assert contact_res.json()["status"] == "family_contacted"
        assert len(contact_res.json()["history_json"]) == 2

        # Verify no automatic notification deliveries were created by family_contacted.
        async with world.db() as db:
            assert (await db.scalar(select(NotificationDelivery.id).where(NotificationDelivery.school_id == sid))) is None
            assert (await db.scalar(select(StaffMessageDelivery.id).where(StaffMessageDelivery.school_id == sid))) is None

        # Dismiss one auto-detected flag for s1 and re-scan -> unchanged evidence must NOT re-raise it!
        s1_flags = (await owner_c.get(f"{base}/planning/support-flags", params={"status": "open"})).json()
        assert all(f["can_dismiss"] for f in s1_flags)
        s1_abs_flag = next(f for f in s1_flags if f["student_id"] == str(s1.id) and f["source_type"] == "repeated_absences")
        async with world.db() as db:
            profile = await db.get(StaffProfile, uuid.UUID(school.ids["t2"]))
            principal = await db.scalar(select(Role.id).where(Role.school_id == sid, Role.code == "principal"))
            db.add(RoleGrant(school_id=sid, membership_id=profile.membership_id, role_id=principal))
            await db.commit()
        async with world.client() as leader:
            await signed_in(school, leader, "t2")
            assert (await leader.post(f"{base}/planning/support-flags/scan")).status_code == 200
            assert (await leader.post(
                f"{base}/planning/support-flags/{s1_abs_flag['id']}/decide",
                json={"status": "dismissed", "decision_note": "Verified medical excuse"},
            )).status_code == 200

        scan3 = await owner_c.post(f"{base}/planning/support-flags/scan")
        assert scan3.status_code == 200
        assert scan3.json()["created_count"] == 0

        # Teacher dashboard no longer lists s2 (since s2's only flag was resolved).
        dash_after = (await t1_c.get(f"{base}/dashboards/teacher")).json()
        att_ids_after = {item["student_id"] for item in dash_after["attention_students"]}
        assert str(s2.id) not in att_ids_after

        # Superseding a published score must replace the entire session, even for unscored papers.
        async with world.db() as db:
            english = Subject(school_id=sid, name="Literature", code="LIT-SUPPORT")
            db.add(english)
            await db.flush()
            papers = [
                ExamAssessment(
                    school_id=sid, exam_session_id=uuid.UUID(sess_id), section_id=sec1_id,
                    subject_id=english.id, assessment_type="quiz", title=f"Reading {idx}",
                    exam_date=today - timedelta(days=6 - idx), theory_max_marks=100,
                    practical_max_marks=0, weight_percent=25,
                ) for idx in (1, 2)
            ]
            db.add_all(papers)
            await db.commit()

        async def republish(version, status, mark, include_english=False, *, grade="A", pct="70", first=80):
            components = [
                {"assessment_id": a1_id, "status": "scored", "obtained": first, "max_marks": 100},
                {"assessment_id": a2_id, "status": status, "obtained": mark, "max_marks": 100},
            ]
            if include_english:
                components.extend(
                    {"assessment_id": str(p.id), "status": "scored", "obtained": score, "max_marks": 100}
                    for p, score in zip(papers, (95, 55), strict=True)
                )
            async with world.db() as db:
                db.add(ResultSnapshot(
                    school_id=sid, exam_session_id=uuid.UUID(sess_id), student_id=s1.id,
                    snapshot_version=version, marks_version_hash=f"revision-{version}", status="published",
                    percentage_text=pct, grade_label=grade, payload_json={"components": components},
                    submitted_by_user_id=any_uid, approved_by_user_id=any_uid,
                ))
                await db.commit()

        async def scan_scores():
            async with world.db() as db:
                await support_flags.scan_school_support_flags_system(db, sid)
                await db.commit()
                return (await db.scalars(select(EarlySupportFlag).where(
                    EarlySupportFlag.school_id == sid, EarlySupportFlag.student_id == s1.id,
                    EarlySupportFlag.source_type == "falling_scores", EarlySupportFlag.status == "open",
                ))).one()

        original = await scan_scores()
        assert original.evidence_json["drop_pct"] == 30
        for version, status, mark in [(2, "exempt", None), (3, "absent", None), (4, "scored", 95)]:
            await republish(version, status, mark)
            corrected = await scan_scores()
            assert corrected.id == original.id and corrected.evidence_json == {"declines": []}
        await republish(5, "scored", 45, True)
        combined = await scan_scores()
        assert combined.id == original.id
        assert sorted(d["drop_pct"] for d in combined.evidence_json["declines"]) == [35, 40]
        await republish(6, "exempt", None, True)
        assert (await scan_scores()).evidence_json["subject"] == "Literature"

        # Pause a real worker after reading candidates so a manual POST wins the same unique key.
        assert (await owner_c.post(
            f"{base}/planning/support-flags/{original.id}/decide",
            json={"status": "dismissed", "decision_note": "Reviewed with teacher"},
        )).status_code == 200
        await republish(7, "scored", 35, True)
        ready, resume = asyncio.Event(), asyncio.Event()
        detect = support_flags._detect_falling_scores

        async def paused(*args):
            result = await detect(*args)
            ready.set()
            await resume.wait()
            return result

        async def worker():
            async with world.db() as db:
                result = await support_flags.scan_school_support_flags_system(db, sid)
                await db.commit()
                return result

        with patch.object(support_flags, "_detect_falling_scores", paused):
            task = asyncio.create_task(worker())
            try:
                await asyncio.wait_for(ready.wait(), timeout=30)
                manual = await owner_c.post(
                    f"{base}/planning/support-flags",
                    json={"student_id": str(s1.id), "source_type": "falling_scores",
                          "reason": "Teacher observation", "evidence_note": "Keep this note"},
                )
            finally:
                resume.set()
                outcome = await task
        assert manual.status_code == 200 and outcome.created_count == 0
        async with world.db() as db:
            merged = await db.get(EarlySupportFlag, uuid.UUID(manual.json()["id"]))
        assert str(merged.id) == manual.json()["id"] and merged.reason == "Teacher observation"
        assert merged.evidence_json["note"] == "Keep this note"
        assert len(merged.evidence_json["detected_declines"]) == 2
        async with world.db() as db:
            closed = await db.get(EarlySupportFlag, original.id)
            assert closed.status == "dismissed" and len(closed.history_json) == 1
        assert (await scan_scores()).id == merged.id
        assert (await owner_c.post(
            f"{base}/planning/support-flags/{merged.id}/decide",
            json={"status": "dismissed", "decision_note": "All declines reviewed"},
        )).status_code == 200
        assert (await worker()).created_count == 0

        # The latest report alone qualifies even if marks are improving and no older session exists.
        await republish(8, "scored", 36, grade="F", pct="35.3", first=34.6)
        failed = await scan_scores()
        assert failed.evidence_json["declines"] == []
        report = failed.evidence_json["academic"]
        assert report["failed_result"] and report["percentage"] == "35.3"
        assert report["failed_subjects"][0]["percentage"] == 35.3
        assert report["failed_subjects"][0]["pass_percentage"] == 60
        assert (await worker()).created_count == 0

        settings = {"repeated_absences_days": 3, "unfinished_work_count": 3, "falling_scores_drop_pct": 20,
                    "flag_failed_subjects": False, "flag_failed_result": False, "low_score_count": 2}
        url = f"{base}/planning/support-flags/thresholds"
        assert (await owner_c.put(url, json=settings)).status_code == 200
        low = await scan_scores()
        assert low.id == failed.id
        assert low.evidence_json["academic"]["low_scores"][0]["scores"] == [34.6, 36]
        assert (await owner_c.put(url, json={**settings, "flag_consistently_low": False})).status_code == 200
        assert (await scan_scores()).evidence_json == {"declines": []}
        assert (await owner_c.put(url, json={**settings, "flag_failed_subjects": True})).status_code == 200
        assert (await scan_scores()).evidence_json["academic"]["failed_subjects"]
        await republish(9, "scored", 85, first=75)
        assert (await scan_scores()).evidence_json == {"declines": []}


async def test_support_flags_thresholds_worker_scope_and_edge_cases(world) -> None:  # noqa: F811
    world.app.state.settings.mfa_enforced = False
    today = date.today()
    async with world.operator() as op:
        school = await make_school(world, op, starts=today - timedelta(days=45), ends=today + timedelta(days=60))

    sid = uuid.UUID(school.sid)
    sec1_id = uuid.UUID(school.ids["a"])
    sec2_id = uuid.UUID(school.ids["b"])
    sub_id = uuid.UUID(school.ids["maths"])

    async with world.db() as db:
        any_uid = await db.scalar(select(Membership.user_id).where(Membership.school_id == sid).limit(1))
        sec1 = await db.get(Section, sec1_id)
        sec2 = await db.get(Section, sec2_id)
        sub = await db.get(Subject, sub_id)
        assert any_uid and sec1 and sec2 and sub

        db.add(
            SchoolCalendar(
                school_id=sid,
                school_year_id=sec1.school_year_id,
                name="All Days",
                working_days=["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                holidays=[],
            )
        )

        # t1 has an EXPIRED assignment to sec1; t2 has NO assignments at all.
        t1_profile = await db.get(StaffProfile, uuid.UUID(school.ids["t1"]))
        db.add(
            TeachingAssignment(
                school_id=sid,
                staff_profile_id=t1_profile.id,
                section_id=sec1.id,
                subject_id=sub.id,
                starts_on=today - timedelta(days=40),
                ends_on=today - timedelta(days=1),
            )
        )

        # s_missing: absent today-4, today-3, today-1, but NO register on today-2 (not bridged -> NOT flagged at 3)
        # s_multi: 2 days A (today-2, today-1) + multi-period P on today-3 -> streak=2 (flagged only after threshold=2)
        # s_unrev: 3 overdue unreviewed HW (NOT flagged), 2 incomplete HW, 1 rejected snapshot / mismatched assessment_type
        s_missing = Student(school_id=sid, full_name="Missing Reg", admission_no="ADM-201", status="active")
        s_multi = Student(school_id=sid, full_name="Multi Slot", admission_no="ADM-202", status="active")
        s_unrev = Student(school_id=sid, full_name="Unreviewed HW", admission_no="ADM-203", status="active")
        db.add_all([s_missing, s_multi, s_unrev])
        await db.flush()

        e_m = Enrolment(school_id=sid, student_id=s_missing.id, section_id=sec1.id, school_year_id=sec1.school_year_id, roll_no="1", starts_on=today - timedelta(days=30), status="active")
        e_p = Enrolment(school_id=sid, student_id=s_multi.id, section_id=sec1.id, school_year_id=sec1.school_year_id, roll_no="2", starts_on=today - timedelta(days=30), status="active")
        e_u = Enrolment(school_id=sid, student_id=s_unrev.id, section_id=sec2.id, school_year_id=sec1.school_year_id, roll_no="1", starts_on=today - timedelta(days=30), status="active")
        db.add_all([e_m, e_p, e_u])
        await db.flush()

        # Attendance registers on today-4, today-3, today-1 (NO register on today-2 for sec1 -> gap!)
        for d_off in (4, 3, 1):
            reg = AttendanceRegister(
                school_id=sid, section_id=sec1.id, register_date=today - timedelta(days=d_off),
                slot_key="morning", state="confirmed", submitted_by_user_id=any_uid,
            )
            db.add(reg)
            await db.flush()
            db.add(AttendanceMark(school_id=sid, register_id=reg.id, enrolment_id=e_m.id, student_id=s_missing.id, status="A"))
            db.add(AttendanceMark(school_id=sid, register_id=reg.id, enrolment_id=e_p.id, student_id=s_multi.id, status="A"))

        # Give s_multi a morning+afternoon on today-2 and today-1 (both A), and afternoon P on today-3
        reg_p3 = AttendanceRegister(
            school_id=sid, section_id=sec1.id, register_date=today - timedelta(days=3),
            slot_key="afternoon", state="confirmed", submitted_by_user_id=any_uid,
        )
        reg_a2 = AttendanceRegister(
            school_id=sid, section_id=sec1.id, register_date=today - timedelta(days=2),
            slot_key="morning", state="confirmed", submitted_by_user_id=any_uid,
        )
        db.add_all([reg_p3, reg_a2])
        await db.flush()
        db.add(AttendanceMark(school_id=sid, register_id=reg_p3.id, enrolment_id=e_p.id, student_id=s_multi.id, status="P"))
        db.add(AttendanceMark(school_id=sid, register_id=reg_a2.id, enrolment_id=e_p.id, student_id=s_multi.id, status="A"))
        # Note: s_missing has NO mark on reg_a2 -> still missing on today-2!

        # 3 overdue unreviewed homework tasks for s_unrev -> must NOT trigger unfinished_work
        for idx in range(1, 4):
            hw = HomeworkTask(
                school_id=sid, section_id=sec2.id, subject_id=sub.id,
                title=f"Unrev HW {idx}", instructions="Check",
                due_date=today - timedelta(days=idx), status="published", created_by_user_id=any_uid,
            )
            db.add(hw)
            await db.flush()
            db.add(
                HomeworkCompletion(
                    school_id=sid, homework_id=hw.id, enrolment_id=e_u.id, student_id=s_unrev.id,
                    completion_status="unreviewed",
                )
            )

        # Mismatched assessment types (quiz 90% vs midterm 50%) -> must NOT trigger falling_scores
        scale = GradingScale(
            school_id=sid, name="S2",
            bands_json=[{"grade": "A", "min_pct": 80, "max_pct": 100}, {"grade": "F", "min_pct": 0, "max_pct": 79.9}],
        )
        db.add(scale)
        await db.flush()
        sess = ExamSession(
            school_id=sid, name="S2", term="T2", grading_scale_id=scale.id, status="published", created_by_user_id=any_uid,
        )
        db.add(sess)
        await db.flush()
        aq = ExamAssessment(
            school_id=sid, exam_session_id=sess.id, section_id=sec2.id, subject_id=sub.id,
            title="Q1", assessment_type="quiz", exam_date=today - timedelta(days=10),
            theory_max_marks=Decimal("100"), practical_max_marks=Decimal("0"), weight_percent=Decimal("30"),
        )
        am = ExamAssessment(
            school_id=sid, exam_session_id=sess.id, section_id=sec2.id, subject_id=sub.id,
            title="M1", assessment_type="midterm", exam_date=today - timedelta(days=3),
            theory_max_marks=Decimal("100"), practical_max_marks=Decimal("0"), weight_percent=Decimal("70"),
        )
        db.add_all([aq, am])
        await db.flush()
        db.add_all([
            ScoreEntry(school_id=sid, assessment_id=aq.id, student_id=s_unrev.id, status="scored", theory_marks=Decimal("90"), entered_by_user_id=any_uid),
            ScoreEntry(school_id=sid, assessment_id=am.id, student_id=s_unrev.id, status="scored", theory_marks=Decimal("50"), entered_by_user_id=any_uid),
        ])
        # Approved-but-unpublished ResultSnapshot (90 -> 40 quiz drop) must NOT trigger falling_scores!
        aq2 = ExamAssessment(
            school_id=sid, exam_session_id=sess.id, section_id=sec2.id, subject_id=sub.id,
            title="Q2", assessment_type="quiz", exam_date=today - timedelta(days=2),
            theory_max_marks=Decimal("100"), practical_max_marks=Decimal("0"), weight_percent=Decimal("30"),
        )
        db.add(aq2)
        await db.flush()
        db.add(
            ScoreEntry(
                school_id=sid, assessment_id=aq2.id, student_id=s_unrev.id,
                status="scored", theory_marks=Decimal("40"), entered_by_user_id=any_uid,
            )
        )
        db.add(
            ResultSnapshot(
                school_id=sid,
                exam_session_id=sess.id,
                student_id=s_unrev.id,
                snapshot_version=1,
                marks_version_hash="approved-only",
                status="approved",
                percentage_text="65",
                grade_label="F",
                payload_json={
                    "components": [
                        {"assessment_id": str(aq.id), "status": "scored", "obtained": "90", "max_marks": "100"},
                        {"assessment_id": str(aq2.id), "status": "scored", "obtained": "40", "max_marks": "100"},
                    ]
                },
                submitted_by_user_id=any_uid,
                approved_by_user_id=any_uid,
            )
        )
        await db.commit()

    base = f"/schools/{sid}"
    async with world.client() as owner_c, world.client() as t1_c, world.client() as t2_c:
        await signed_in(school, owner_c, "owner")
        await signed_in(school, t1_c, "t1")
        await signed_in(school, t2_c, "t2")

        # Expired assignment (t1) and no assignment (t2) -> 0 accessible students & 403 on manual creation
        assert (await t1_c.get(f"{base}/planning/support-flags/students")).json() == []
        assert (await t2_c.get(f"{base}/planning/support-flags/students")).json() == []
        assert (
            await t2_c.post(
                f"{base}/planning/support-flags",
                json={"student_id": str(s_multi.id), "source_type": "repeated_absences", "reason": "Unauthorized"},
            )
        ).status_code == 403

        # Default thresholds (3): scan creates 0 flags (missing register not bridged, unreviewed HW ignored, mismatched exam type ignored)
        th0 = await owner_c.get(f"{base}/planning/support-flags/thresholds")
        assert th0.status_code == 200
        assert th0.json()["repeated_absences_days"] == 3
        assert (await owner_c.post(f"{base}/planning/support-flags/scan")).json()["created_count"] == 0

        # Owner updates custom thresholds via SchoolSetting.value -> version increments and detection uses new threshold!
        th1 = await owner_c.put(
            f"{base}/planning/support-flags/thresholds",
            json={"repeated_absences_days": 2, "falling_scores_drop_pct": 25, "unfinished_work_count": 2},
        )
        assert th1.status_code == 200, th1.text
        assert th1.json()["repeated_absences_days"] == 2
        assert th1.json()["version"] == 1

        th2 = await owner_c.put(
            f"{base}/planning/support-flags/thresholds",
            json={"repeated_absences_days": 2, "falling_scores_drop_pct": 20, "unfinished_work_count": 3},
        )
        assert th2.status_code == 200
        assert th2.json()["version"] == 2
        assert (await owner_c.get(f"{base}/planning/support-flags/thresholds")).json()["repeated_absences_days"] == 2

        # Background worker scan job detects s_multi (streak=2 >= 2) and is idempotent on repeat run
        job1 = await scan_all_schools_support_flags(world.app.state.db_session_factory, enforce_runtime_role=False)
        assert job1["created_count"] >= 1
        flags = (await owner_c.get(f"{base}/planning/support-flags", params={"status": "open"})).json()
        assert [f["student_id"] for f in flags] == [str(s_multi.id)]

        job2 = await scan_all_schools_support_flags(world.app.state.db_session_factory, enforce_runtime_role=False)
        assert job2["created_count"] == 0

        # Concurrent duplicate prevention: simultaneous manual POST requests return one 200 and one 409 (never 500)
        r_a, r_b = await asyncio.gather(
            owner_c.post(
                f"{base}/planning/support-flags",
                json={"student_id": str(s_missing.id), "source_type": "unfinished_work", "reason": "Concurrent 1"},
            ),
            owner_c.post(
                f"{base}/planning/support-flags",
                json={"student_id": str(s_missing.id), "source_type": "unfinished_work", "reason": "Concurrent 2"},
            ),
        )
        assert sorted([r_a.status_code, r_b.status_code]) == [200, 409]

        # Write restrictions: suspended school blocks manual scan (403) and is skipped by background worker;
        # one school's failure in background scan does not stop other schools.
        async with world.db() as db:
            sch_row = await db.get(School, sid)
            assert sch_row is not None
            sch_row.status = "suspended"
            await db.commit()

        assert (await owner_c.post(f"{base}/planning/support-flags/scan")).status_code == 403
        job_suspended = await scan_all_schools_support_flags(
            world.app.state.db_session_factory, enforce_runtime_role=False
        )
        assert job_suspended["created_count"] == 0

        async with world.db() as db:
            sch_row = await db.get(School, sid)
            assert sch_row is not None
            sch_row.status = "active"
            await db.commit()

        # Verify fault isolation: even if one school raises during scan, remaining active schools still run
        calls = 0

        async def _flaky_scan(db_arg, school_arg):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("Simulated per-school scan error")
            from app.modules.planning.schemas import SupportFlagScanOut
            return SupportFlagScanOut(created_count=0, skipped_duplicates=0)

        with patch("app.modules.planning.support_flags.scan_school_support_flags_system", side_effect=_flaky_scan):
            res_iso = await scan_all_schools_support_flags(
                world.app.state.db_session_factory, enforce_runtime_role=False
            )
            assert res_iso["schools_failed"] == 1
            assert res_iso["schools_scanned"] >= 1
