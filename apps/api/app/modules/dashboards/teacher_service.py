from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.entitlements import get_school_entitlements
from app.core.policy import get_actor_permissions_in_scope
from app.core.tenancy import TenantContext
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.attendance.reporting import SchoolDays, load_school_days
from app.modules.communications.audience import Places, reader_of, school_now
from app.modules.communications.models import (
    CalendarEvent,
    Circular,
    CircularAcknowledgement,
)
from app.modules.dashboards import schemas as s
from app.modules.exams.models import ExamAssessment, ExamSession, ResultSnapshot, ScoreEntry
from app.modules.homework.models import HomeworkCompletion, HomeworkTask
from app.modules.notifications.models import StaffMessageDelivery
from app.modules.payroll.models import PayrollRun, Payslip
from app.modules.planning.models import EarlySupportFlag
from app.modules.setup.models import ClassLevel, Section, Subject
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.staff_ops.models import (
    StaffAttendanceRecord,
    StaffLeaveBalance,
    StaffLeaveDay,
    StaffLeaveRequest,
)
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, Role, RoleGrant, RolePermission, School, SchoolYear, User
from app.modules.timetable.models import (
    CoverAssignment,
    SchoolPeriod,
    SchoolRoom,
    TimetableSlot,
)
from app.workers.models import OutboxEvent


def _pct(numerator: int | float, denominator: int | float) -> float | None:
    if denominator <= 0:
        return None
    return round((numerator / denominator) * 100.0, 2)


async def get_teacher_dashboard(db: AsyncSession, actor: TenantContext) -> s.TeacherDashboardOut:
    """Aggregate personalized, role-scoped Teacher Dashboard data for the authenticated staff member."""
    if actor.context_type != "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher dashboard is only available in staff context",
        )

    perms = await get_actor_permissions_in_scope(db, actor)
    staff_profile = await db.scalar(
        select(StaffProfile).where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.membership_id == actor.membership_id,
            StaffProfile.status == "active",
        )
    )
    if "attendance.submit" not in perms:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Teacher dashboard requires attendance.submit permission",
        )

    school = await db.scalar(select(School).where(School.id == actor.school_id))
    assert school is not None
    user = await db.scalar(select(User).where(User.id == actor.user_id))
    local_now = await school_now(db, actor.school_id)
    today = local_now.date()
    now_utc = datetime.now(UTC)

    entitlements = await get_school_entitlements(db, actor.school_id)
    enabled_modules = entitlements.enabled_modules

    # Active role labels for this membership
    role_rows = list(
        await db.scalars(
            select(Role.name)
            .join(RoleGrant, RoleGrant.role_id == Role.id)
            .where(
                RoleGrant.school_id == actor.school_id,
                RoleGrant.membership_id == actor.membership_id,
                Role.school_id == actor.school_id,
                or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
                or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
            )
            .distinct()
        )
    )

    # Active academic session
    academic_year = await db.scalar(
        select(SchoolYear)
        .where(
            SchoolYear.school_id == actor.school_id,
            or_(
                SchoolYear.is_current.is_(True),
                and_(SchoolYear.starts_on <= today, SchoolYear.ends_on >= today),
            ),
        )
        .order_by(SchoolYear.is_current.desc(), SchoolYear.starts_on.desc())
        .limit(1)
    )

    # Intersect dated assignments with the scope of each attendance grant.
    grant_rows = (await db.execute(
        select(RoleGrant.campus_id, RoleGrant.section_id, RoleGrant.subject_id, RolePermission.permission_key)
        .join(RolePermission, RolePermission.role_id == RoleGrant.role_id)
        .where(
            RoleGrant.school_id == actor.school_id,
            RoleGrant.membership_id == actor.membership_id,
            RolePermission.school_id == actor.school_id,
            RolePermission.permission_key.in_(("attendance.submit", "students.read")),
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
    )).all()
    scopes = [(c, sec, sub) for c, sec, sub, perm in grant_rows if perm == "attendance.submit"]
    read_scopes = [(c, sec, sub) for c, sec, sub, perm in grant_rows if perm == "students.read"]
    if not scopes:
        raise HTTPException(403, "No current teaching permission")

    assignments: list[tuple[TeachingAssignment, Section, ClassLevel, Campus, Subject | None]] = []
    if staff_profile is not None:
        rows = await db.execute(
            select(TeachingAssignment, Section, ClassLevel, Campus, Subject)
            .join(
                Section,
                and_(
                    Section.school_id == TeachingAssignment.school_id,
                    Section.id == TeachingAssignment.section_id,
                ),
            )
            .join(
                ClassLevel,
                and_(
                    ClassLevel.school_id == Section.school_id,
                    ClassLevel.id == Section.class_level_id,
                ),
            )
            .join(
                Campus,
                and_(Campus.school_id == Section.school_id, Campus.id == Section.campus_id),
            )
            .outerjoin(
                Subject,
                and_(
                    Subject.school_id == TeachingAssignment.school_id,
                    Subject.id == TeachingAssignment.subject_id,
                ),
            )
            .where(
                Section.school_year_id.in_(select(SchoolYear.id).where(
                    SchoolYear.school_id == actor.school_id,
                    SchoolYear.starts_on <= today, SchoolYear.ends_on >= today,
                )),
                TeachingAssignment.school_id == actor.school_id,
                TeachingAssignment.staff_profile_id == staff_profile.id,
                TeachingAssignment.revoked_at.is_(None),
                TeachingAssignment.starts_on <= today,
                or_(TeachingAssignment.ends_on.is_(None), TeachingAssignment.ends_on >= today),
            )
            .order_by(ClassLevel.sort_order, Section.name)
        )
        assignments = list(rows.all())

    # Deduplicate assigned sections, subjects, and campuses
    section_map: dict[uuid.UUID, tuple[Section, ClassLevel, Campus]] = {}
    assigned_subject_ids: set[uuid.UUID] = set()
    # Map section_id -> set of assigned subject_ids (None means class-teacher / all subjects)
    section_subjects: dict[uuid.UUID, set[uuid.UUID] | None] = {}
    campus_names_set: set[str] = set()

    for ta, sec, cls, campus, _ in assignments:
        subjects = {
            ta.subject_id or subject for camp, section, subject in scopes
            if camp in (None, campus.id) and section in (None, sec.id)
            and (not ta.subject_id or subject in (None, ta.subject_id))
        }
        if not subjects:
            continue
        section_map[sec.id] = (sec, cls, campus)
        campus_names_set.add(campus.name)
        assigned_subject_ids.update(sub for sub in subjects if sub is not None)
        if None in subjects:
            section_subjects[sec.id] = None
        elif sec.id not in section_subjects:
            section_subjects[sec.id] = subjects
        elif section_subjects[sec.id] is not None:
            section_subjects[sec.id].update(subjects)

    if not campus_names_set and staff_profile is not None and staff_profile.campus_id is not None:
        c_name = await db.scalar(
            select(Campus.name).where(
                Campus.school_id == actor.school_id, Campus.id == staff_profile.campus_id
            )
        )
        if c_name:
            campus_names_set.add(c_name)

    assigned_section_ids = list(section_map.keys())

    # Check if teacher is on approved leave today
    on_approved_leave_today = False
    if staff_profile is not None:
        leave_today = await db.scalar(
            select(StaffLeaveDay.id).where(
                StaffLeaveDay.school_id == actor.school_id,
                StaffLeaveDay.staff_id == staff_profile.id,
                StaffLeaveDay.leave_date == today,
            )
        )
        on_approved_leave_today = leave_today is not None

    # Load school calendar & holidays
    school_days: SchoolDays = await load_school_days(db, actor.school_id)
    section_is_school_day: dict[uuid.UUID, bool] = {
        sid: school_days.is_school_day(sec, today) for sid, (sec, _, _) in section_map.items()
    }
    if section_is_school_day:
        is_holiday_today = not any(section_is_school_day.values())
    else:
        # Check school-wide calendar holiday if no sections assigned
        cal_holiday = await db.scalar(
            select(CalendarEvent.id).where(
                CalendarEvent.school_id == actor.school_id,
                CalendarEvent.event_type == "holiday",
                CalendarEvent.status == "scheduled",
                CalendarEvent.starts_on <= today,
                CalendarEvent.ends_on >= today,
                CalendarEvent.campus_id.is_(None),
            )
        )
        is_holiday_today = cal_holiday is not None

    # Active students in assigned sections (excluding withdrawn/transferred by effective date)
    active_enrolment_rows: list[tuple[uuid.UUID, uuid.UUID, uuid.UUID, str, str]] = []
    if assigned_section_ids:
        enr_rows = await db.execute(
            select(
                Enrolment.id,
                Enrolment.student_id,
                Enrolment.section_id,
                Enrolment.roll_no,
                Student.full_name,
            )
            .join(
                Student,
                and_(Student.school_id == Enrolment.school_id, Student.id == Enrolment.student_id),
            )
            .where(
                Enrolment.school_id == actor.school_id,
                Enrolment.section_id.in_(assigned_section_ids),
                Enrolment.status == "active",
                Enrolment.starts_on <= today,
                or_(Enrolment.ends_on.is_(None), Enrolment.ends_on >= today),
                Student.current_status == "active",
            )
        )
        active_enrolment_rows = list(enr_rows.all())

    unique_student_ids = {row[1] for row in active_enrolment_rows}
    students_by_section: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    student_meta: dict[uuid.UUID, tuple[str, str, uuid.UUID]] = {}
    for _enr_id, stu_id, sec_id, roll_no, full_name in active_enrolment_rows:
        students_by_section[sec_id].add(stu_id)
        student_meta[stu_id] = (full_name, roll_no, sec_id)

    # ------------------------------------------------------------------
    # Today's Timetable + Substitute Assignments
    # ------------------------------------------------------------------
    timetable_periods: list[s.TeacherTimetablePeriodOut] = []
    substitutions_list: list[s.TeacherSubstitutionItemOut] = []
    if staff_profile is not None:
        iso_weekday = today.isoweekday()
        regular_rows = await db.execute(
            select(
                TimetableSlot,
                SchoolPeriod,
                ClassLevel.name,
                Section,
                Campus.name,
                Subject.name,
                SchoolRoom.name,
            )
            .join(SchoolPeriod, SchoolPeriod.id == TimetableSlot.period_id)
            .join(Section, Section.id == TimetableSlot.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .join(Campus, Campus.id == Section.campus_id)
            .join(Subject, Subject.id == TimetableSlot.subject_id)
            .outerjoin(SchoolRoom, SchoolRoom.id == TimetableSlot.room_id)
            .where(
                TimetableSlot.school_id == actor.school_id,
                TimetableSlot.staff_id == staff_profile.id,
                TimetableSlot.status == "published",
                TimetableSlot.day_of_week == iso_weekday,
                TimetableSlot.effective_from <= today,
                or_(TimetableSlot.effective_to.is_(None), TimetableSlot.effective_to >= today),
            )
        )

        # Cover assignments where this teacher is the substitute (today & upcoming)
        AbsentStaff = aliased(StaffProfile)
        cover_rows = await db.execute(
            select(
                CoverAssignment,
                TimetableSlot,
                SchoolPeriod,
                ClassLevel.name,
                Section,
                Campus.name,
                Subject.name,
                SchoolRoom.name,
                AbsentStaff.full_name,
            )
            .join(TimetableSlot, TimetableSlot.id == CoverAssignment.timetable_slot_id)
            .join(SchoolPeriod, SchoolPeriod.id == TimetableSlot.period_id)
            .join(Section, Section.id == TimetableSlot.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .join(Campus, Campus.id == Section.campus_id)
            .join(Subject, Subject.id == TimetableSlot.subject_id)
            .outerjoin(SchoolRoom, SchoolRoom.id == TimetableSlot.room_id)
            .outerjoin(AbsentStaff, AbsentStaff.id == CoverAssignment.absent_staff_id)
            .where(
                CoverAssignment.school_id == actor.school_id,
                CoverAssignment.substitute_staff_id == staff_profile.id,
                CoverAssignment.status == "active",
                CoverAssignment.cover_date >= today,
                CoverAssignment.access_expires_at >= now_utc,
            )
            .order_by(CoverAssignment.cover_date.asc(), SchoolPeriod.starts_at.asc())
        )

        raw_today_items: list[tuple[SchoolPeriod, s.TeacherTimetablePeriodOut]] = []
        now_time = local_now.time()

        def _period_status(sec_obj: Section, period: SchoolPeriod) -> str:
            if on_approved_leave_today or not school_days.is_school_day(sec_obj, today):
                return "cancelled"
            if period.starts_at <= now_time < period.ends_at:
                return "ongoing"
            if now_time >= period.ends_at:
                return "ended"
            return "upcoming"

        for slot, period, cls_name, sec_obj, camp_name, subj_name, room_name in regular_rows.all():
            raw_today_items.append(
                (
                    period,
                    s.TeacherTimetablePeriodOut(
                        slot_id=slot.id,
                        period_code=period.code,
                        period_label=period.label,
                        starts_at=period.starts_at.strftime("%H:%M"),
                        ends_at=period.ends_at.strftime("%H:%M"),
                        subject_name=subj_name,
                        class_name=cls_name,
                        section_name=sec_obj.name,
                        campus_name=camp_name,
                        room_name=room_name,
                        is_substitute=False,
                        absent_teacher_name=None,
                        status=_period_status(sec_obj, period),
                        is_next=False,
                    ),
                )
            )

        for (
            cov,
            slot,
            period,
            cls_name,
            sec_obj,
            camp_name,
            subj_name,
            room_name,
            absent_name,
        ) in cover_rows.all():
            substitutions_list.append(
                s.TeacherSubstitutionItemOut(
                    id=cov.id,
                    cover_date=cov.cover_date,
                    period_label=period.label,
                    starts_at=period.starts_at.strftime("%H:%M"),
                    ends_at=period.ends_at.strftime("%H:%M"),
                    class_name=cls_name,
                    section_name=sec_obj.name,
                    subject_name=subj_name,
                    room_name=room_name,
                    absent_teacher_name=absent_name,
                )
            )
            if cov.cover_date == today:
                raw_today_items.append(
                    (
                        period,
                        s.TeacherTimetablePeriodOut(
                            slot_id=slot.id,
                            period_code=period.code,
                            period_label=period.label,
                            starts_at=period.starts_at.strftime("%H:%M"),
                            ends_at=period.ends_at.strftime("%H:%M"),
                            subject_name=subj_name,
                            class_name=cls_name,
                            section_name=sec_obj.name,
                            campus_name=camp_name,
                            room_name=room_name,
                            is_substitute=True,
                            absent_teacher_name=absent_name,
                            status=_period_status(sec_obj, period),
                            is_next=False,
                        ),
                    )
                )

        raw_today_items.sort(key=lambda item: (item[0].starts_at, item[1].is_substitute))
        highlighted = False
        for _, item in raw_today_items:
            if not highlighted and item.status in ("ongoing", "upcoming"):
                item.is_next = True
                highlighted = True
            timetable_periods.append(item)

    # ------------------------------------------------------------------
    # Today's Student Attendance & Weekly Trend
    # ------------------------------------------------------------------
    section_att_rows: list[s.TeacherSectionAttendanceOut] = []
    tot_eligible = 0
    tot_present = 0
    tot_absent = 0
    tot_late = 0
    tot_leave = 0
    tot_half = 0
    submitted_registers = 0
    pending_registers = 0

    if assigned_section_ids and "attendance" in enabled_modules:
        today_regs = list(
            await db.scalars(
                select(AttendanceRegister).where(
                    AttendanceRegister.school_id == actor.school_id,
                    AttendanceRegister.section_id.in_(assigned_section_ids),
                    AttendanceRegister.register_date == today,
                )
            )
        )
        regs_by_section: dict[uuid.UUID, list[AttendanceRegister]] = defaultdict(list)
        for register in sorted(today_regs, key=lambda row: row.slot_key):
            regs_by_section[register.section_id].append(register)

        marks_by_reg: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        if today_regs:
            reg_ids = [r.id for r in today_regs]
            mark_counts = await db.execute(
                select(AttendanceMark.register_id, AttendanceMark.status, func.count())
                .where(
                    AttendanceMark.school_id == actor.school_id,
                    AttendanceMark.register_id.in_(reg_ids),
                )
                .group_by(AttendanceMark.register_id, AttendanceMark.status)
            )
            for rid, st, cnt in mark_counts.all():
                marks_by_reg[rid][st] = int(cnt)

        for sid, (sec, cls, campus) in section_map.items():
            is_sday = section_is_school_day.get(sid, True)
            stu_count = len(students_by_section.get(sid, set()))
            registers = regs_by_section[sid]
            if not is_sday and not registers:
                stu_count = 0
            tot_eligible += stu_count
            if registers:
                counts: dict[str, int] = defaultdict(int)
                for reg in registers:
                    for mark, count in marks_by_reg[reg.id].items():
                        counts[mark] += count
                p = counts.get("P", 0)
                a = counts.get("A", 0)
                l_cnt = counts.get("L", 0)
                lv = counts.get("LV", 0)
                h = counts.get("H", 0)
                marked = p + a + l_cnt + lv + h
                unmarked = max(0, stu_count * len(registers) - marked)
                tot_present += p
                tot_absent += a
                tot_late += l_cnt
                tot_leave += lv
                tot_half += h
                submitted_registers += len(registers)
                states = {r.state for r in registers}
                reg_state = registers[0].state if len(states) == 1 else "mixed"
                sec_pct = _pct(p + l_cnt + 0.5 * h, marked)
            else:
                p = a = l_cnt = lv = h = 0
                unmarked = stu_count
                sec_pct = None
                if not is_sday:
                    reg_state = "holiday" if is_holiday_today else "non_working_day"
                elif not stu_count:
                    reg_state = "no_students"
                else:
                    reg_state = "not_marked"
                    pending_registers += 1

            section_att_rows.append(
                s.TeacherSectionAttendanceOut(
                    section_id=sid,
                    class_name=cls.name,
                    section_name=sec.name,
                    campus_name=campus.name,
                    is_school_day=is_sday,
                    register_state=reg_state,
                    slot_states={r.slot_key: r.state for r in registers},
                    total_students=stu_count,
                    present=p,
                    absent=a,
                    late=l_cnt,
                    on_leave=lv,
                    half_day=h,
                    unmarked=unmarked,
                    attendance_percentage=sec_pct,
                )
            )

    marked_total = tot_present + tot_absent + tot_late + tot_leave + tot_half
    overall_att_pct = _pct(tot_present + tot_late + 0.5 * tot_half, marked_total)

    # Weekly attendance trend (last 7 days ending today)
    weekly_trend: list[s.AttendanceTrendPointOut] = []
    if assigned_section_ids and "attendance" in enabled_modules:
        week_start_d = today - timedelta(days=6)
        trend_rows = await db.execute(
            select(
                AttendanceRegister.register_date,
                AttendanceMark.status,
                func.count(),
            )
            .join(
                AttendanceMark,
                and_(
                    AttendanceMark.school_id == AttendanceRegister.school_id,
                    AttendanceMark.register_id == AttendanceRegister.id,
                ),
            )
            .where(
                AttendanceRegister.school_id == actor.school_id,
                AttendanceRegister.section_id.in_(assigned_section_ids),
                AttendanceRegister.register_date >= week_start_d,
                AttendanceRegister.register_date <= today,
            )
            .group_by(AttendanceRegister.register_date, AttendanceMark.status)
        )
        by_day: dict[date, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for rdate, st, cnt in trend_rows.all():
            by_day[rdate][st] += int(cnt)

        for offset in range(6, -1, -1):
            d = today - timedelta(days=offset)
            day_counts = by_day[d]
            total_m = sum(day_counts.values())
            present_m = day_counts.get("P", 0) + day_counts.get("L", 0) + 0.5 * day_counts.get("H", 0)
            weekly_trend.append(
                s.AttendanceTrendPointOut(
                    date=d,
                    label=d.strftime("%a %d"),
                    attendance_percentage=_pct(present_m, total_m),
                    marked_count=total_m,
                )
            )

    # ------------------------------------------------------------------
    # Homework & Assignments
    # ------------------------------------------------------------------
    hw_total_active = 0
    hw_assigned_today = 0
    hw_due_today = 0
    hw_upcoming = 0
    hw_submitted = 0
    hw_missing = 0
    hw_unreviewed = 0
    hw_exempt = 0
    hw_recent_items: list[s.TeacherHomeworkItemOut] = []
    task_ids: list[uuid.UUID] = []
    comp_by_task: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    if assigned_section_ids:
        hw_rows = await db.execute(
            select(HomeworkTask, Subject.name)
            .outerjoin(
                Subject,
                and_(Subject.school_id == HomeworkTask.school_id, Subject.id == HomeworkTask.subject_id),
            )
            .where(
                HomeworkTask.school_id == actor.school_id,
                HomeworkTask.section_id.in_(assigned_section_ids),
                HomeworkTask.status == "published",
                or_(HomeworkTask.starts_on.is_(None), HomeworkTask.starts_on <= today),
                HomeworkTask.due_date >= today,
            )
            .order_by(HomeworkTask.due_date.asc(), HomeworkTask.created_at.desc())
        )
        authorized_tasks: list[tuple[HomeworkTask, str | None]] = []
        for task, subj_name in hw_rows.all():
            allowed_subjs = section_subjects.get(task.section_id)
            if allowed_subjs is not None:
                if task.subject_id not in allowed_subjs:
                    continue
            authorized_tasks.append((task, subj_name))

        hw_total_active = len(authorized_tasks)
        task_ids = [t.id for t, _ in authorized_tasks]
        if task_ids:
            comp_rows = await db.execute(
                select(
                    HomeworkCompletion.homework_id,
                    HomeworkCompletion.completion_status,
                    func.count(),
                )
                .where(
                    HomeworkCompletion.school_id == actor.school_id,
                    HomeworkCompletion.homework_id.in_(task_ids),
                    HomeworkCompletion.enrolment_id.in_([row[0] for row in active_enrolment_rows]),
                )
                .group_by(HomeworkCompletion.homework_id, HomeworkCompletion.completion_status)
            )
            for hwid, cst, cnt in comp_rows.all():
                comp_by_task[hwid][cst] = int(cnt)

        for task, subj_name in authorized_tasks:
            start_d = task.starts_on or (task.published_at.date() if task.published_at else task.created_at.date())
            if start_d == today:
                hw_assigned_today += 1
            if task.due_date == today:
                hw_due_today += 1
            elif task.due_date > today:
                hw_upcoming += 1

            c_map = comp_by_task[task.id]
            comp_cnt = c_map.get("completed", 0) + c_map.get("late", 0)
            miss_cnt = c_map.get("incomplete", 0)
            unrev_cnt = c_map.get("unreviewed", 0)
            ex_cnt = c_map.get("exempt", 0)
            hw_submitted += comp_cnt
            hw_missing += miss_cnt
            hw_unreviewed += unrev_cnt
            hw_exempt += ex_cnt

            if len(hw_recent_items) < 6:
                sec, cls, _ = section_map[task.section_id]
                total_c = comp_cnt + miss_cnt + unrev_cnt + ex_cnt
                hw_recent_items.append(
                    s.TeacherHomeworkItemOut(
                        id=task.id,
                        title=task.title,
                        subject_name=subj_name,
                        class_name=cls.name,
                        section_name=sec.name,
                        starts_on=task.starts_on,
                        due_date=task.due_date,
                        status=task.status,
                        completed_count=comp_cnt,
                        outstanding_count=miss_cnt,
                        unreviewed_count=unrev_cnt,
                        total_count=total_c,
                    )
                )

    hw_denom = hw_submitted + hw_missing + hw_unreviewed
    hw_completion_pct = _pct(hw_submitted, hw_denom)

    # ------------------------------------------------------------------
    # Exams, Results & Class Performance
    # ------------------------------------------------------------------
    upcoming_assessments_cnt = 0
    pending_marks_cnt = 0
    submitted_marks_cnt = 0
    published_results_cnt = 0
    exam_items: list[s.TeacherExamItemOut] = []
    class_perf_list: list[s.TeacherClassPerformanceOut] = []
    subj_perf_agg: dict[str, list[tuple[float | None, float | None]]] = defaultdict(list)

    if assigned_section_ids and "exams" in enabled_modules:
        assess_rows = await db.execute(
            select(ExamAssessment, ExamSession, Subject.name)
            .join(ExamSession, ExamSession.id == ExamAssessment.exam_session_id)
            .join(Subject, Subject.id == ExamAssessment.subject_id)
            .where(
                ExamAssessment.school_id == actor.school_id,
                ExamAssessment.section_id.in_(assigned_section_ids),
            )
            .order_by(ExamAssessment.exam_date.asc())
        )
        auth_assessments: list[tuple[ExamAssessment, ExamSession, str]] = []
        for assess, sess, subj_name in assess_rows.all():
            allowed_subjs = section_subjects.get(assess.section_id)
            if allowed_subjs is not None and assess.subject_id not in allowed_subjs:
                continue
            auth_assessments.append((assess, sess, subj_name))

        assess_ids = [a.id for a, _, _ in auth_assessments]
        # Entry progress requires statuses only. Performance uses immutable published marks.
        entered_by_assess: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
        published_scores: dict[uuid.UUID, list[tuple[float, float]]] = defaultdict(list)
        if assess_ids and unique_student_ids:
            entries = await db.execute(
                select(ScoreEntry.assessment_id, ScoreEntry.student_id).where(
                    ScoreEntry.school_id == actor.school_id,
                    ScoreEntry.assessment_id.in_(assess_ids),
                    ScoreEntry.student_id.in_(unique_student_ids),
                    ScoreEntry.status.in_(("scored", "absent", "exempt")),
                )
            )
            for aid, pupil in entries:
                entered_by_assess[aid].add(pupil)

            papers = {str(a.id): a for a, _, _ in auth_assessments}
            ranked_results = (
                select(
                    ResultSnapshot.student_id,
                    ResultSnapshot.exam_session_id,
                    ResultSnapshot.payload_json["components"].label("components"),
                    func.row_number().over(
                        partition_by=(ResultSnapshot.student_id, ResultSnapshot.exam_session_id),
                        order_by=ResultSnapshot.snapshot_version.desc(),
                    ).label("position"),
                )
                .where(
                    ResultSnapshot.school_id == actor.school_id,
                    ResultSnapshot.student_id.in_(unique_student_ids),
                    ResultSnapshot.exam_session_id.in_({a.exam_session_id for a in papers.values()}),
                    ResultSnapshot.status == "published",
                )
                .subquery()
            )
            snapshots = await db.execute(
                select(ranked_results.c.student_id, ranked_results.c.exam_session_id, ranked_results.c.components)
                .where(ranked_results.c.position == 1)
            )
            for pupil, session_id, components in snapshots:
                visible = False
                for component in components or []:
                    paper = papers.get(component.get("assessment_id"))
                    if (not paper or paper.exam_session_id != session_id
                            or pupil not in students_by_section[paper.section_id]):
                        continue
                    visible = True
                    if component.get("status") == "scored":
                        maximum = float(component["max_marks"])
                        if maximum > 0:
                            published_scores[paper.id].append((float(component["obtained"]), maximum))
                published_results_cnt += int(visible)

        perf_buckets: dict[tuple[uuid.UUID, uuid.UUID, str], dict[str, list[float] | int]] = {}

        for assess, sess, subj_name in auth_assessments:
            sec, cls, _ = section_map[assess.section_id]
            active_stu_ids = students_by_section.get(assess.section_id, set())
            total_stu = len(active_stu_ids)
            entered = len(entered_by_assess[assess.id] & active_stu_ids)

            if assess.exam_date >= today:
                upcoming_assessments_cnt += 1

            if total_stu > 0 and entered < total_stu:
                if assess.exam_date <= today:
                    pending_marks_cnt += 1
                marks_status = "pending" if entered == 0 else "partial"
            elif total_stu > 0:
                submitted_marks_cnt += 1
                marks_status = "complete"
            else:
                marks_status = "pending"

            total_max = float(assess.theory_max_marks) + float(assess.practical_max_marks)
            if len(exam_items) < 8 and (assess.exam_date >= today or marks_status != "complete"):
                exam_items.append(
                    s.TeacherExamItemOut(
                        assessment_id=assess.id,
                        exam_session_name=sess.name,
                        title=assess.title,
                        assessment_type=assess.assessment_type,
                        subject_name=subj_name,
                        class_name=cls.name,
                        section_name=sec.name,
                        exam_date=assess.exam_date,
                        total_marks=total_max,
                        entered_count=entered,
                        total_students=total_stu,
                        session_status=sess.status,
                        marks_status=marks_status,
                    )
                )

            # Performance aggregation using school's pass_marks (never hardcoded)
            key = (assess.section_id, assess.subject_id, subj_name)
            if key not in perf_buckets:
                perf_buckets[key] = {"pcts": [], "passed": 0, "scored": 0, "entered": 0, "expected": 0}
            b = perf_buckets[key]
            b["entered"] = int(b["entered"]) + entered
            b["expected"] = int(b["expected"]) + total_stu
            pass_threshold = float(assess.pass_marks)
            for obtained, maximum in published_scores[assess.id]:
                b["pcts"].append((obtained / maximum) * 100.0)  # type: ignore[union-attr]
                b["scored"] = int(b["scored"]) + 1
                if obtained >= pass_threshold:
                    b["passed"] = int(b["passed"]) + 1

        for (sec_id, _subj_id, subj_name), b in perf_buckets.items():
            sec, cls, _ = section_map[sec_id]
            pcts: list[float] = b["pcts"]  # type: ignore[assignment]
            avg_pct = round(sum(pcts) / len(pcts), 2) if pcts else None
            pass_pct = _pct(int(b["passed"]), int(b["scored"])) if int(b["scored"]) > 0 else None
            comp_pct = _pct(int(b["entered"]), int(b["expected"]))
            class_perf_list.append(
                s.TeacherClassPerformanceOut(
                    section_id=sec_id,
                    class_name=cls.name,
                    section_name=sec.name,
                    subject_name=subj_name,
                    average_percentage=avg_pct,
                    pass_percentage=pass_pct,
                    assessment_completion_percentage=comp_pct,
                )
            )
            if avg_pct is not None or pass_pct is not None:
                subj_perf_agg[subj_name].append((avg_pct, pass_pct))

    subject_perf_chart = [
        s.SubjectPerformancePointOut(
            subject_name=sname,
            average_percentage=(
                round(sum(v[0] for v in vals if v[0] is not None) / len([v for v in vals if v[0] is not None]), 2)
                if any(v[0] is not None for v in vals)
                else None
            ),
            pass_percentage=(
                round(sum(v[1] for v in vals if v[1] is not None) / len([v for v in vals if v[1] is not None]), 2)
                if any(v[1] is not None for v in vals)
                else None
            ),
        )
        for sname, vals in sorted(subj_perf_agg.items())
    ]

    # ------------------------------------------------------------------
    # Only recorded support decisions qualify. Do not infer risk from arbitrary counts.
    attention_students: list[s.TeacherAttentionStudentOut] = []
    readable_students = {
        pupil for pupil, (_, _, sid) in student_meta.items()
        if any(
            campus in (None, section_map[sid][2].id)
            and section in (None, sid)
            and (subject is None or section_subjects[sid] is None or subject in section_subjects[sid])
            for campus, section, subject in read_scopes
        )
    }
    if readable_students and "students.read" in perms:
        latest_flags = (
            select(
                EarlySupportFlag.id,
                func.row_number().over(
                    partition_by=EarlySupportFlag.student_id,
                    order_by=(EarlySupportFlag.created_at.desc(), EarlySupportFlag.id),
                ).label("position"),
            )
            .where(
                EarlySupportFlag.school_id == actor.school_id,
                EarlySupportFlag.student_id.in_(readable_students),
                EarlySupportFlag.status == "open",
            )
            .subquery()
        )
        flags = await db.scalars(
            select(EarlySupportFlag)
            .join(latest_flags, latest_flags.c.id == EarlySupportFlag.id)
            .where(latest_flags.c.position == 1)
            .order_by(EarlySupportFlag.created_at.desc(), EarlySupportFlag.id)
            .limit(10)
        )
        for fl in flags:
            fname, rno, sec_id = student_meta[fl.student_id]
            sec, cls, _ = section_map[sec_id]

            attention_students.append(
                s.TeacherAttentionStudentOut(
                    student_id=fl.student_id,
                    student_name=fname,
                    roll_no=rno,
                    class_name=cls.name,
                    section_name=sec.name,
                    reason_type={"repeated_absences": "repeated_absences", "unfinished_work": "missing_homework"}.get(
                        fl.source_type, "early_support"
                    ),
                    summary=fl.reason[:120],
                )
            )

    # ------------------------------------------------------------------
    # Phase 3: Personal Attendance, Leave, Payslip
    # ------------------------------------------------------------------
    p_today_status = "not_marked"
    p_check_in: datetime | None = None
    p_present = p_absent = p_late = p_leave = 0
    leave_balances: list[s.TeacherLeaveBalanceItemOut] = []
    leave_pending = leave_approved = leave_rejected = 0
    leave_upcoming: list[s.TeacherLeaveUpcomingItemOut] = []
    payslip_summary = s.TeacherPayslipSummaryOut(latest_period=None, status=None, is_available=False)

    if staff_profile is not None:
        month_start = today.replace(day=1)
        staff_att_rows = list(
            await db.scalars(
                select(StaffAttendanceRecord).where(
                    StaffAttendanceRecord.school_id == actor.school_id,
                    StaffAttendanceRecord.staff_id == staff_profile.id,
                    StaffAttendanceRecord.attendance_date >= month_start,
                    StaffAttendanceRecord.attendance_date <= today,
                )
            )
        )
        for rec in staff_att_rows:
            if rec.attendance_date == today:
                p_today_status = rec.status
                p_check_in = rec.check_in_at
            if rec.status == "present":
                p_present += 1
            elif rec.status == "late":
                p_late += 1
            elif rec.status == "absent":
                p_absent += 1
            elif rec.status == "on_leave":
                p_leave += 1

        if on_approved_leave_today and p_today_status == "not_marked":
            p_today_status = "on_leave"

        # Leave balances & requests
        bal_rows = list(
            await db.scalars(
                select(StaffLeaveBalance)
                .where(
                    StaffLeaveBalance.school_id == actor.school_id,
                    StaffLeaveBalance.staff_id == staff_profile.id,
                    StaffLeaveBalance.year == today.year,
                )
                .order_by(StaffLeaveBalance.leave_type.asc())
            )
        )
        leave_balances = [
            s.TeacherLeaveBalanceItemOut(
                leave_type=b.leave_type,
                allocated_days=b.allocated_days,
                used_days=b.used_days,
                remaining_days=max(0, b.allocated_days - b.used_days),
            )
            for b in bal_rows
        ]

        req_rows = list(
            await db.scalars(
                select(StaffLeaveRequest)
                .where(
                    StaffLeaveRequest.school_id == actor.school_id,
                    StaffLeaveRequest.staff_id == staff_profile.id,
                )
                .order_by(StaffLeaveRequest.start_date.desc())
            )
        )
        for req in req_rows:
            if req.status == "pending":
                leave_pending += 1
            elif req.status == "approved":
                leave_approved += 1
                if req.end_date >= today and len(leave_upcoming) < 4:
                    leave_upcoming.append(
                        s.TeacherLeaveUpcomingItemOut(
                            id=req.id,
                            leave_type=req.leave_type,
                            start_date=req.start_date,
                            end_date=req.end_date,
                            days_count=req.days_count,
                        )
                    )
            elif req.status == "rejected":
                leave_rejected += 1

        # Latest payslip availability (own only; no salary amount exposed on dashboard)
        latest_slip = (
            await db.execute(
                select(PayrollRun.period_key, PayrollRun.status)
                .join(
                    Payslip,
                    and_(
                        Payslip.school_id == PayrollRun.school_id,
                        Payslip.payroll_run_id == PayrollRun.id,
                    ),
                )
                .where(
                    PayrollRun.school_id == actor.school_id,
                    Payslip.staff_id == staff_profile.id,
                    PayrollRun.status.in_(["approved", "posted"]),
                )
                .order_by(PayrollRun.period_key.desc())
                .limit(1)
            )
        ).first()
        if latest_slip is not None:
            payslip_summary = s.TeacherPayslipSummaryOut(
                latest_period=latest_slip[0],
                status=latest_slip[1],
                is_available=True,
            )

    p_marked_days = p_present + p_late + p_absent + p_leave
    p_monthly_pct = _pct(p_present + p_late, p_marked_days)

    # ------------------------------------------------------------------
    # Messages, Pending Circulars, Upcoming Events (read-only; never marks read)
    # ------------------------------------------------------------------
    unread_msgs = int(
        (
            await db.scalar(
                select(func.count(StaffMessageDelivery.id)).where(
                    StaffMessageDelivery.school_id == actor.school_id,
                    StaffMessageDelivery.membership_id == actor.membership_id,
                    StaffMessageDelivery.purpose == "portal",
                    StaffMessageDelivery.read_at.is_(None),
                    StaffMessageDelivery.created_at <= func.now(),
                )
            )
        )
        or 0
    )

    msg_rows = await db.execute(
        select(StaffMessageDelivery, OutboxEvent.payload)
        .join(OutboxEvent, OutboxEvent.id == StaffMessageDelivery.outbox_event_id)
        .where(
            StaffMessageDelivery.school_id == actor.school_id,
            StaffMessageDelivery.membership_id == actor.membership_id,
            StaffMessageDelivery.purpose == "portal",
            OutboxEvent.school_id == actor.school_id,
            StaffMessageDelivery.created_at <= func.now(),
        )
        .order_by(StaffMessageDelivery.created_at.desc())
        .limit(5)
    )
    recent_messages: list[s.TeacherMessageItemOut] = []
    for delivery, payload in msg_rows.all():
        title = str((payload or {}).get("title") or "School Message")
        body_text = delivery.rendered_body or str((payload or {}).get("body") or "")
        preview = body_text[:140] + ("..." if len(body_text) > 140 else "")
        recent_messages.append(
            s.TeacherMessageItemOut(
                id=delivery.id,
                title=title,
                preview=preview,
                created_at=delivery.created_at,
                is_read=delivery.read_at is not None,
            )
        )

    # Visible circulars awaiting acknowledgement
    places = await Places.load(db, actor.school_id)
    reader = await reader_of(db, actor)

    circ_rows = list(
        await db.scalars(
            select(Circular).where(
                Circular.school_id == actor.school_id,
                Circular.status == "published",
                Circular.requires_acknowledgement.is_(True),
                or_(Circular.publish_at.is_(None), Circular.publish_at <= func.now()),
            )
        )
    )
    acked_pairs = set(
        (
            await db.execute(
                select(CircularAcknowledgement.circular_id, CircularAcknowledgement.circular_version).where(
                    CircularAcknowledgement.school_id == actor.school_id,
                    CircularAcknowledgement.membership_id == actor.membership_id,
                )
            )
        ).all()
    )
    pending_circulars = sum(
        1
        for c in circ_rows
        if reader.sees(c, c.audience)
        and (c.id, c.version) not in acked_pairs
    )

    # Upcoming events visible to this teacher
    ev_rows = list(
        await db.scalars(
            select(CalendarEvent)
            .where(
                CalendarEvent.school_id == actor.school_id,
                CalendarEvent.status == "scheduled",
                CalendarEvent.ends_on >= today,
            )
            .order_by(CalendarEvent.starts_on.asc())

        )
    )
    upcoming_events: list[s.TeacherEventItemOut] = []
    for ev in ev_rows:
        if not reader.sees(ev, ev.audience):
            continue
        upcoming_events.append(
            s.TeacherEventItemOut(
                id=ev.id,
                title=ev.title,
                event_type=ev.event_type,
                starts_on=ev.starts_on,
                ends_on=ev.ends_on,
                starts_at=ev.starts_at.strftime("%H:%M") if ev.starts_at else None,
                ends_at=ev.ends_at.strftime("%H:%M") if ev.ends_at else None,
                place_label=places.names(ev),
            )
        )
        if len(upcoming_events) >= 6:
            break

    # ------------------------------------------------------------------
    # Capabilities for Quick Actions
    # ------------------------------------------------------------------
    has_staff = staff_profile is not None
    capabilities = s.TeacherCapabilitiesOut(
        can_mark_attendance=("attendance.submit" in perms and "attendance" in enabled_modules),
        can_view_students=("students.read" in perms or "students.manage" in perms),
        can_apply_leave=has_staff,
        can_view_payslips=has_staff,
        can_view_timetable=("attendance.submit" in perms or "setup.manage" in perms),
        can_view_messages=("setup.manage" not in perms),
        can_view_calendar=True,
        can_view_planning=("attendance.submit" in perms or "setup.manage" in perms),
        can_view_exams=(
            ("attendance.submit" in perms or "results.approve" in perms or "setup.manage" in perms)
            and "exams" in enabled_modules
        ),
    )

    teacher_name = (
        staff_profile.full_name
        if staff_profile is not None
        else (user.full_name if user is not None else "Teacher")
    )

    return s.TeacherDashboardOut(
        header=s.TeacherHeaderOut(
            teacher_name=teacher_name,
            designation=staff_profile.designation if staff_profile else None,
            role_labels=role_rows,
            school_name=school.name,
            timezone=school.timezone,
            today=today,
            current_time_iso=local_now.isoformat(),
            day_name=today.strftime("%A"),
            academic_session=academic_year.name if academic_year else None,
            campuses=sorted(campus_names_set),
            has_staff_profile=has_staff,
            on_approved_leave_today=on_approved_leave_today,
            is_holiday_today=is_holiday_today,
        ),
        overview=s.TeacherOverviewOut(
            assigned_classes_count=len(assigned_section_ids),
            assigned_subjects_count=len(assigned_subject_ids),
            assigned_students_count=len(unique_student_ids),
            today_periods_count=len(timetable_periods),
            classes_awaiting_attendance=pending_registers,
            pending_homework_reviews=hw_unreviewed,
            pending_marks_entry=pending_marks_cnt,
            unread_messages_count=unread_msgs,
        ),
        timetable=s.TeacherTimetableSummaryOut(
            is_school_day=not is_holiday_today and not on_approved_leave_today,
            periods=timetable_periods,
        ),
        student_attendance=s.TeacherStudentAttendanceOut(
            total_eligible=tot_eligible,
            present=tot_present,
            absent=tot_absent,
            late=tot_late,
            on_leave=tot_leave,
            half_day=tot_half,
            attendance_percentage=overall_att_pct,
            submitted_registers=submitted_registers,
            pending_registers=pending_registers,
            sections=section_att_rows,
        ),
        homework=s.TeacherHomeworkSummaryOut(
            total_active=hw_total_active,
            assigned_today=hw_assigned_today,
            due_today=hw_due_today,
            upcoming_deadlines=hw_upcoming,
            submitted_count=hw_submitted,
            missing_count=hw_missing,
            pending_reviews=hw_unreviewed,
            completion_percentage=hw_completion_pct,
            recent_items=hw_recent_items,
        ),
        exams=s.TeacherExamsSummaryOut(
            upcoming_assessments_count=upcoming_assessments_cnt,
            pending_marks_entry_count=pending_marks_cnt,
            submitted_marks_count=submitted_marks_cnt,
            published_results_count=published_results_cnt,
            items=exam_items,
        ),
        class_performance=class_perf_list,
        attention_students=attention_students,
        charts=s.TeacherChartsOut(
            weekly_attendance_trend=weekly_trend,
            homework_breakdown=s.HomeworkChartBreakdownOut(
                completed=sum(c.get("completed", 0) for c in comp_by_task.values()) if assigned_section_ids else 0,
                late=sum(c.get("late", 0) for c in comp_by_task.values()) if assigned_section_ids else 0,
                incomplete=hw_missing,
                unreviewed=hw_unreviewed,
                exempt=hw_exempt,
            ),
            subject_performance=subject_perf_chart,
        ),
        personal_attendance=s.TeacherPersonalAttendanceOut(
            today_status=p_today_status,
            check_in_at=p_check_in,
            monthly_present=p_present,
            monthly_absent=p_absent,
            monthly_late=p_late,
            monthly_on_leave=p_leave,
            monthly_percentage=p_monthly_pct,
        ),
        leave_summary=s.TeacherLeaveSummaryOut(
            balances=leave_balances,
            pending_count=leave_pending,
            approved_count=leave_approved,
            rejected_count=leave_rejected,
            upcoming_approved=leave_upcoming,
        ),
        payslip=payslip_summary,
        communications=s.TeacherCommunicationsOut(
            unread_messages_count=unread_msgs,
            recent_messages=recent_messages,
            pending_circulars_count=pending_circulars,
            upcoming_events=upcoming_events,
        ),
        substitutions=substitutions_list,
        capabilities=capabilities,
    )
