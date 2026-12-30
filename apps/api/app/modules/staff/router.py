import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import TEACHING_ACCESS, get_actor_permissions_in_scope, has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.setup.models import ClassLevel, Section, Subject
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.staff.schemas import (
    StaffDirectoryItem,
    StaffProfileCreateRequest,
    TeacherDailyClassItem,
    TeacherDailyViewResponse,
    TeachingAssignmentCreateRequest,
    TeachingAssignmentSummary,
)
from app.modules.tenancy.models import Campus, Membership

router = APIRouter(prefix="/schools/{school_id}", tags=["staff"])


@router.get("/staff", response_model=list[StaffDirectoryItem], operation_id="listStaffDirectory")
async def list_staff_directory(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[StaffDirectoryItem]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "staff.read")
        or await has_permission(session, tenant, "staff.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: staff.read")

    rows = (
        await session.scalars(
            select(StaffProfile)
            .where(StaffProfile.school_id == tenant.school_id)
            .order_by(StaffProfile.full_name.asc())
        )
    ).all()
    return [StaffDirectoryItem.model_validate(r) for r in rows]


@router.post(
    "/staff",
    response_model=StaffDirectoryItem,
    status_code=status.HTTP_201_CREATED,
    operation_id="createStaffProfile",
)
async def create_staff_profile(
    body: StaffProfileCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> StaffDirectoryItem:
    session, tenant = tenant_db
    membership = await session.scalar(
        select(Membership).where(
            Membership.school_id == tenant.school_id,
            Membership.id == body.membership_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Membership not found")
    if membership.context_type != "staff":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Staff profile requires a staff membership",
        )

    profile = StaffProfile(
        school_id=tenant.school_id,
        membership_id=body.membership_id,
        campus_id=body.campus_id,
        employee_code=body.employee_code.strip(),
        full_name=body.full_name.strip(),
        designation=body.designation.strip(),
        qualification=body.qualification.strip() if body.qualification else None,
        joined_on=body.joined_on,
        status="active",
    )
    session.add(profile)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate employee code, existing profile for membership, or invalid campus",
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="staff.created",
        target_type="staff_profile",
        target_id=str(profile.id),
        scope_campus_id=profile.campus_id,
        metadata={"employee_code": profile.employee_code, "designation": profile.designation},
    )
    return StaffDirectoryItem.model_validate(profile)


@router.get(
    "/staff/assignments",
    response_model=list[TeachingAssignmentSummary],
    operation_id="listTeachingAssignments",
)
async def list_teaching_assignments(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[TeachingAssignmentSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "staff.read")
        or await has_permission(session, tenant, "staff.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: staff.read")

    rows = (
        await session.scalars(
            select(TeachingAssignment)
            .where(TeachingAssignment.school_id == tenant.school_id)
            .order_by(TeachingAssignment.starts_on.desc(), TeachingAssignment.created_at.desc())
        )
    ).all()
    return [TeachingAssignmentSummary.model_validate(r) for r in rows]


@router.post(
    "/staff/assignments",
    response_model=TeachingAssignmentSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createTeachingAssignment",
)
async def create_teaching_assignment(
    body: TeachingAssignmentCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> TeachingAssignmentSummary:
    session, tenant = tenant_db
    assignment = TeachingAssignment(
        school_id=tenant.school_id,
        staff_profile_id=body.staff_profile_id,
        section_id=body.section_id,
        subject_id=body.subject_id,
        starts_on=body.starts_on,
        ends_on=body.ends_on,
    )
    session.add(assignment)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Invalid staff profile, section, or subject reference for this school",
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="teaching_assignment.created",
        target_type="teaching_assignment",
        target_id=str(assignment.id),
        metadata={
            "staff_profile_id": str(assignment.staff_profile_id),
            "section_id": str(assignment.section_id),
            "subject_id": str(assignment.subject_id) if assignment.subject_id else None,
        },
    )
    return TeachingAssignmentSummary.model_validate(assignment)


@router.post(
    "/staff/assignments/{assignment_id}/revoke",
    response_model=TeachingAssignmentSummary,
    operation_id="revokeTeachingAssignment",
)
async def revoke_teaching_assignment(
    assignment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
) -> TeachingAssignmentSummary:
    session, tenant = tenant_db
    assignment = await session.scalar(
        select(TeachingAssignment).where(
            TeachingAssignment.school_id == tenant.school_id,
            TeachingAssignment.id == assignment_id,
        )
    )
    if assignment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found")

    if assignment.revoked_at is None:
        assignment.revoked_at = datetime.now(timezone.utc)
        await session.flush()
        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="teaching_assignment.revoked",
            target_type="teaching_assignment",
            target_id=str(assignment.id),
            metadata={"staff_profile_id": str(assignment.staff_profile_id)},
        )
    return TeachingAssignmentSummary.model_validate(assignment)


@router.get(
    "/teach/today",
    response_model=TeacherDailyViewResponse,
    operation_id="getTeacherDailyView",
)
async def get_teacher_daily_view(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> TeacherDailyViewResponse:
    session, tenant = tenant_db
    if tenant.context_type != "staff":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Staff context required",
        )

    if not TEACHING_ACCESS.intersection(await get_actor_permissions_in_scope(session, tenant)):
        raise HTTPException(status_code=403, detail="Teaching access required")

    today = date.today()
    profile = await session.scalar(
        select(StaffProfile).where(
            StaffProfile.school_id == tenant.school_id,
            StaffProfile.membership_id == tenant.membership_id,
            StaffProfile.status == "active",
        )
    )
    if profile is None:
        return TeacherDailyViewResponse(school_date=today, staff_profile_id=None, assigned_classes=[])

    rows = (
        await session.execute(
            select(TeachingAssignment, Section, ClassLevel, Campus, Subject)
            .join(Section, Section.id == TeachingAssignment.section_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .join(Campus, Campus.id == Section.campus_id)
            .outerjoin(Subject, Subject.id == TeachingAssignment.subject_id)
            .where(
                TeachingAssignment.school_id == tenant.school_id,
                TeachingAssignment.staff_profile_id == profile.id,
                TeachingAssignment.revoked_at.is_(None),
                TeachingAssignment.starts_on <= today,
            )
            .where((TeachingAssignment.ends_on.is_(None)) | (TeachingAssignment.ends_on >= today))
            .order_by(ClassLevel.sort_order.asc(), Section.code.asc())
        )
    ).all()

    return TeacherDailyViewResponse(
        school_date=today,
        staff_profile_id=profile.id,
        assigned_classes=[
            TeacherDailyClassItem(
                assignment_id=ta.id,
                section_id=sec.id,
                section_code=sec.code,
                section_name=sec.name,
                class_name=cls.name,
                campus_name=campus.name,
                subject_id=subj.id if subj else None,
                subject_code=subj.code if subj else None,
                subject_name=subj.name if subj else None,
                starts_on=ta.starts_on,
                ends_on=ta.ends_on,
            )
            for ta, sec, cls, campus, subj in rows
        ],
    )
