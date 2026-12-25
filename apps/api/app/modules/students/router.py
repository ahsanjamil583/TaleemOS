import uuid
from datetime import date
from . import history, schemas as s
from app.core.policy import require_school_permission

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from .service import insert_student, insert_enrolment, scoped_sections, visible_students, eligible
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.students.models import Enrolment, Student
from app.modules.students.schemas import (
    EnrolmentCreateRequest,
    EnrolmentSummary,
    StudentCreateRequest,
    StudentDetailResponse,
    StudentSearchResponse,
    StudentSummary,
    StudentUpdateRequest,
)

router = APIRouter(prefix="/schools/{school_id}", tags=["students"])


@router.get("/students", response_model=StudentSearchResponse, operation_id="listStudents")
async def list_students(
    q: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    limit: int = Query(default=25, ge=1, le=100),
    cursor: uuid.UUID | None = Query(default=None),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StudentSearchResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "students.read")
        or await has_permission(session, tenant, "students.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: students.read"
        )

    scope=await scoped_sections(session,tenant,"students.read","students.manage")
    stmt = visible_students(tenant,scope)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(Student.full_name.ilike(pattern), Student.admission_no.ilike(pattern))
        )
    if status_filter:
        stmt = stmt.where(Student.current_status == status_filter)
    if cursor is not None:
        cursor_row = await session.scalar(
            visible_students(tenant,scope).where(Student.id == cursor)
        )
        if cursor_row is not None:
            stmt = stmt.where(
                or_(
                    Student.full_name > cursor_row.full_name,
                    and_(Student.full_name == cursor_row.full_name, Student.id > cursor_row.id),
                )
            )

    rows = (
        await session.scalars(
            stmt.order_by(Student.full_name.asc(), Student.id.asc()).limit(limit + 1)
        )
    ).all()
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = str(page[-1].id) if has_more and page else None

    return StudentSearchResponse(
        items=[StudentSummary.model_validate(r).model_copy(update={"status":r.current_status}) for r in page],
        next_cursor=next_cursor,
    )


@router.post(
    "/students",
    response_model=StudentSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createStudent",
)
async def create_student(
    body: StudentCreateRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> Response:
    session, tenant = tenant_db
    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        prior = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createStudent",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)

    student = await insert_student(session, tenant, body)
    payload = StudentSummary.model_validate(student).model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createStudent",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=payload)


@router.get(
    "/students/{student_id}",
    response_model=StudentDetailResponse,
    operation_id="getStudentDetail",
)
async def get_student_detail(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StudentDetailResponse:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "students.read")
        or await has_permission(session, tenant, "students.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: students.read"
        )

    scope=await scoped_sections(session,tenant,"students.read","students.manage")
    student = await session.scalar(visible_students(tenant,scope).where(Student.id==student_id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    enrolments = (
        await session.scalars(
            select(Enrolment)
            .where(Enrolment.school_id == tenant.school_id, Enrolment.student_id == student.id)
            .where(*(eligible(tenant,scope) if scope is not None else ()))
            .order_by(Enrolment.starts_on.desc())
        )
    ).all()

    sensitive_scope=await scoped_sections(session,tenant,"students.read_sensitive")
    can_read_sensitive = sensitive_scope is None or bool(await session.scalar(
        visible_students(tenant,sensitive_scope).where(Student.id==student_id)))
    return StudentDetailResponse(
        id=student.id,
        school_id=student.school_id,
        admission_no=student.admission_no,
        full_name=student.full_name,
        date_of_birth=student.date_of_birth,
        gender=student.gender,
        status=student.current_status,
        restricted_fields_visible=can_read_sensitive,
        emergency_contact_name=student.emergency_contact_name if can_read_sensitive else None,
        emergency_contact_phone=student.emergency_contact_phone if can_read_sensitive else None,
        medical_notes=student.medical_notes if can_read_sensitive else None,
        enrolments=[EnrolmentSummary.model_validate(e) for e in enrolments],
    )


@router.patch(
    "/students/{student_id}",
    response_model=StudentSummary,
    operation_id="updateStudent",
)
async def update_student(
    student_id: uuid.UUID,
    body: StudentUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> StudentSummary:
    session, tenant = tenant_db
    scope=await scoped_sections(session,tenant,"students.manage")
    student = await session.scalar(visible_students(tenant,scope).where(Student.id==student_id))
    if student is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

    if body.full_name is not None:
        student.full_name = body.full_name.strip()
    if body.date_of_birth is not None:
        student.date_of_birth = body.date_of_birth
    if body.gender is not None:
        student.gender = body.gender.strip()
    if body.emergency_contact_name is not None:
        student.emergency_contact_name = body.emergency_contact_name.strip()
    if body.emergency_contact_phone is not None:
        student.emergency_contact_phone = body.emergency_contact_phone.strip()
    if body.medical_notes is not None:
        student.medical_notes = body.medical_notes.strip()

    await session.flush()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="student.updated",
        target_type="student",
        target_id=str(student.id),
    )
    await session.refresh(student)
    return StudentSummary.model_validate(student).model_copy(update={"status":student.current_status})


@router.post(
    "/enrolments",
    response_model=EnrolmentSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createEnrolment",
)
async def create_enrolment(
    body: EnrolmentCreateRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> Response:
    session, tenant = tenant_db
    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        prior = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createEnrolment",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if prior is not None:
            return JSONResponse(status_code=prior.response_status, content=prior.response_body)

    enrolment = await insert_enrolment(session, tenant, body)
    payload = EnrolmentSummary.model_validate(enrolment).model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="createEnrolment",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=payload)


@router.get("/students/{student_id}/history",operation_id="getStudentHistory")
async def history_view(student_id:uuid.UUID,ctx=Depends(require_school_permission("students.manage"))) -> s.StudentHistory:
    return await history.get_history(*ctx,student_id)


@router.post("/students/{student_id}/movements",operation_id="moveStudent")
async def move_student(student_id:uuid.UUID,body:s.MoveRequest,
        key:uuid.UUID=Header(alias="Idempotency-Key"),ctx=Depends(require_school_permission("students.manage"))) -> s.MovementRecord:
    return await history.move(*ctx,student_id,body,key)


@router.get("/student-registers/{kind}",operation_id="studentRegister")
async def register(kind:history.RegisterKind,start:date|None=None,end:date|None=None,
        section_id:uuid.UUID|None=None,class_id:uuid.UUID|None=None,
        ctx=Depends(require_school_permission("students.manage")),export=Depends(require_school_permission("records.export"))) -> s.StudentRegister:
    return await history.register(*ctx,kind,start,end,section_id,class_id)
