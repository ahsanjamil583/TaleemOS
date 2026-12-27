import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.outbox import enqueue_outbox_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.attendance.router import _assert_section_access, _load_active_enrolments
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.homework.models import HomeworkCompletion, HomeworkRevision, HomeworkTask
from app.modules.homework.schemas import (
    FamilyHomeworkItem,
    HomeworkAmendRequest,
    HomeworkCompletionBatchRequest,
    HomeworkCompletionRow,
    HomeworkCreateRequest,
    HomeworkSummary,
)
from app.modules.students.models import Student

router = APIRouter(prefix="/schools/{school_id}", tags=["homework"])


@router.get("/homework", response_model=list[HomeworkSummary], operation_id="listHomeworkTasks")
async def list_homework_tasks(
    section_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[HomeworkSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "attendance.correct")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    stmt = select(HomeworkTask).where(HomeworkTask.school_id == tenant.school_id)
    if section_id:
        stmt = stmt.where(HomeworkTask.section_id == section_id)
    rows = (await session.scalars(stmt.order_by(HomeworkTask.due_date.desc()).limit(100))).all()
    return [HomeworkSummary.model_validate(r) for r in rows]


@router.post(
    "/homework",
    response_model=HomeworkSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createHomeworkTask",
)
async def create_homework_task(
    body: HomeworkCreateRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="homework.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.response_status, content=replay.response_body)

    today = date.today()
    await _assert_section_access(session, tenant, body.section_id, today)

    now = datetime.now(timezone.utc)
    hw = HomeworkTask(
        school_id=tenant.school_id,
        section_id=body.section_id,
        subject_id=body.subject_id,
        title=body.title.strip(),
        instructions=body.instructions.strip(),
        starts_on=body.starts_on or min(today, body.due_date),
        due_date=body.due_date,
        locale=body.locale,
        status="published" if body.publish_now else "draft",
        version=1,
        attachments=[a.model_dump(mode="json") for a in body.attachments],
        created_by_user_id=tenant.user_id,
        published_at=now if body.publish_now else None,
    )
    session.add(hw)
    await session.flush()

    if body.publish_now:
        # Freeze all active enrolments in the section (including absent pupils!)
        enrolments = await _load_active_enrolments(session, tenant.school_id, body.section_id, today)
        if not enrolments and body.due_date > today:
            # Homework set before the term starts goes to those enrolled when it is due.
            enrolments = await _load_active_enrolments(
                session, tenant.school_id, body.section_id, body.due_date
            )
        if not enrolments:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="No students are enrolled in this class today or on the due date, "
                "so nobody would receive this homework.",
            )
        for enr, stu in enrolments:
            session.add(
                HomeworkCompletion(
                    school_id=tenant.school_id,
                    homework_id=hw.id,
                    enrolment_id=enr.id,
                    student_id=stu.id,
                    completion_status="unreviewed",
                    marks_awarded=None,
                )
            )
        hw.frozen_recipient_count = len(enrolments)
        session.add(
            HomeworkRevision(
                school_id=tenant.school_id,
                homework_id=hw.id,
                version=1,
                title=hw.title,
                instructions=hw.instructions,
                due_date=hw.due_date,
                note="Initial publication",
                actor_user_id=tenant.user_id,
            )
        )
        await enqueue_outbox_event(
            session,
            school_id=tenant.school_id,
            event_type="homework.published",
            aggregate_type="homework_task",
            aggregate_id=str(hw.id),
            payload={"homework_id": str(hw.id), "section_id": str(hw.section_id)},
        )
        await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="homework.created",
        target_type="homework_task",
        target_id=str(hw.id),
        metadata={"status": hw.status, "recipients": hw.frozen_recipient_count},
    )

    payload = HomeworkSummary.model_validate(hw).model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="homework.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            response_status=status.HTTP_201_CREATED,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=payload)


@router.patch(
    "/homework/{homework_id}",
    response_model=HomeworkSummary,
    operation_id="amendHomeworkTask",
)
async def amend_homework_task(
    homework_id: uuid.UUID,
    body: HomeworkAmendRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> HomeworkSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    hw = await session.scalar(
        select(HomeworkTask).where(
            HomeworkTask.school_id == tenant.school_id, HomeworkTask.id == homework_id
        )
    )
    if hw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Homework not found")
    if hw.version != body.expected_version:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Homework version conflict")

    if hw.starts_on and body.due_date < hw.starts_on:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The end date must be on or after the start date",
        )

    hw.title = body.title.strip()
    hw.instructions = body.instructions.strip()
    hw.due_date = body.due_date
    hw.version += 1
    session.add(
        HomeworkRevision(
            school_id=tenant.school_id,
            homework_id=hw.id,
            version=hw.version,
            title=hw.title,
            instructions=hw.instructions,
            due_date=hw.due_date,
            note=body.note.strip() if body.note else None,
            actor_user_id=tenant.user_id,
        )
    )
    await session.flush()
    return HomeworkSummary.model_validate(hw)


@router.post(
    "/homework/{homework_id}/cancel",
    response_model=HomeworkSummary,
    operation_id="cancelHomeworkTask",
)
async def cancel_homework_task(
    homework_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> HomeworkSummary:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    hw = await session.scalar(
        select(HomeworkTask).where(
            HomeworkTask.school_id == tenant.school_id, HomeworkTask.id == homework_id
        )
    )
    if hw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Homework not found")
    hw.status = "cancelled"
    hw.version += 1
    await session.flush()
    return HomeworkSummary.model_validate(hw)


@router.get(
    "/homework/{homework_id}/completions",
    response_model=list[HomeworkCompletionRow],
    operation_id="listHomeworkCompletions",
)
async def list_homework_completions(
    homework_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[HomeworkCompletionRow]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    hw = await session.scalar(
        select(HomeworkTask).where(
            HomeworkTask.school_id == tenant.school_id, HomeworkTask.id == homework_id
        )
    )
    if hw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Homework not found")

    from app.modules.students.models import Enrolment

    rows = (
        await session.execute(
            select(HomeworkCompletion, Student, Enrolment)
            .join(Student, Student.id == HomeworkCompletion.student_id)
            .join(Enrolment, Enrolment.id == HomeworkCompletion.enrolment_id)
            .where(
                HomeworkCompletion.school_id == tenant.school_id,
                HomeworkCompletion.homework_id == homework_id,
                Student.school_id == tenant.school_id,
                Enrolment.school_id == tenant.school_id,
            )
            .order_by(Enrolment.roll_no.asc())
        )
    ).all()

    return [
        HomeworkCompletionRow(
            id=comp.id,
            enrolment_id=comp.enrolment_id,
            student_id=comp.student_id,
            student_name=stu.full_name,
            roll_no=enr.roll_no,
            completion_status=comp.completion_status,
            marks_awarded=float(comp.marks_awarded) if comp.marks_awarded is not None else None,
            teacher_comment=comp.teacher_comment,
            overdue_reminder_eligible=(
                hw.status == "published"
                and comp.completion_status in ("unreviewed", "incomplete")
            ),
        )
        for comp, stu, enr in rows
    ]


@router.put(
    "/homework/{homework_id}/completions",
    response_model=list[HomeworkCompletionRow],
    operation_id="recordHomeworkCompletions",
)
async def record_homework_completions(
    homework_id: uuid.UUID,
    body: HomeworkCompletionBatchRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[HomeworkCompletionRow]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "attendance.submit")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    existing = (
        await session.scalars(
            select(HomeworkCompletion).where(
                HomeworkCompletion.school_id == tenant.school_id,
                HomeworkCompletion.homework_id == homework_id,
            )
        )
    ).all()
    by_enr = {c.enrolment_id: c for c in existing}
    now = datetime.now(timezone.utc)

    for item in body.items:
        comp = by_enr.get(item.enrolment_id)
        if comp is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Enrolment {item.enrolment_id} not in frozen homework recipients",
            )
        comp.completion_status = item.completion_status
        # Unreviewed or exempt work must not silently become 0
        if item.completion_status == "unreviewed":
            comp.marks_awarded = None
        else:
            comp.marks_awarded = item.marks_awarded
        comp.teacher_comment = item.teacher_comment.strip() if item.teacher_comment else None
        comp.reviewed_by_user_id = tenant.user_id
        comp.reviewed_at = now

    await session.flush()
    return await list_homework_completions(homework_id, tenant_db)


@router.get(
    "/family/children/{student_id}/homework",
    response_model=list[FamilyHomeworkItem],
    operation_id="getFamilyChildHomework",
)
async def get_family_child_homework(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[FamilyHomeworkItem]:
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
    if link_row is None or link_row[0].verification_status != "verified" or link_row[0].revoked_at is not None or (
        link_row[0].expires_at is not None and link_row[0].expires_at <= now
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Verified link required")
    if not link_row[0].can_view_academics:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Academics access restricted")

    rows = (
        await session.execute(
            select(HomeworkCompletion, HomeworkTask)
            .join(HomeworkTask, HomeworkTask.id == HomeworkCompletion.homework_id)
            .where(
                HomeworkCompletion.school_id == tenant.school_id,
                HomeworkCompletion.student_id == student_id,
                HomeworkTask.school_id == tenant.school_id,
                HomeworkTask.status != "draft",
            )
            .order_by(HomeworkTask.due_date.desc())
        )
    ).all()
    return [
        FamilyHomeworkItem(
            homework_id=hw.id,
            title=hw.title,
            instructions=hw.instructions,
            starts_on=hw.starts_on,
            due_date=hw.due_date,
            locale=hw.locale,
            status=hw.status,
            version=hw.version,
            attachments=list(hw.attachments),
            completion_status=comp.completion_status,
            marks_awarded=float(comp.marks_awarded) if comp.marks_awarded is not None else None,
            teacher_comment=comp.teacher_comment,
        )
        for comp, hw in rows
    ]
