import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse, Response as FastAPIResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.outbox import enqueue_outbox_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.decisions import decide_record
from app.modules.approvals.service import active_policy, ask_approval
from app.modules.notifications.service import publish_attendance_alerts
from app.modules.attendance.leave import decide_student_leave, request_student_leave
from app.modules.attendance.models import (
    AttendanceMark,
    AttendanceRegister,
    AttendanceRevision,
    DeviceEnrollment,
    StudentLeaveRequest,
)
from app.modules.attendance.reporting import (
    build_monthly_register_report,
    load_school_days,
    render_monthly_csv,
    render_monthly_pdf,
)
from app.modules.attendance.schemas import (
    AttendanceRevisionSummary,
    AttendanceStatus,
    DeviceEnrollmentSummary,
    DeviceEnrollRequest,
    FamilyAttendanceEntry,
    FamilyChildAttendanceResponse,
    MonthlyAttendanceReportResponse,
    MonthlyPupilReportRow,
    PendingCorrectionSummary,
    PrincipalOverviewResponse,
    RegisterCorrectionRequest,
    RegisterCorrectionResponse,
    RegisterPupilRow,
    RegisterRosterResponse,
    RegisterSubmitRequest,
    RegisterSubmitResponse,
    StudentLeaveCreateRequest,
    StudentLeaveSummary,
    SubmittedRegisterSummary,
    UnsubmittedClassSummary,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import ClassLevel, SchoolSetting, Section
from app.modules.setup.schemas import AttendancePolicyValue
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment, Student

router = APIRouter(prefix="/schools/{school_id}", tags=["attendance"])

ALLOWED_STATUSES: list[AttendanceStatus] = ["P", "A", "L", "LV", "H"]


async def _load_attendance_policy(
    session: AsyncSession, school_id: uuid.UUID
) -> AttendancePolicyValue:
    setting = await session.scalar(
        select(SchoolSetting).where(
            SchoolSetting.school_id == school_id,
            SchoolSetting.key == "attendance_policy",
        )
    )
    if setting is None:
        return AttendancePolicyValue()
    return AttendancePolicyValue.model_validate(setting.value)


async def _assert_section_access(
    session: AsyncSession,
    tenant: TenantContext,
    section_id: uuid.UUID,
    on_date: date,
) -> Section:
    section = await session.scalar(
        select(Section).where(Section.school_id == tenant.school_id, Section.id == section_id)
    )
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")

    if (
        await has_permission(session, tenant, "setup.manage", campus_id=section.campus_id)
        or await has_permission(session, tenant, "staff.manage", campus_id=section.campus_id)
        or await has_permission(session, tenant, "attendance.correct", campus_id=section.campus_id)
    ):
        return section

    assignment = await session.scalar(
        select(TeachingAssignment)
        .join(StaffProfile, StaffProfile.id == TeachingAssignment.staff_profile_id)
        .where(
            StaffProfile.school_id == tenant.school_id,
            StaffProfile.membership_id == tenant.membership_id,
            TeachingAssignment.school_id == tenant.school_id,
            TeachingAssignment.section_id == section_id,
            TeachingAssignment.revoked_at.is_(None),
            TeachingAssignment.starts_on <= on_date,
        )
        .where((TeachingAssignment.ends_on.is_(None)) | (TeachingAssignment.ends_on >= on_date))
    )
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not assigned to this section",
        )
    return section


async def _load_active_enrolments(
    session: AsyncSession,
    school_id: uuid.UUID,
    section_id: uuid.UUID,
    on_date: date,
    *, submitting: bool = False,
) -> list[tuple[Enrolment, Student]]:
    if submitting:
        # Serialize roster changes with the final eligibility check.
        await session.scalar(select(Section.id).where(Section.id == section_id,
            Section.school_id == school_id).with_for_update())
    rows = (
        await session.execute(
            select(Enrolment, Student)
            .join(Student, Student.id == Enrolment.student_id)
            .where(
                Enrolment.school_id == school_id,
                Enrolment.section_id == section_id,
                Enrolment.status == "active",
                Enrolment.starts_on <= on_date,
                Student.school_id == school_id,
            )
            .where((Enrolment.ends_on.is_(None)) | (Enrolment.ends_on >= on_date))
            .order_by(Enrolment.roll_no.asc(), Student.full_name.asc())
        )
    ).all()
    return [(e, s) for e, s in rows]


@router.get(
    "/sections/{section_id}/registers/{register_date}",
    response_model=RegisterRosterResponse,
    operation_id="getSectionRegister",
)
async def get_section_register(
    section_id: uuid.UUID,
    register_date: date,
    slot: str = Query(default="DAY", min_length=1, max_length=32),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> RegisterRosterResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: attendance.submit"
        )

    section = await _assert_section_access(session, tenant, section_id, register_date)
    class_level = await session.scalar(
        select(ClassLevel).where(
            ClassLevel.school_id == tenant.school_id,
            ClassLevel.id == section.class_level_id,
        )
    )
    section_name = f"{class_level.name} - {section.name}" if class_level else section.name

    policy = await _load_attendance_policy(session, tenant.school_id)
    enrolments = await _load_active_enrolments(
        session, tenant.school_id, section_id, register_date
    )

    student_ids = [s.id for _, s in enrolments]
    leave_by_student: dict[uuid.UUID, StudentLeaveRequest] = {}
    if student_ids:
        leaves = (
            await session.scalars(
                select(StudentLeaveRequest).where(
                    StudentLeaveRequest.school_id == tenant.school_id,
                    StudentLeaveRequest.student_id.in_(student_ids),
                    StudentLeaveRequest.status == "approved",
                    StudentLeaveRequest.starts_on <= register_date,
                    StudentLeaveRequest.ends_on >= register_date,
                )
            )
        ).all()
        for lv in leaves:
            leave_by_student[lv.student_id] = lv

    register = await session.scalar(
        select(AttendanceRegister).where(
            AttendanceRegister.school_id == tenant.school_id,
            AttendanceRegister.section_id == section_id,
            AttendanceRegister.register_date == register_date,
            AttendanceRegister.slot_key == slot.strip(),
        )
    )

    marks_by_enrolment: dict[uuid.UUID, AttendanceMark] = {}
    if register is not None:
        marks = (
            await session.scalars(
                select(AttendanceMark).where(
                    AttendanceMark.school_id == tenant.school_id,
                    AttendanceMark.register_id == register.id,
                )
            )
        ).all()
        marks_by_enrolment = {m.enrolment_id: m for m in marks}

    pupil_rows: list[RegisterPupilRow] = []
    for enr, stu in enrolments:
        leave = leave_by_student.get(stu.id)
        existing_mark = marks_by_enrolment.get(enr.id)
        pupil_rows.append(
            RegisterPupilRow(
                enrolment_id=enr.id,
                student_id=stu.id,
                admission_no=stu.admission_no,
                full_name=stu.full_name,
                roll_no=enr.roll_no,
                approved_leave=leave is not None,
                approved_leave_reason=leave.reason if leave else None,
                current_status=existing_mark.status if existing_mark else None,  # type: ignore[arg-type]
                minutes_late=existing_mark.minutes_late if existing_mark else None,
                reason=existing_mark.reason if existing_mark else None,
            )
        )

    return RegisterRosterResponse(
        register_id=register.id if register else None,
        section_id=section.id,
        section_name=section_name,
        date=register_date,
        slot=slot.strip(),
        roster_version=len(enrolments),
        version=register.version if register else 0,
        state=register.state if register else "open",  # type: ignore[arg-type]
        allowed=ALLOWED_STATUSES,
        late_cutoff_minutes=policy.late_cutoff_minutes,
        policy_mode=policy.mode,
        enrolments=pupil_rows,
    )


@router.post(
    "/registers/submit",
    response_model=RegisterSubmitResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="submitSectionRegister",
)
async def submit_section_register(
    body: RegisterSubmitRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
) -> Response:
    session, tenant = tenant_db
    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="attendance.submit",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.response_status, content=replay.response_body)

    await _assert_section_access(session, tenant, body.section_id, body.date)
    slot_key = body.slot.strip()

    existing = await session.scalar(
        select(AttendanceRegister).where(
            AttendanceRegister.school_id == tenant.school_id,
            AttendanceRegister.section_id == body.section_id,
            AttendanceRegister.register_date == body.date,
            AttendanceRegister.slot_key == slot_key,
        )
    )
    if existing is not None and existing.version != body.expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "REGISTER_CHANGED",
                "current_version": existing.version,
                "detail": "Refresh the class and review changed rows.",
            },
        )
    if existing is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "REGISTER_CHANGED",
                "current_version": existing.version,
                "detail": "Register already submitted; use corrections to amend.",
            },
        )

    enrolments = await _load_active_enrolments(
        session, tenant.school_id, body.section_id, body.date, submitting=True
    )
    if not enrolments:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No active enrolments in section for this date",
        )

    enrolment_map = {enr.id: (enr, stu) for enr, stu in enrolments}
    submitted_ids = [m.enrolment_id for m in body.marks]
    if len(submitted_ids) != len(set(submitted_ids)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Repeated enrolment_id in marks",
        )
    if set(submitted_ids) != set(enrolment_map.keys()):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Marks must cover every eligible pupil in the section roster exactly once",
        )

    policy = await _load_attendance_policy(session, tenant.school_id)
    now = datetime.now(timezone.utc)
    register_state = "confirmed" if policy.notify_on_submit else "submitted"

    register = AttendanceRegister(
        school_id=tenant.school_id,
        section_id=body.section_id,
        register_date=body.date,
        slot_key=slot_key,
        roster_version=body.roster_version,
        version=1,
        state=register_state,
        policy_mode=policy.mode,
        notify_on_submit=policy.notify_on_submit,
        late_cutoff_minutes=policy.late_cutoff_minutes,
        submitted_by_user_id=tenant.user_id,
        submitted_at=now,
        confirmed_by_user_id=tenant.user_id if register_state == "confirmed" else None,
        confirmed_at=now if register_state == "confirmed" else None,
    )
    session.add(register)
    await session.flush()

    counts: dict[str, int] = {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0}
    alert_events = []
    absence_events = 0
    revision_changes: list[dict] = []

    for mark_in in body.marks:
        enr, stu = enrolment_map[mark_in.enrolment_id]
        mark = AttendanceMark(
            school_id=tenant.school_id,
            register_id=register.id,
            enrolment_id=enr.id,
            student_id=stu.id,
            status=mark_in.status,
            minutes_late=mark_in.minutes_late if mark_in.status == "L" else None,
            reason=mark_in.reason.strip() if mark_in.reason else None,
        )
        session.add(mark)
        counts[mark_in.status] = counts.get(mark_in.status, 0) + 1
        revision_changes.append(
            {
                "enrolment_id": str(enr.id),
                "student_id": str(stu.id),
                "status": mark_in.status,
                "minutes_late": mark.minutes_late,
            }
        )

        if register_state == "confirmed" and mark_in.status == "A":
            absence_events += 1
            event = await enqueue_outbox_event(
                session,
                school_id=tenant.school_id,
                event_type="attendance.absence_detected",
                aggregate_type="attendance_register",
                aggregate_id=str(register.id),
                payload={
                    "register_id": str(register.id),
                    "student_id": str(stu.id),
                    "section_id": str(body.section_id),
                    "date": body.date.isoformat(),
                    "slot": slot_key,
                },
            )
            alert_events.append(event)

    await publish_attendance_alerts(session, register, alert_events)
    revision = AttendanceRevision(
        school_id=tenant.school_id,
        register_id=register.id,
        version=1,
        actor_user_id=tenant.user_id,
        action=register_state,
        changes=revision_changes,
    )
    session.add(revision)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action=f"attendance.{register_state}",
        target_type="attendance_register",
        target_id=str(register.id),
        metadata={
            "section_id": str(body.section_id),
            "date": body.date.isoformat(),
            "slot": slot_key,
            "counts": counts,
            "absence_events": absence_events,
        },
    )

    resp = RegisterSubmitResponse(
        id=register.id,
        section_id=register.section_id,
        date=register.register_date,
        slot=register.slot_key,
        state=register.state,
        version=register.version,
        counts={k: v for k, v in counts.items() if v > 0},
        absence_events=absence_events,
    )
    payload = resp.model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="attendance.submit",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=payload)


@router.get(
    "/leave-requests",
    response_model=list[StudentLeaveSummary],
    operation_id="listStudentLeaveRequests",
)
async def list_student_leave_requests(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[StudentLeaveSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "students.read")
        or await has_permission(session, tenant, "attendance.submit")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    rows = (
        await session.scalars(
            select(StudentLeaveRequest)
            .where(StudentLeaveRequest.school_id == tenant.school_id)
            .order_by(StudentLeaveRequest.starts_on.desc())
        )
    ).all()
    return [StudentLeaveSummary.model_validate(r) for r in rows]


@router.post(
    "/leave-requests",
    response_model=StudentLeaveSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createStudentLeaveRequest",
)
async def create_student_leave_request(
    body: StudentLeaveCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StudentLeaveSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "students.manage")
        or await has_permission(session, tenant, "guardians.verify")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    leave = await request_student_leave(
        session, tenant, body.student_id, body.starts_on, body.ends_on, body.reason
    )
    return StudentLeaveSummary.model_validate(leave)


@router.post(
    "/leave-requests/{leave_id}/approve",
    response_model=StudentLeaveSummary,
    operation_id="approveStudentLeaveRequest",
)
async def approve_student_leave_request(
    leave_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StudentLeaveSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "students.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    if not await decide_record(session, tenant, "student_leave_request", leave_id, True):
        await decide_student_leave(session, tenant, leave_id, True)
    leave = await session.scalar(
        select(StudentLeaveRequest)
        .where(StudentLeaveRequest.school_id == tenant.school_id, StudentLeaveRequest.id == leave_id)
        .execution_options(populate_existing=True)
    )
    return StudentLeaveSummary.model_validate(leave)


@router.get(
    "/family/children/{student_id}/attendance",
    response_model=FamilyChildAttendanceResponse,
    operation_id="getFamilyChildAttendance",
)
async def get_family_child_attendance(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FamilyChildAttendanceResponse:
    session, tenant = tenant_db
    now = datetime.now(timezone.utc)
    link_row = (
        await session.execute(
            select(StudentGuardianLink, Guardian)
            .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
            .where(
                Guardian.school_id == tenant.school_id,
                Guardian.user_id == tenant.user_id,
                StudentGuardianLink.school_id == tenant.school_id,
                StudentGuardianLink.student_id == student_id,
            )
        )
    ).first()
    if link_row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified guardian link required",
        )
    link = link_row[0]
    if (
        link.verification_status != "verified"
        or link.revoked_at is not None
        or (link.expires_at is not None and link.expires_at <= now)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verified guardian link required",
        )
    if not link.can_view_attendance:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Attendance access is restricted for this guardian link",
        )

    rows = (
        await session.execute(
            select(AttendanceMark, AttendanceRegister, Section, ClassLevel)
            .join(AttendanceRegister, AttendanceRegister.id == AttendanceMark.register_id)
            .join(Section, Section.id == AttendanceRegister.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                AttendanceMark.school_id == tenant.school_id,
                AttendanceMark.student_id == student_id,
                AttendanceRegister.school_id == tenant.school_id,
                AttendanceRegister.state.in_(("confirmed", "corrected")),
                Section.school_id == tenant.school_id,
                ClassLevel.school_id == tenant.school_id,
            )
            .order_by(AttendanceRegister.register_date.desc())
            .limit(60)
        )
    ).all()

    counts: dict[str, int] = {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0}
    entries: list[FamilyAttendanceEntry] = []
    for mark, reg, sec, cls in rows:
        counts[mark.status] = counts.get(mark.status, 0) + 1
        entries.append(
            FamilyAttendanceEntry(
                register_id=reg.id,
                date=reg.register_date,
                slot=reg.slot_key,
                section_name=f"{cls.name} - {sec.name}",
                status=mark.status,  # type: ignore[arg-type]
                minutes_late=mark.minutes_late,
                reason=mark.reason,
            )
        )

    return FamilyChildAttendanceResponse(
        student_id=student_id,
        total_sessions=len(entries),
        counts=counts,
        entries=entries,
    )


async def _apply_correction_changes(
    session: AsyncSession,
    tenant: TenantContext,
    register: AttendanceRegister,
    changes: list[dict],
    reason: str,
) -> tuple[dict[str, int], int, int]:
    marks = (
        await session.scalars(
            select(AttendanceMark).where(
                AttendanceMark.school_id == tenant.school_id,
                AttendanceMark.register_id == register.id,
            )
        )
    ).all()
    marks_by_enrolment = {m.enrolment_id: m for m in marks}

    alert_events = []
    created_absences = 0
    cancelled_absences = 0

    for item in changes:
        enr_id = uuid.UUID(str(item["enrolment_id"]))
        mark = marks_by_enrolment.get(enr_id)
        if mark is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Enrolment {enr_id} not found in register",
            )
        old_status = mark.status
        new_status = str(item["new_status"])
        mark.status = new_status
        mark.minutes_late = item.get("minutes_late") if new_status == "L" else None
        if item.get("reason") is not None:
            mark.reason = item["reason"]

        if old_status != "A" and new_status == "A":
            created_absences += 1
            event = await enqueue_outbox_event(
                session,
                school_id=tenant.school_id,
                event_type="attendance.absence_detected",
                aggregate_type="attendance_register",
                aggregate_id=str(register.id),
                payload={
                    "register_id": str(register.id),
                    "student_id": str(mark.student_id),
                    "date": register.register_date.isoformat(),
                    "reason": reason,
                },
            )
            alert_events.append(event)
        elif old_status == "A" and new_status != "A":
            cancelled_absences += 1
            event = await enqueue_outbox_event(
                session,
                school_id=tenant.school_id,
                event_type="attendance.absence_cancelled",
                aggregate_type="attendance_register",
                aggregate_id=str(register.id),
                payload={
                    "register_id": str(register.id),
                    "student_id": str(mark.student_id),
                    "date": register.register_date.isoformat(),
                    "new_status": new_status,
                    "reason": reason,
                },
            )
            alert_events.append(event)

    register.version += 1
    register.state = "corrected"
    await session.flush()
    await publish_attendance_alerts(session, register, alert_events)

    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="attendance.register_corrected",
        aggregate_type="attendance_register",
        aggregate_id=str(register.id),
        payload={
            "register_id": str(register.id),
            "version": register.version,
            "reason": reason,
        },
    )

    counts: dict[str, int] = {"P": 0, "A": 0, "L": 0, "LV": 0, "H": 0}
    for m in marks_by_enrolment.values():
        counts[m.status] = counts.get(m.status, 0) + 1
    return {k: v for k, v in counts.items() if v > 0}, created_absences, cancelled_absences


@router.post(
    "/registers/{register_id}/corrections",
    response_model=RegisterCorrectionResponse,
    operation_id="submitRegisterCorrection",
)
async def submit_register_correction(
    register_id: uuid.UUID,
    body: RegisterCorrectionRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: attendance.submit"
        )

    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"attendance.correct.{register_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.response_status, content=replay.response_body)

    register = await session.scalar(
        select(AttendanceRegister).where(
            AttendanceRegister.school_id == tenant.school_id,
            AttendanceRegister.id == register_id,
        ).with_for_update()
    )
    if register is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Register not found")

    await _assert_section_access(session, tenant, register.section_id, register.register_date)

    if register.version != body.expected_version:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "code": "REGISTER_CHANGED",
                "current_version": register.version,
                "detail": "Refresh the class and review changed rows.",
            },
        )

    marks = (
        await session.scalars(
            select(AttendanceMark).where(
                AttendanceMark.school_id == tenant.school_id,
                AttendanceMark.register_id == register.id,
            )
        )
    ).all()
    marks_by_enr = {m.enrolment_id: m for m in marks}

    change_records: list[dict] = []
    for ch in body.changes:
        existing_mark = marks_by_enr.get(ch.enrolment_id)
        if existing_mark is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Enrolment {ch.enrolment_id} not found in register",
            )
        change_records.append(
            {
                "enrolment_id": str(ch.enrolment_id),
                "student_id": str(existing_mark.student_id),
                "old_status": existing_mark.status,
                "new_status": ch.status,
                "minutes_late": ch.minutes_late,
                "reason": ch.reason,
            }
        )

    policy = await _load_attendance_policy(session, tenant.school_id)
    can_approve = await has_permission(session, tenant, "attendance.correct")

    needs_approval = await active_policy(session, tenant.school_id, "attendance_change") is not None

    if needs_approval or (policy.require_correction_approval and not can_approve):
        changing = {record["enrolment_id"] for record in change_records}
        for waiting in await session.scalars(
            select(AttendanceRevision).where(
                AttendanceRevision.school_id == tenant.school_id,
                AttendanceRevision.register_id == register.id,
                AttendanceRevision.action == "pending_approval",
            )
        ):
            if changing & {change["enrolment_id"] for change in waiting.changes}:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "A correction for one of these students is already waiting for approval",
                )
        revision = AttendanceRevision(
            school_id=tenant.school_id,
            register_id=register.id,
            version=register.version,
            actor_user_id=tenant.user_id,
            action="pending_approval",
            reason=body.reason.strip(),
            changes=change_records,
        )
        session.add(revision)
        await session.flush()

        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="attendance.correction_requested",
            target_type="attendance_register",
            target_id=str(register.id),
            reason=body.reason.strip(),
        )
        await ask_approval(session, tenant, "attendance_change", "attendance_revision", revision.id)
        counts_now: dict[str, int] = {}
        for m in marks:
            counts_now[m.status] = counts_now.get(m.status, 0) + 1
        resp = RegisterCorrectionResponse(
            id=register.id,
            register_id=register.id,
            state=register.state,
            version=register.version,
            pending_approval=True,
            revision_id=revision.id,
            counts=counts_now,
            absence_events_created=0,
            absence_events_cancelled=0,
        )
        payload = resp.model_dump(mode="json")
    else:
        counts_after, created_abs, cancelled_abs = await _apply_correction_changes(
            session, tenant, register, change_records, body.reason.strip()
        )
        revision = AttendanceRevision(
            school_id=tenant.school_id,
            register_id=register.id,
            version=register.version,
            actor_user_id=tenant.user_id,
            action="corrected",
            reason=body.reason.strip(),
            changes=change_records,
        )
        session.add(revision)
        await session.flush()

        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="attendance.corrected",
            target_type="attendance_register",
            target_id=str(register.id),
            reason=body.reason.strip(),
            metadata={"version": register.version},
        )
        resp = RegisterCorrectionResponse(
            id=register.id,
            register_id=register.id,
            state=register.state,
            version=register.version,
            pending_approval=False,
            revision_id=revision.id,
            counts=counts_after,
            absence_events_created=created_abs,
            absence_events_cancelled=cancelled_abs,
        )
        payload = resp.model_dump(mode="json")

    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"attendance.correct.{register_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_200_OK,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.post(
    "/registers/{register_id}/corrections/{revision_id}/approve",
    response_model=RegisterCorrectionResponse,
    operation_id="approveRegisterCorrection",
)
async def approve_register_correction(
    register_id: uuid.UUID,
    revision_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("attendance.correct")
    ),
) -> RegisterCorrectionResponse:
    session, tenant = tenant_db
    revision = await session.scalar(
        select(AttendanceRevision.id).where(
            AttendanceRevision.school_id == tenant.school_id,
            AttendanceRevision.register_id == register_id,
            AttendanceRevision.id == revision_id,
            AttendanceRevision.action == "pending_approval",
        )
    )
    if revision is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pending correction not found"
        )
    if not await decide_record(session, tenant, "attendance_revision", revision_id, True):
        return await apply_correction(session, tenant, revision_id)

    register = await session.scalar(
        select(AttendanceRegister)
        .where(AttendanceRegister.school_id == tenant.school_id, AttendanceRegister.id == register_id)
        .execution_options(populate_existing=True)
    )
    revision = await session.scalar(
        select(AttendanceRevision)
        .where(AttendanceRevision.school_id == tenant.school_id, AttendanceRevision.id == revision_id)
        .execution_options(populate_existing=True)
    )
    counts = {
        mark: count
        for mark, count in await session.execute(
            select(AttendanceMark.status, func.count())
            .where(AttendanceMark.school_id == tenant.school_id, AttendanceMark.register_id == register_id)
            .group_by(AttendanceMark.status)
        )
    }
    moved = [(c["old_status"] == "A", c["new_status"] == "A") for c in revision.changes]
    waiting = revision.action == "pending_approval"
    return RegisterCorrectionResponse(
        id=register.id,
        register_id=register.id,
        state=register.state,
        version=register.version,
        pending_approval=waiting,
        revision_id=revision.id,
        counts=counts,
        absence_events_created=0 if waiting else moved.count((False, True)),
        absence_events_cancelled=0 if waiting else moved.count((True, False)),
    )


async def _waiting_correction(
    session: AsyncSession, tenant: TenantContext, revision_id: uuid.UUID
) -> tuple[AttendanceRegister, AttendanceRevision]:
    revision = await session.scalar(
        select(AttendanceRevision)
        .where(AttendanceRevision.school_id == tenant.school_id, AttendanceRevision.id == revision_id)
        .with_for_update()
    )
    if revision is None or revision.action != "pending_approval":
        raise HTTPException(status.HTTP_409_CONFLICT, "This correction is no longer waiting for approval")
    register = await session.scalar(
        select(AttendanceRegister)
        .where(AttendanceRegister.school_id == tenant.school_id, AttendanceRegister.id == revision.register_id)
        .with_for_update()
    )
    return register, revision


async def apply_correction(
    session: AsyncSession, tenant: TenantContext, revision_id: uuid.UUID
) -> RegisterCorrectionResponse:
    """Put an approved correction into the register."""
    register, revision = await _waiting_correction(session, tenant, revision_id)
    current = {
        str(enrolment_id): mark
        for enrolment_id, mark in await session.execute(
            select(AttendanceMark.enrolment_id, AttendanceMark.status).where(
                AttendanceMark.school_id == tenant.school_id, AttendanceMark.register_id == register.id
            )
        )
    }
    if any(current.get(c["enrolment_id"]) != c["old_status"] for c in revision.changes):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Attendance was changed after this was sent. Reject it, and have the correction sent again",
        )

    counts_after, created_abs, cancelled_abs = await _apply_correction_changes(
        session, tenant, register, list(revision.changes), revision.reason or "Approved"
    )
    revision.action = "corrected"
    revision.version = register.version
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="attendance.correction_approved",
        target_type="attendance_register",
        target_id=str(register.id),
        reason=revision.reason,
        metadata={"revision_id": str(revision.id), "version": register.version},
    )
    return RegisterCorrectionResponse(
        id=register.id,
        register_id=register.id,
        state=register.state,
        version=register.version,
        pending_approval=False,
        revision_id=revision.id,
        counts=counts_after,
        absence_events_created=created_abs,
        absence_events_cancelled=cancelled_abs,
    )


async def reject_correction(session: AsyncSession, tenant: TenantContext, revision_id: uuid.UUID) -> None:
    """The register stays as it was."""
    register, revision = await _waiting_correction(session, tenant, revision_id)
    revision.action = "rejected"
    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="attendance.correction_rejected",
        target_type="attendance_register",
        target_id=str(register.id),
        metadata={"revision_id": str(revision.id)},
    )


@router.get(
    "/registers/{register_id}/revisions",
    response_model=list[AttendanceRevisionSummary],
    operation_id="listRegisterRevisions",
)
async def list_register_revisions(
    register_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[AttendanceRevisionSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    rows = (
        await session.scalars(
            select(AttendanceRevision)
            .where(
                AttendanceRevision.school_id == tenant.school_id,
                AttendanceRevision.register_id == register_id,
            )
            .order_by(AttendanceRevision.created_at.asc())
        )
    ).all()
    return [AttendanceRevisionSummary.model_validate(r) for r in rows]


@router.get(
    "/principal/overview",
    response_model=PrincipalOverviewResponse,
    operation_id="getPrincipalOverview",
)
async def get_principal_overview(
    target_date: date = Query(default_factory=date.today, alias="date"),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PrincipalOverviewResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.correct")
        or await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "staff.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    sections = (
        await session.execute(
            select(Section, ClassLevel)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(Section.school_id == tenant.school_id, ClassLevel.school_id == tenant.school_id)
            .order_by(ClassLevel.sort_order.asc(), Section.name.asc())
        )
    ).all()

    # Campuses and years can keep different calendars, so ask for each section.
    calendar_days = await load_school_days(session, tenant.school_id)
    open_sections = {
        sec.id for sec, _ in sections if calendar_days.is_school_day(sec, target_date)
    }
    is_school_day = bool(open_sections) or not sections

    registers = (
        await session.scalars(
            select(AttendanceRegister).where(
                AttendanceRegister.school_id == tenant.school_id,
                AttendanceRegister.register_date == target_date,
                AttendanceRegister.slot_key == "DAY",
            )
        )
    ).all()
    reg_by_section = {r.section_id: r for r in registers}

    unsubmitted: list[UnsubmittedClassSummary] = []
    submitted: list[SubmittedRegisterSummary] = []

    for sec, cls in sections:
        sec_name = f"{cls.name} - {sec.name}"
        reg = reg_by_section.get(sec.id)
        if reg is None:
            if sec.id not in open_sections:
                continue
            enr_rows = (
                await session.scalars(
                    select(Enrolment.id).where(
                        Enrolment.school_id == tenant.school_id,
                        Enrolment.section_id == sec.id,
                        Enrolment.status == "active",
                        Enrolment.starts_on <= target_date,
                    )
                    .where((Enrolment.ends_on.is_(None)) | (Enrolment.ends_on >= target_date))
                )
            ).all()
            if enr_rows:
                unsubmitted.append(
                    UnsubmittedClassSummary(
                        section_id=sec.id,
                        section_name=sec_name,
                        enrolled_count=len(enr_rows),
                    )
                )
        else:
            marks = (
                await session.scalars(
                    select(AttendanceMark.status).where(
                        AttendanceMark.school_id == tenant.school_id,
                        AttendanceMark.register_id == reg.id,
                    )
                )
            ).all()
            counts: dict[str, int] = {}
            for st in marks:
                counts[st] = counts.get(st, 0) + 1
            submitted.append(
                SubmittedRegisterSummary(
                    register_id=reg.id,
                    section_id=sec.id,
                    section_name=sec_name,
                    state=reg.state,
                    version=reg.version,
                    counts=counts,
                )
            )

    pending_rows = (
        await session.execute(
            select(AttendanceRevision, AttendanceRegister, Section, ClassLevel)
            .join(AttendanceRegister, AttendanceRegister.id == AttendanceRevision.register_id)
            .join(Section, Section.id == AttendanceRegister.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(
                AttendanceRevision.school_id == tenant.school_id,
                AttendanceRevision.action == "pending_approval",
                AttendanceRegister.school_id == tenant.school_id,
                Section.school_id == tenant.school_id,
                ClassLevel.school_id == tenant.school_id,
            )
            .order_by(AttendanceRevision.created_at.desc())
        )
    ).all()

    pending_corrections = [
        PendingCorrectionSummary(
            revision_id=rev.id,
            register_id=reg.id,
            section_name=f"{cls.name} - {sec.name}",
            register_date=reg.register_date,
            reason=rev.reason,
            requested_by_user_id=rev.actor_user_id,
            created_at=rev.created_at,
            changes_count=len(rev.changes),
        )
        for rev, reg, sec, cls in pending_rows
    ]

    expected_classes = len(unsubmitted) + len(submitted)
    confirmed_classes = sum(1 for s in submitted if s.state in ("confirmed", "corrected"))
    completion_label = (
        "No sessions" if expected_classes == 0 else f"{confirmed_classes}/{expected_classes}"
    )

    return PrincipalOverviewResponse(
        date=target_date,
        is_school_day=is_school_day,
        expected_classes=expected_classes,
        confirmed_classes=confirmed_classes,
        completion_label=completion_label,
        unsubmitted_classes=unsubmitted,
        submitted_registers=submitted,
        pending_corrections=pending_corrections,
    )


async def _require_report_export_permission(
    session: AsyncSession, tenant: TenantContext
) -> None:
    if not (
        await has_permission(session, tenant, "records.export")
        or await has_permission(session, tenant, "attendance.correct")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: records.export"
        )


@router.get(
    "/sections/{section_id}/reports/monthly",
    response_model=MonthlyAttendanceReportResponse,
    operation_id="getMonthlyAttendanceReport",
)
async def get_monthly_attendance_report(
    section_id: uuid.UUID,
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    min_absences: int = Query(default=3, ge=1, le=31),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> MonthlyAttendanceReportResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "records.export")
        or await has_permission(session, tenant, "attendance.correct")
        or await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.submit")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    report = await build_monthly_register_report(
        session, tenant.school_id, section_id, month, min_absences=min_absences
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")

    return MonthlyAttendanceReportResponse(
        school_name=report.school_name,
        document_header=report.document_header,
        section_id=report.section_id,
        section_name=report.section_name,
        month=report.month,
        expected_school_days=report.expected_school_days,
        confirmed_sessions=report.confirmed_sessions,
        missing_register_days=report.missing_register_days,
        no_sessions=report.no_sessions,
        totals=report.totals,
        pupils=[
            MonthlyPupilReportRow(
                student_id=p.student_id,
                enrolment_id=p.enrolment_id,
                admission_no=p.admission_no,
                full_name=p.full_name,
                roll_no=p.roll_no,
                present=p.present,
                absent=p.absent,
                late=p.late,
                leave=p.leave,
                half_day=p.half_day,
                sessions_marked=p.sessions_marked,
                attendance_percentage=p.attendance_percentage,
                display_rate=p.display_rate,
                repeated_absence=p.repeated_absence,
            )
            for p in report.pupils
        ],
    )


@router.get(
    "/sections/{section_id}/reports/monthly.csv",
    response_class=PlainTextResponse,
    operation_id="downloadMonthlyAttendanceCsv",
)
async def download_monthly_attendance_csv(
    section_id: uuid.UUID,
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    min_absences: int = Query(default=3, ge=1, le=31),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PlainTextResponse:
    session, tenant = tenant_db
    await _require_report_export_permission(session, tenant)

    report = await build_monthly_register_report(
        session, tenant.school_id, section_id, month, min_absences=min_absences
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="attendance.report_exported",
        target_type="section",
        target_id=str(section_id),
        metadata={"month": month, "format": "csv"},
    )
    return PlainTextResponse(
        content=render_monthly_csv(report),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="attendance-{section_id}-{month}.csv"'
        },
    )


@router.get(
    "/sections/{section_id}/reports/monthly.pdf",
    operation_id="downloadMonthlyAttendancePdf",
)
async def download_monthly_attendance_pdf(
    section_id: uuid.UUID,
    month: str = Query(..., pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    min_absences: int = Query(default=3, ge=1, le=31),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FastAPIResponse:
    session, tenant = tenant_db
    await _require_report_export_permission(session, tenant)

    report = await build_monthly_register_report(
        session, tenant.school_id, section_id, month, min_absences=min_absences
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="attendance.report_exported",
        target_type="section",
        target_id=str(section_id),
        metadata={"month": month, "format": "pdf"},
    )
    pdf_bytes = render_monthly_pdf(report)
    return FastAPIResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="attendance-{section_id}-{month}.pdf"'
        },
    )


@router.post(
    "/devices/enroll",
    response_model=DeviceEnrollmentSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="enrollAttendanceDevice",
)
async def enroll_attendance_device(
    body: DeviceEnrollRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
) -> DeviceEnrollmentSummary:
    session, tenant = tenant_db
    existing = await session.scalar(
        select(DeviceEnrollment).where(
            DeviceEnrollment.school_id == tenant.school_id,
            DeviceEnrollment.user_id == tenant.user_id,
            DeviceEnrollment.device_key == body.device_key.strip(),
        )
    )
    now = datetime.now(timezone.utc)
    if existing is None:
        device = DeviceEnrollment(
            school_id=tenant.school_id,
            user_id=tenant.user_id,
            device_key=body.device_key.strip(),
            device_label=body.device_label.strip(),
            is_shared_device=body.is_shared_device,
            status="approved",
            approved_at=now,
        )
        session.add(device)
    else:
        device = existing
        device.device_label = body.device_label.strip()
        device.is_shared_device = body.is_shared_device
        device.status = "approved"
        device.approved_at = now
        device.revoked_at = None

    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="device.enrolled",
        target_type="device_enrollment",
        target_id=str(device.id),
        metadata={"is_shared_device": device.is_shared_device},
    )
    return DeviceEnrollmentSummary(
        id=device.id,
        school_id=device.school_id,
        user_id=device.user_id,
        device_key=device.device_key,
        device_label=device.device_label,
        is_shared_device=device.is_shared_device,
        status=device.status,
        offline_allowed=device.status == "approved" and not device.is_shared_device,
        approved_at=device.approved_at,
        revoked_at=device.revoked_at,
    )


@router.get(
    "/devices/current",
    response_model=DeviceEnrollmentSummary | None,
    operation_id="getCurrentAttendanceDevice",
)
async def get_current_attendance_device(
    device_key: str = Query(..., min_length=6, max_length=128),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> DeviceEnrollmentSummary | None:
    session, tenant = tenant_db
    device = await session.scalar(
        select(DeviceEnrollment).where(
            DeviceEnrollment.school_id == tenant.school_id,
            DeviceEnrollment.user_id == tenant.user_id,
            DeviceEnrollment.device_key == device_key.strip(),
        )
    )
    if device is None:
        return None
    return DeviceEnrollmentSummary(
        id=device.id,
        school_id=device.school_id,
        user_id=device.user_id,
        device_key=device.device_key,
        device_label=device.device_label,
        is_shared_device=device.is_shared_device,
        status=device.status,
        offline_allowed=device.status == "approved" and not device.is_shared_device,
        approved_at=device.approved_at,
        revoked_at=device.revoked_at,
    )
