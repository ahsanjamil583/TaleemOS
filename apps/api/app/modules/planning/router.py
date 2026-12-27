import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.planning import schemas as s
from app.modules.planning import service

router = APIRouter(prefix="/schools/{school_id}/planning", tags=["planning"])


@router.post("/lesson-plans", response_model=list[s.LessonPlanOut])
async def save_lesson_plans(
    body: s.LessonPlanSave,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    rows = await service.save_lesson_plans(db, actor, body)
    await db.commit()
    return rows


@router.get("/lesson-plans/{week_key}/history", response_model=list[s.LessonPlanOut])
async def list_lesson_plan_history(
    week_key: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_lesson_plans(db, actor, week_key=week_key)


@router.post("/lesson-plans/{plan_id}/review", response_model=s.LessonPlanOut)
async def review_lesson_plan(
    plan_id: uuid.UUID,
    body: s.LessonPlanReviewRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.review_lesson_plan(db, actor, plan_id, body)
    await db.commit()
    return row


@router.get("/lesson-plans", response_model=list[s.LessonPlanOut])
async def list_lesson_plans(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_lesson_plans(db, actor)


@router.post("/syllabus", response_model=s.SyllabusTopicOut)
async def create_syllabus_topic(
    body: s.SyllabusTopicCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_syllabus_topic(db, actor, body)
    await db.commit()
    return row


@router.patch("/syllabus/{topic_id}/progress", response_model=s.SyllabusTopicOut)
async def update_syllabus_progress(
    topic_id: uuid.UUID,
    body: s.SyllabusProgressUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    row = await service.update_syllabus_progress(db, actor, topic_id, body)
    await db.commit()
    return row


@router.get("/syllabus", response_model=list[s.SyllabusTopicOut])
async def list_syllabus_topics(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_syllabus_topics(db, actor)


@router.delete("/syllabus/{topic_id}", status_code=204)
async def delete_syllabus_topic(
    topic_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.delete_syllabus_topic(db, actor, topic_id)
    await db.commit()


@router.post("/support-flags", response_model=s.EarlySupportFlagOut)
async def create_support_flag(
    body: s.EarlySupportFlagCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    row = await service.create_early_support_flag(db, actor, body)
    await db.commit()
    return row


@router.post("/support-flags/{flag_id}/decide", response_model=s.EarlySupportFlagOut)
async def decide_support_flag(
    flag_id: uuid.UUID,
    body: s.EarlySupportDecisionRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.decide_early_support_flag(db, actor, flag_id, body)
    await db.commit()
    return row


@router.get("/support-flags", response_model=list[s.EarlySupportFlagOut])
async def list_support_flags(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_early_support_flags(db, actor.school_id)


@router.post("/weekly-summaries/draft", response_model=s.WeeklySummaryOut)
async def draft_weekly_summary(
    body: s.WeeklySummaryDraftRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    row = await service.draft_weekly_summary(db, actor, body)
    await db.commit()
    return row


@router.post("/weekly-summaries/{summary_id}/approve", response_model=s.WeeklySummaryOut)
async def approve_weekly_summary(
    summary_id: uuid.UUID,
    body: s.WeeklySummaryApproveRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    row = await service.approve_weekly_summary(db, actor, summary_id, body)
    await db.commit()
    return row


@router.get("/weekly-summaries/family/{student_id}", response_model=list[s.WeeklySummaryOut])
async def list_family_weekly_summaries(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.list_guardian_weekly_summaries(db, actor, student_id)
