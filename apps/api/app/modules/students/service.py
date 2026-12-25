from datetime import date
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.audit import record_audit_event
from app.core.outbox import enqueue_outbox_event
from app.modules.setup.models import Section
from .models import Student, Enrolment, Movement, school_day
from app.modules.tenancy.models import RoleGrant, RolePermission
from app.core.policy import school_grants
from app.modules.tenancy.models import SchoolYear
from .schemas import StudentCreateRequest, EnrolmentCreateRequest
from app.core.tenancy import TenantContext
from sqlalchemy.ext.asyncio import AsyncSession


async def scoped_sections(session,tenant,*permissions):
    """None denotes school-wide access. Narrow grants follow the current placement."""
    from app.modules.tenancy.models import Membership
    if await session.scalar(school_grants(permissions).where(Membership.id==tenant.membership_id)):
        return None
    today = school_day(tenant.school_id)
    return select(Section.id).join(RoleGrant,RoleGrant.school_id==Section.school_id).join(
        RolePermission,RolePermission.role_id==RoleGrant.role_id).where(
        Section.school_id==tenant.school_id,RoleGrant.membership_id==tenant.membership_id,
        RolePermission.permission_key.in_(permissions),RoleGrant.subject_id.is_(None),
        RoleGrant.starts_on.is_(None)|(RoleGrant.starts_on<=today),
        RoleGrant.ends_on.is_(None)|(RoleGrant.ends_on>=today),
        RoleGrant.campus_id.is_(None)|(RoleGrant.campus_id==Section.campus_id),
        RoleGrant.section_id.is_(None)|(RoleGrant.section_id==Section.id))


def eligible(tenant,scope):
    today=school_day(tenant.school_id)
    return (Enrolment.school_id==tenant.school_id,Enrolment.section_id.in_(scope),
            Enrolment.starts_on<=today,Enrolment.ends_on.is_(None)|(Enrolment.ends_on>=today))


def visible_students(tenant,scope):
    stmt=select(Student).where(Student.school_id==tenant.school_id)
    if scope is not None:
        stmt=stmt.where(Student.id.in_(select(Enrolment.student_id).where(*eligible(tenant,scope))))
    return stmt


async def insert_student(session: AsyncSession, tenant: TenantContext, body: StudentCreateRequest) -> Student:
    student = Student(
        school_id=tenant.school_id,
        admission_no=body.admission_no.strip(),
        full_name=body.full_name.strip(),
        date_of_birth=body.date_of_birth,
        gender=body.gender.strip() if body.gender else None,
        emergency_contact_name=(
            body.emergency_contact_name.strip() if body.emergency_contact_name else None
        ),
        emergency_contact_phone=(
            body.emergency_contact_phone.strip() if body.emergency_contact_phone else None
        ),
        medical_notes=body.medical_notes.strip() if body.medical_notes else None,
        status="active",
    )
    session.add(student)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Admission number already exists in this school",
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="student.created",
        target_type="student",
        target_id=str(student.id),
        metadata={"admission_no": student.admission_no},
    )

    return student


async def insert_enrolment(session: AsyncSession, tenant: TenantContext, body: EnrolmentCreateRequest, *, movement: bool = False) -> Enrolment:
    student = await session.scalar(
        select(Student).where(Student.school_id == tenant.school_id, Student.id == body.student_id).with_for_update()
    )
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    section = await session.scalar(
        select(Section).where(Section.school_id == tenant.school_id, Section.id == body.section_id)
    )
    if section is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Section not found")

    scope = await scoped_sections(session,tenant,"students.manage")
    if scope is not None and not await session.scalar(scope.where(Section.id==section.id)):
        raise HTTPException(403,"Destination outside your grant")
    if not movement:
        last = await session.scalar(select(Movement).where(Movement.school_id==tenant.school_id,
            Movement.student_id==student.id).order_by(Movement.effective_on.desc()).limit(1))
        if last and last.kind in ("withdrawal","graduation"):
            raise HTTPException(409,"Use a dated readmission")
    year = await session.get(SchoolYear,section.school_year_id)
    if not year or not year.starts_on <= body.starts_on <= year.ends_on:
        raise HTTPException(422,"Start date outside destination year")
    existing_active = await session.scalar(
        select(Enrolment.id).where(
            Enrolment.school_id == tenant.school_id,
            Enrolment.student_id == student.id,
            Enrolment.starts_on <= (body.ends_on or date.max),
            Enrolment.status == "active",
            Enrolment.ends_on.is_(None) | (Enrolment.ends_on >= body.starts_on),
        )
    )
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student already has an active placement in this academic year",
        )

    enrolment = Enrolment(
        school_id=tenant.school_id,
        student_id=student.id,
        section_id=section.id,
        school_year_id=section.school_year_id,
        roll_no=body.roll_no.strip(),
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        status="active",
    )
    session.add(enrolment)
    try:
        await session.flush()
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate roll number in section or conflicting active placement",
        )

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="enrolment.created",
        target_type="enrolment",
        target_id=str(enrolment.id),
        metadata={"student_id": str(student.id), "section_id": str(section.id), "roll_no": enrolment.roll_no},
    )
    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="enrolment.created",
        aggregate_type="enrolment",
        aggregate_id=str(enrolment.id),
        payload={"student_id": str(student.id), "section_id": str(section.id)},
    )

    return enrolment
