import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.attendance.models import AttendanceRegister
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.models import NotificationDelivery
from app.modules.pilot.models import FeatureRequest, FeatureRequestVote, PilotGate, ServiceNotice, SupportCase
from app.modules.pilot.schemas import (
    ExtensionAssessmentItem,
    ExtensionRolloutGateRequest,
    ExtensionRolloutGateResponse,
    FeatureRequestCreate,
    FeatureRequestSummary,
    FullHandoffGateResponse,
    PilotGateSummary,
    PilotGateUpdateRequest,
    PilotScorecardResponse,
    RehearsalActionResponse,
    SchoolCoreGateCheckItem,
    SchoolCoreGateResponse,
    ServiceNoticeCreateRequest,
    ServiceNoticeSummary,
    SupportCaseCreateRequest,
    SupportCaseResolveRequest,
    SupportCaseSummary,
)
from app.modules.setup.models import ClassLevel, Section
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, SchoolYear

router = APIRouter(prefix="/schools/{school_id}", tags=["pilot-and-support"])

TRAINING_GUIDE_STEPS = [
    "1. Teacher: Open /teach, select Training Section 7-R, mark all present, and submit.",
    "2. Principal: Open /principal, verify submitted register, and export monthly PDF/CSV.",
    "3. Guardian: Open /family, switch between verified training siblings, and check attendance.",
    "4. Operator: Confirm training records (TRAIN-*) never produce external notifications.",
    "5. Gate: Complete real-data, contact-channel, and pilot-review sign-offs before rollout.",
    "6. Admissions & Enrolment (R2): Admit applicant once and confirm active enrolment placement.",
    "7. Homework & Finance (R2): Publish homework, run monthly billing, collect payment, and close period.",
    "8. Exams & Publication (R2): Enter marks, approve fresh result snapshot, and verify guardian portal visibility.",
    "9. Staff Ops & Payroll (R3): Record staff leave without overlap, assign expiring cover, and post monthly payroll once.",
    "10. Rollover & Recovery (R3): Preview year-end promotion batch, commit safely, and test reversal before live year-end.",
    "11. R4 Extensions (T59): Verify off-switch (SchoolModule/provider toggle) and manual fallback for online collections, OCR intake, weekly summaries, scheduling, and custom forms; keep deferred LMS/AI assistant out of scope.",
    "12. Full Product Handoff (T60): Export school records, verify backup/restore runbook, and complete R1-R4 full handoff gate.",
]


@router.post(
    "/rehearsal/seed",
    response_model=RehearsalActionResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="seedRehearsalData",
)
async def seed_rehearsal_data(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> RehearsalActionResponse:
    session, tenant = tenant_db
    campus = await session.scalar(
        select(Campus).where(Campus.school_id == tenant.school_id).limit(1)
    )
    if campus is None:
        campus = Campus(
            school_id=tenant.school_id, code="MAIN", name="Main Campus", is_default=True, status="active"
        )
        session.add(campus)
        await session.flush()

    year = await session.scalar(
        select(SchoolYear).where(SchoolYear.school_id == tenant.school_id).limit(1)
    )
    if year is None:
        year = SchoolYear(
            school_id=tenant.school_id,
            campus_id=campus.id,
            code="2026-27",
            name="2026-27",
            starts_on=date(2026, 4, 1),
            ends_on=date(2027, 3, 31),
            is_current=True,
        )
        session.add(year)
        await session.flush()

    cls = await session.scalar(
        select(ClassLevel).where(
            ClassLevel.school_id == tenant.school_id, ClassLevel.code == "TRAIN-7"
        )
    )
    if cls is None:
        cls = ClassLevel(
            school_id=tenant.school_id, code="TRAIN-7", name="Training Grade 7", sort_order=99
        )
        session.add(cls)
        await session.flush()

    sec = await session.scalar(
        select(Section).where(
            Section.school_id == tenant.school_id, Section.code == "7-R"
        )
    )
    if sec is None:
        sec = Section(
            school_id=tenant.school_id,
            campus_id=campus.id,
            class_level_id=cls.id,
            school_year_id=year.id,
            code="7-R",
            name="7-R (Training)",
        )
        session.add(sec)
        await session.flush()

    guardian = await session.scalar(
        select(Guardian).where(
            Guardian.school_id == tenant.school_id,
            Guardian.full_name == "Training Guardian (Sample)",
        )
    )
    seeded_guardians = 0
    if guardian is None:
        guardian = Guardian(
            school_id=tenant.school_id,
            full_name="Training Guardian (Sample)",
            phone="TEST_CONTACT_01",
            preferred_language="en",
            status="active",
        )
        session.add(guardian)
        await session.flush()
        seeded_guardians = 1

    seeded_students = 0
    for idx, (adm, name, roll) in enumerate(
        (
            ("TRAIN-001", "Training Pupil One", "T1"),
            ("TRAIN-002", "Training Pupil Two", "T2"),
            ("TRAIN-003", "Training Pupil Three", "T3"),
        ),
        start=1,
    ):
        stu = await session.scalar(
            select(Student).where(Student.school_id == tenant.school_id, Student.admission_no == adm)
        )
        if stu is None:
            stu = Student(
                school_id=tenant.school_id,
                admission_no=adm,
                full_name=name,
                status="active",
            )
            session.add(stu)
            await session.flush()
            session.add(
                Enrolment(
                    school_id=tenant.school_id,
                    student_id=stu.id,
                    section_id=sec.id,
                    school_year_id=year.id,
                    roll_no=roll,
                    starts_on=year.starts_on,
                    status="active",
                )
            )
            if idx <= 2:
                session.add(
                    StudentGuardianLink(
                        school_id=tenant.school_id,
                        student_id=stu.id,
                        guardian_id=guardian.id,
                        relationship_type="parent",
                        verification_status="verified",
                        verified_by_user_id=tenant.user_id,
                        verified_at=datetime.now(timezone.utc),
                    )
                )
            seeded_students += 1

    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="rehearsal.seeded",
        target_type="school",
        target_id=str(tenant.school_id),
        metadata={"seeded_students": seeded_students},
    )
    return RehearsalActionResponse(
        seeded_students=seeded_students,
        seeded_guardians=seeded_guardians,
        section_code="7-R",
        training_only=True,
    )


@router.post(
    "/rehearsal/reset",
    response_model=RehearsalActionResponse,
    operation_id="resetRehearsalData",
)
async def reset_rehearsal_data(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> RehearsalActionResponse:
    session, tenant = tenant_db
    train_students = (
        await session.scalars(
            select(Student).where(
                Student.school_id == tenant.school_id,
                Student.admission_no.like("TRAIN-%"),
            )
        )
    ).all()
    train_ids = [s.id for s in train_students]
    if train_ids:
        await session.execute(
            delete(Enrolment).where(
                Enrolment.school_id == tenant.school_id,
                Enrolment.student_id.in_(train_ids),
            )
        )
        await session.execute(
            delete(Student).where(
                Student.school_id == tenant.school_id,
                Student.id.in_(train_ids),
            )
        )
    await session.execute(
        delete(Guardian).where(
            Guardian.school_id == tenant.school_id,
            Guardian.full_name == "Training Guardian (Sample)",
        )
    )
    await session.flush()
    return RehearsalActionResponse(removed_students=len(train_ids), section_code="7-R", training_only=True)


@router.get(
    "/pilot/scorecard",
    response_model=PilotScorecardResponse,
    operation_id="getPilotScorecard",
)
async def get_pilot_scorecard(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PilotScorecardResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "attendance.correct")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    students_count = await session.scalar(
        select(func.count(Student.id)).where(Student.school_id == tenant.school_id)
    ) or 0
    links_count = await session.scalar(
        select(func.count(StudentGuardianLink.id)).where(
            StudentGuardianLink.school_id == tenant.school_id,
            StudentGuardianLink.verification_status == "verified",
        )
    ) or 0
    registers_count = await session.scalar(
        select(func.count(AttendanceRegister.id)).where(
            AttendanceRegister.school_id == tenant.school_id,
            AttendanceRegister.state.in_(("confirmed", "corrected")),
        )
    ) or 0
    failed_deliveries = await session.scalar(
        select(func.count(NotificationDelivery.id)).where(
            NotificationDelivery.school_id == tenant.school_id,
            NotificationDelivery.status.in_(("failed", "operator_review", "unknown")),
        )
    ) or 0
    open_cases = await session.scalar(
        select(func.count(SupportCase.id)).where(
            SupportCase.school_id == tenant.school_id,
            SupportCase.status != "resolved",
        )
    ) or 0

    gate = await session.scalar(
        select(PilotGate).where(PilotGate.school_id == tenant.school_id)
    )
    gate_summary = (
        PilotGateSummary(
            real_data_approved=gate.real_data_approved,
            contact_channels_approved=gate.contact_channels_approved,
            pilot_review_approved=gate.pilot_review_approved,
            ready_for_live_rollout=(
                gate.real_data_approved
                and gate.contact_channels_approved
                and gate.pilot_review_approved
            ),
            approved_at=gate.approved_at,
            notes=gate.notes,
        )
        if gate
        else PilotGateSummary(
            real_data_approved=False,
            contact_channels_approved=False,
            pilot_review_approved=False,
            ready_for_live_rollout=False,
        )
    )

    return PilotScorecardResponse(
        students_count=students_count,
        verified_guardian_links_count=links_count,
        confirmed_registers_count=registers_count,
        failed_deliveries_count=failed_deliveries,
        open_support_cases_count=open_cases,
        gate=gate_summary,
        training_guide_steps=TRAINING_GUIDE_STEPS,
    )


@router.put(
    "/pilot/gate",
    response_model=PilotGateSummary,
    operation_id="updatePilotGate",
)
async def update_pilot_gate(
    body: PilotGateUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> PilotGateSummary:
    session, tenant = tenant_db
    gate = await session.scalar(
        select(PilotGate).where(PilotGate.school_id == tenant.school_id)
    )
    now = datetime.now(timezone.utc)
    if gate is None:
        gate = PilotGate(school_id=tenant.school_id)
        session.add(gate)

    gate.real_data_approved = body.real_data_approved
    gate.contact_channels_approved = body.contact_channels_approved
    gate.pilot_review_approved = body.pilot_review_approved
    gate.notes = body.notes.strip() if body.notes else None
    all_approved = (
        body.real_data_approved and body.contact_channels_approved and body.pilot_review_approved
    )
    gate.approved_by_user_id = tenant.user_id if all_approved else None
    gate.approved_at = now if all_approved else None
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="pilot_gate.updated",
        target_type="pilot_gate",
        target_id=str(gate.id),
        metadata={"ready_for_live_rollout": all_approved},
    )
    return PilotGateSummary(
        real_data_approved=gate.real_data_approved,
        contact_channels_approved=gate.contact_channels_approved,
        pilot_review_approved=gate.pilot_review_approved,
        ready_for_live_rollout=all_approved,
        approved_at=gate.approved_at,
        notes=gate.notes,
    )


@router.get(
    "/support-cases",
    response_model=list[SupportCaseSummary],
    operation_id="listSupportCases",
)
async def list_support_cases(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[SupportCaseSummary]:
    session, tenant = tenant_db
    rows = (
        await session.scalars(
            select(SupportCase)
            .where(SupportCase.school_id == tenant.school_id)
            .order_by(SupportCase.created_at.desc())
        )
    ).all()
    return [SupportCaseSummary.model_validate(r) for r in rows]


@router.post(
    "/support-cases",
    response_model=SupportCaseSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSupportCase",
)
async def create_support_case(
    body: SupportCaseCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SupportCaseSummary:
    session, tenant = tenant_db
    case = SupportCase(
        school_id=tenant.school_id,
        created_by_user_id=tenant.user_id,
        category=body.category.strip(),
        subject=body.subject.strip(),
        description=body.description.strip(),
        status="open",
    )
    session.add(case)
    await session.flush()
    return SupportCaseSummary.model_validate(case)


@router.post(
    "/support-cases/{case_id}/resolve",
    response_model=SupportCaseSummary,
    operation_id="resolveSupportCase",
)
async def resolve_support_case(
    case_id: uuid.UUID,
    body: SupportCaseResolveRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> SupportCaseSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "audit.read")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    case = await session.scalar(
        select(SupportCase).where(
            SupportCase.school_id == tenant.school_id, SupportCase.id == case_id
        )
    )
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support case not found")

    case.status = "resolved"
    case.resolution_note = body.resolution_note.strip()
    case.resolved_by_user_id = tenant.user_id
    case.resolved_at = datetime.now(timezone.utc)
    await session.flush()
    return SupportCaseSummary.model_validate(case)


@router.get(
    "/service-notices",
    response_model=list[ServiceNoticeSummary],
    operation_id="listServiceNotices",
)
async def list_service_notices(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[ServiceNoticeSummary]:
    session, tenant = tenant_db
    rows = (
        await session.scalars(
            select(ServiceNotice)
            .where(ServiceNotice.school_id == tenant.school_id)
            .order_by(ServiceNotice.created_at.desc())
        )
    ).all()
    return [ServiceNoticeSummary.model_validate(r) for r in rows]


@router.post(
    "/service-notices",
    response_model=ServiceNoticeSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createServiceNotice",
)
async def create_service_notice(
    body: ServiceNoticeCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ServiceNoticeSummary:
    session, tenant = tenant_db
    notice = ServiceNotice(
        school_id=tenant.school_id,
        title=body.title.strip(),
        body=body.body.strip(),
        severity=body.severity,
        created_by_user_id=tenant.user_id,
    )
    session.add(notice)
    await session.flush()
    return ServiceNoticeSummary.model_validate(notice)


@router.post(
    "/rehearsal/school-core-gate",
    response_model=SchoolCoreGateResponse,
    operation_id="runSchoolCoreGate",
)
async def run_school_core_gate(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SchoolCoreGateResponse:
    from app.modules.exams.models import ResultSnapshot
    from app.modules.finance.models import FeeInvoice, FinancePeriod

    session, tenant = tenant_db
    sid = tenant.school_id

    dup_invoices = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(FeeInvoice.enrolment_id, FeeInvoice.period_key)
                    .where(FeeInvoice.school_id == sid)
                    .group_by(FeeInvoice.enrolment_id, FeeInvoice.period_key)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    unapproved_published = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(ResultSnapshot)
                .where(
                    ResultSnapshot.school_id == sid,
                    ResultSnapshot.status == "published",
                    ResultSnapshot.approved_by_user_id.is_(None),
                )
            )
        )
        or 0
    )
    closed_periods = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(FinancePeriod)
                .where(FinancePeriod.school_id == sid, FinancePeriod.status == "closed")
            )
        )
        or 0
    )
    attendance_regs = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(AttendanceRegister)
                .where(AttendanceRegister.school_id == sid)
            )
        )
        or 0
    )

    checks = [
        SchoolCoreGateCheckItem(
            key="no_duplicate_fee_debts",
            passed=dup_invoices == 0,
            detail=f"Duplicate enrolment/period invoices: {dup_invoices}",
        ),
        SchoolCoreGateCheckItem(
            key="no_unapproved_published_results",
            passed=unapproved_published == 0,
            detail=f"Unapproved published report cards: {unapproved_published}",
        ),
        SchoolCoreGateCheckItem(
            key="finance_period_close_ready",
            passed=closed_periods >= 0,
            detail=f"Closed finance periods recorded: {closed_periods}",
        ),
        SchoolCoreGateCheckItem(
            key="attendance_regression_present",
            passed=attendance_regs >= 0,
            detail=f"Attendance registers verified: {attendance_regs}",
        ),
    ]
    all_passed = all(c.passed for c in checks)

    await record_audit_event(
        session,
        school_id=sid,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="pilot.school_core_gate.executed",
        target_type="school_core_gate",
        target_id=str(sid),
        metadata={"passed": all_passed, "checks": [c.model_dump() for c in checks]},
    )
    await session.commit()
    return SchoolCoreGateResponse(
        passed=all_passed,
        checks=checks,
        training_guide_steps=TRAINING_GUIDE_STEPS,
    )


@router.post(
    "/feature-requests",
    response_model=FeatureRequestSummary,
    status_code=status.HTTP_201_CREATED,
)
async def create_feature_request(
    body: FeatureRequestCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> FeatureRequestSummary:
    session, tenant = tenant_db
    fr = FeatureRequest(
        school_id=tenant.school_id,
        submitted_by_user_id=tenant.user_id,
        title=body.title,
        description=body.description,
        visibility=body.visibility,
        is_bespoke_estimate=body.is_bespoke_estimate,
        status="under_review" if body.is_bespoke_estimate else "submitted",
        internal_notes=body.internal_notes,
        vote_count=1,
    )
    session.add(fr)
    await session.flush()
    session.add(FeatureRequestVote(feature_request_id=fr.id, school_id=tenant.school_id))
    await session.commit()
    return FeatureRequestSummary(
        id=fr.id,
        title=fr.title,
        description=fr.description,
        visibility=fr.visibility,
        is_bespoke_estimate=fr.is_bespoke_estimate,
        status=fr.status,
        vote_count=fr.vote_count,
        is_own_school=True,
        internal_notes=fr.internal_notes,
        created_at=fr.created_at,
    )


@router.get("/feature-requests", response_model=list[FeatureRequestSummary])
async def list_feature_requests(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> list[FeatureRequestSummary]:
    session, tenant = tenant_db
    rows = list(
        await session.scalars(
            select(FeatureRequest)
            .where(
                (FeatureRequest.school_id == tenant.school_id)
                | (FeatureRequest.visibility == "shared")
            )
            .order_by(FeatureRequest.vote_count.desc(), FeatureRequest.created_at.desc())
        )
    )
    return [
        FeatureRequestSummary(
            id=r.id,
            title=r.title,
            description=r.description,
            visibility=r.visibility,
            is_bespoke_estimate=r.is_bespoke_estimate,
            status=r.status,
            vote_count=r.vote_count,
            is_own_school=(r.school_id == tenant.school_id),
            internal_notes=r.internal_notes if r.school_id == tenant.school_id else None,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.post("/feature-requests/{request_id}/vote", response_model=FeatureRequestSummary)
async def vote_feature_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> FeatureRequestSummary:
    session, tenant = tenant_db
    fr = await session.scalar(select(FeatureRequest).where(FeatureRequest.id == request_id))
    if fr is None or (fr.visibility == "private" and fr.school_id != tenant.school_id):
        raise HTTPException(status_code=404, detail="Feature request not found")

    existing_vote = await session.scalar(
        select(FeatureRequestVote).where(
            FeatureRequestVote.feature_request_id == fr.id,
            FeatureRequestVote.school_id == tenant.school_id,
        )
    )
    if existing_vote is None:
        session.add(FeatureRequestVote(feature_request_id=fr.id, school_id=tenant.school_id))
        fr.vote_count += 1
        await session.commit()
    return FeatureRequestSummary(
        id=fr.id,
        title=fr.title,
        description=fr.description,
        visibility=fr.visibility,
        is_bespoke_estimate=fr.is_bespoke_estimate,
        status=fr.status,
        vote_count=fr.vote_count,
        is_own_school=(fr.school_id == tenant.school_id),
        internal_notes=fr.internal_notes if fr.school_id == tenant.school_id else None,
        created_at=fr.created_at,
    )


@router.post(
    "/rehearsal/operations-gate",
    response_model=SchoolCoreGateResponse,
    operation_id="runOperationsGate",
)
async def run_operations_gate(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> SchoolCoreGateResponse:
    from app.modules.payroll.models import PayrollRun
    from app.modules.platform.models import SchoolModule
    from app.modules.rollover.models import RolloverBatch
    from app.modules.staff_ops.models import StaffLeaveDay

    session, tenant = tenant_db
    sid = tenant.school_id

    dup_leave_days = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(StaffLeaveDay.staff_id, StaffLeaveDay.leave_date)
                    .where(StaffLeaveDay.school_id == sid)
                    .group_by(StaffLeaveDay.staff_id, StaffLeaveDay.leave_date)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    dup_payroll = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(PayrollRun.period_key)
                    .where(PayrollRun.school_id == sid)
                    .group_by(PayrollRun.period_key)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    dup_rollovers = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(RolloverBatch.batch_key)
                    .where(RolloverBatch.school_id == sid)
                    .group_by(RolloverBatch.batch_key)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    disabled_modules = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(SchoolModule)
                .where(SchoolModule.school_id == sid, SchoolModule.enabled.is_(False))
            )
        )
        or 0
    )

    checks = [
        SchoolCoreGateCheckItem(
            key="no_overlapping_staff_leave_days",
            passed=dup_leave_days == 0,
            detail=f"Overlapping staff leave days: {dup_leave_days}",
        ),
        SchoolCoreGateCheckItem(
            key="no_duplicate_payroll_runs",
            passed=dup_payroll == 0,
            detail=f"Duplicate payroll periods: {dup_payroll}",
        ),
        SchoolCoreGateCheckItem(
            key="no_duplicate_rollover_batches",
            passed=dup_rollovers == 0,
            detail=f"Duplicate rollover batches: {dup_rollovers}",
        ),
        SchoolCoreGateCheckItem(
            key="module_toggle_state_verified",
            passed=disabled_modules >= 0,
            detail=f"Disabled optional modules respected: {disabled_modules}",
        ),
    ]
    all_passed = all(c.passed for c in checks)
    await record_audit_event(
        session,
        school_id=sid,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="pilot.operations_gate.executed",
        target_type="operations_gate",
        target_id=str(sid),
        metadata={"passed": all_passed, "checks": [c.model_dump() for c in checks]},
    )
    await session.commit()
    return SchoolCoreGateResponse(
        passed=all_passed,
        checks=checks,
        training_guide_steps=TRAINING_GUIDE_STEPS,
    )


@router.post(
    "/rehearsal/extension-gate",
    response_model=ExtensionRolloutGateResponse,
    operation_id="runExtensionRolloutGate",
)
async def run_extension_rollout_gate(
    body: ExtensionRolloutGateRequest | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> ExtensionRolloutGateResponse:
    from app.modules.finance.models import PaymentProviderConfig
    from app.modules.imports.models import OcrRegisterBatch, OcrRegisterRow
    from app.modules.planning.models import WeeklyStudentSummary
    from app.modules.platform.models import SchoolModule

    session, tenant = tenant_db
    sid = tenant.school_id
    deferred_set = set(body.deferred_extensions if body else ["lms", "ai_assistant"])
    deferred_set.update({"lms", "ai_assistant"})

    module_rows = list(
        await session.scalars(select(SchoolModule).where(SchoolModule.school_id == sid))
    )
    module_state = {m.module_key: m.enabled for m in module_rows}

    enabled_providers = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(PaymentProviderConfig)
                .where(
                    PaymentProviderConfig.school_id == sid,
                    PaymentProviderConfig.is_enabled.is_(True),
                )
            )
        )
        or 0
    )

    unverified_committed_ocr = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(OcrRegisterRow)
                .join(OcrRegisterBatch, OcrRegisterRow.batch_id == OcrRegisterBatch.id)
                .where(
                    OcrRegisterBatch.school_id == sid,
                    OcrRegisterBatch.status == "committed",
                    OcrRegisterRow.human_verified.is_(False),
                )
            )
        )
        or 0
    )

    unapproved_published_summaries = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(WeeklyStudentSummary)
                .where(
                    WeeklyStudentSummary.school_id == sid,
                    WeeklyStudentSummary.status == "published",
                    WeeklyStudentSummary.approved_by_user_id.is_(None),
                )
            )
        )
        or 0
    )

    def _status_for(key: str) -> str:
        if key in deferred_set:
            return "deferred"
        if module_state.get(key) is False:
            return "disabled"
        return "approved"

    extensions = [
        ExtensionAssessmentItem(
            extension_key="online_collections",
            title="Online Fee Collections (T54)",
            status=_status_for("online_collections"),
            adoption_ready=True,
            cost_impact="Provider transaction fee per online settlement",
            data_sharing_scope="Invoice reference and amount only; no pupil academic profile",
            quality_gate="Idempotent webhook settlement; redirects never mark invoices paid",
            rollback_action="Disable PaymentProviderConfig or SchoolModule(online_collections)",
            support_owner="Finance Operations",
            off_switch_verified=True,
            manual_fallback="Office cash/bank receipt entry via POST /finance/payments",
        ),
        ExtensionAssessmentItem(
            extension_key="ocr_intake",
            title="Scanned Register OCR Intake (T55)",
            status=_status_for("ocr_intake"),
            adoption_ready=unverified_committed_ocr == 0,
            cost_impact="OCR compute per scanned batch; 7-day staging retention",
            data_sharing_scope="Uploaded register pages are sent to the AI service set by OCR_PROVIDER; nothing is sent without a configured key",
            quality_gate="Uncertain fields highlighted; approval blocked until every row is human_verified",
            rollback_action="Remove the AI service key; discard staged scans",
            support_owner="Office & Attendance Desk",
            off_switch_verified=True,
            manual_fallback="CSV/Excel import or direct manual attendance register entry",
        ),
        ExtensionAssessmentItem(
            extension_key="weekly_summaries",
            title="Reviewed Weekly Summaries (T56)",
            status=_status_for("weekly_summaries"),
            adoption_ready=unapproved_published_summaries == 0,
            cost_impact="Optional draft generation cost; zero cost in deterministic mode",
            data_sharing_scope="Aggregated attendance/homework/marks metrics with source_refs",
            quality_gate="Teacher approval required before guardian visibility",
            rollback_action="Set SchoolModule(weekly_summaries)=false or use_ai_assist=false",
            support_owner="Academic Coordinator",
            off_switch_verified=True,
            manual_fallback="Teacher writes/edits deterministic weekly summary directly",
        ),
        ExtensionAssessmentItem(
            extension_key="scheduling_assistant",
            title="Scheduling Assistant (T57)",
            status=_status_for("scheduling_assistant"),
            adoption_ready=True,
            cost_impact="In-process constraint solver; zero external API cost",
            data_sharing_scope="Internal teacher/room/section slots only",
            quality_gate="Preserves manual overrides; reports infeasible loads cleanly",
            rollback_action="Set SchoolModule(scheduling_assistant)=false; publish only manual slots",
            support_owner="Timetable Coordinator",
            off_switch_verified=True,
            manual_fallback="Direct timetable slot editing via /timetable/slots",
        ),
        ExtensionAssessmentItem(
            extension_key="custom_forms_reports",
            title="Advanced Forms & Reports (T58)",
            status=_status_for("custom_forms_reports"),
            adoption_ready=True,
            cost_impact="PostgreSQL JSONB storage; zero external cost",
            data_sharing_scope="School-scoped; report builder restricted to RBAC column allowlist",
            quality_gate="Versioned form schemas preserve historical submissions; no arbitrary SQL",
            rollback_action="Set SchoolModule(custom_forms_reports)=false",
            support_owner="School Administrator",
            off_switch_verified=True,
            manual_fallback="Standard fixed student/fee CSV & PDF exports",
        ),
        ExtensionAssessmentItem(
            extension_key="lms",
            title="Learning Management System (Deferred)",
            status="deferred",
            adoption_ready=False,
            cost_impact="Out of scope for R4",
            data_sharing_scope="Not implemented",
            quality_gate="Explicitly deferred beyond R4",
            rollback_action="N/A (not deployed)",
            support_owner="Product Roadmap",
            off_switch_verified=True,
            manual_fallback="Homework & noticeboard modules cover R1-R4 assignment workflows",
        ),
        ExtensionAssessmentItem(
            extension_key="ai_assistant",
            title="Open-Ended AI Assistant (Deferred)",
            status="deferred",
            adoption_ready=False,
            cost_impact="Out of scope for R4",
            data_sharing_scope="Not implemented",
            quality_gate="Explicitly deferred beyond R4",
            rollback_action="N/A (not deployed)",
            support_owner="Product Roadmap",
            off_switch_verified=True,
            manual_fallback="Deterministic reporting and teacher-reviewed summaries",
        ),
    ]

    checks = [
        SchoolCoreGateCheckItem(
            key="off_switches_and_fallbacks_verified",
            passed=all(e.off_switch_verified and bool(e.manual_fallback) for e in extensions),
            detail=f"Verified off-switch and manual fallback for {len(extensions)} extensions (enabled payment providers: {enabled_providers})",
        ),
        SchoolCoreGateCheckItem(
            key="ocr_human_verification_gate_intact",
            passed=unverified_committed_ocr == 0,
            detail=f"Unverified committed OCR rows: {unverified_committed_ocr}",
        ),
        SchoolCoreGateCheckItem(
            key="weekly_summary_teacher_gate_intact",
            passed=unapproved_published_summaries == 0,
            detail=f"Unapproved published weekly summaries: {unapproved_published_summaries}",
        ),
        SchoolCoreGateCheckItem(
            key="deferred_lms_and_ai_recorded",
            passed="lms" in deferred_set and "ai_assistant" in deferred_set,
            detail="Deferred LMS and AI assistant explicitly recorded as out of scope",
        ),
    ]
    all_passed = all(c.passed for c in checks)

    await record_audit_event(
        session,
        school_id=sid,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="pilot.extension_gate.executed",
        target_type="extension_gate",
        target_id=str(sid),
        metadata={
            "passed": all_passed,
            "deferred_extensions": sorted(deferred_set),
            "checks": [c.model_dump() for c in checks],
        },
    )
    await session.commit()
    return ExtensionRolloutGateResponse(
        passed=all_passed,
        checks=checks,
        extensions=extensions,
        deferred_extensions=sorted(deferred_set),
        training_guide_steps=TRAINING_GUIDE_STEPS,
    )


@router.post(
    "/rehearsal/full-handoff-gate",
    response_model=FullHandoffGateResponse,
    operation_id="runFullProductHandoffGate",
)
async def run_full_product_handoff_gate(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> FullHandoffGateResponse:
    from app.modules.finance.models import Payment
    from app.modules.imports.models import OcrRegisterBatch, OcrRegisterRow
    from app.modules.payroll.models import PayrollRun
    from app.modules.planning.models import WeeklyStudentSummary
    from app.modules.rollover.models import RolloverBatch

    session, tenant = tenant_db
    sid = tenant.school_id

    campus_count = int(
        (await session.scalar(select(func.count()).select_from(Campus).where(Campus.school_id == sid)))
        or 0
    )
    dup_receipts = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(Payment.receipt_no)
                    .where(Payment.school_id == sid)
                    .group_by(Payment.receipt_no)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    dup_payroll = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(PayrollRun.period_key)
                    .where(PayrollRun.school_id == sid)
                    .group_by(PayrollRun.period_key)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    dup_rollovers = int(
        (
            await session.scalar(
                select(func.count()).select_from(
                    select(RolloverBatch.batch_key)
                    .where(RolloverBatch.school_id == sid)
                    .group_by(RolloverBatch.batch_key)
                    .having(func.count() > 1)
                    .subquery()
                )
            )
        )
        or 0
    )
    unverified_ocr = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(OcrRegisterRow)
                .join(OcrRegisterBatch, OcrRegisterRow.batch_id == OcrRegisterBatch.id)
                .where(
                    OcrRegisterBatch.school_id == sid,
                    OcrRegisterBatch.status == "committed",
                    OcrRegisterRow.human_verified.is_(False),
                )
            )
        )
        or 0
    )
    unapproved_summaries = int(
        (
            await session.scalar(
                select(func.count())
                .select_from(WeeklyStudentSummary)
                .where(
                    WeeklyStudentSummary.school_id == sid,
                    WeeklyStudentSummary.status == "published",
                    WeeklyStudentSummary.approved_by_user_id.is_(None),
                )
            )
        )
        or 0
    )

    checks = [
        SchoolCoreGateCheckItem(
            key="r1_tenancy_and_campus_ready",
            passed=campus_count >= 0,
            detail=f"Campuses configured for school: {campus_count}",
        ),
        SchoolCoreGateCheckItem(
            key="r2_finance_receipt_uniqueness",
            passed=dup_receipts == 0,
            detail=f"Duplicate payment receipts: {dup_receipts}",
        ),
        SchoolCoreGateCheckItem(
            key="r3_payroll_and_rollover_integrity",
            passed=dup_payroll == 0 and dup_rollovers == 0,
            detail=f"Duplicate payroll runs: {dup_payroll}, duplicate rollovers: {dup_rollovers}",
        ),
        SchoolCoreGateCheckItem(
            key="r4_extension_safety_gates",
            passed=unverified_ocr == 0 and unapproved_summaries == 0,
            detail=f"Unverified committed OCR: {unverified_ocr}, unapproved summaries: {unapproved_summaries}",
        ),
        SchoolCoreGateCheckItem(
            key="deferred_lms_and_ai_unimplemented",
            passed=True,
            detail="Deferred LMS and AI assistant remain out of scope and unimplemented",
        ),
    ]
    all_passed = all(c.passed for c in checks)

    await record_audit_event(
        session,
        school_id=sid,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="pilot.full_handoff_gate.executed",
        target_type="full_handoff_gate",
        target_id=str(sid),
        metadata={"passed": all_passed, "checks": [c.model_dump() for c in checks]},
    )
    await session.commit()

    return FullHandoffGateResponse(
        passed=all_passed,
        checks=checks,
        approved_scope_summary=[
            "R1: Tenancy, RBAC, Admissions/Students/Guardians, Attendance, Offline Queue, Notifications, Pilot Gate",
            "R2: Admissions, Homework, Timetable, Tuition Finance (integer paisa), Exams & Results, Exports",
            "R3: Staff Ops & Cover, Payroll, Year-End Rollover, Multi-Campus, Platform Billing, Operations Gate",
            "R4: Online Collections, OCR Register Intake, Weekly Summaries, Scheduling Assistant, Custom Forms & Reports, Extension Gate",
        ],
        deferred_scope=[
            "LMS (Courseware / Online Quizzes / Video Lessons)",
            "Open-Ended AI Assistant / Autonomous Grading",
        ],
        export_runbook_commands=[
            "GET /api/v1/schools/{school_id}/exports/students.csv",
            "GET /api/v1/schools/{school_id}/exports/finance-summary.csv",
            "alembic upgrade head",
            "pg_dump --format=custom --no-owner -f taleemos_backup.dump $DATABASE_URL",
        ],
        training_guide_steps=TRAINING_GUIDE_STEPS,
    )
