import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.exams.models import ExamAssessment, ScoreEntry
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.homework.models import HomeworkCompletion, HomeworkTask
from app.modules.planning import schemas as s
from app.modules.planning.models import (
    EarlySupportFlag,
    LessonPlanVersion,
    SyllabusTopicPlan,
    WeeklyStudentSummary,
)


async def create_lesson_plan_version(
    db: AsyncSession, actor: TenantContext, body: s.LessonPlanCreate
) -> LessonPlanVersion:
    sid = actor.school_id
    max_ver = await db.scalar(
        select(func.coalesce(func.max(LessonPlanVersion.version), 0)).where(
            LessonPlanVersion.school_id == sid,
            LessonPlanVersion.section_id == body.section_id,
            LessonPlanVersion.subject_id == body.subject_id,
            LessonPlanVersion.week_start == body.week_start,
        )
    )
    row = LessonPlanVersion(
        school_id=sid,
        section_id=body.section_id,
        subject_id=body.subject_id,
        week_start=body.week_start,
        version=(max_ver or 0) + 1,
        planned_content=body.planned_content,
        actual_covered=body.actual_covered,
        status="submitted" if body.submit_for_review else "draft",
        created_by_user_id=actor.user_id,
    )
    db.add(row)
    await db.flush()
    return row


async def review_lesson_plan(
    db: AsyncSession, actor: TenantContext, plan_id: uuid.UUID, body: s.LessonPlanReviewRequest
) -> LessonPlanVersion:
    row = await db.scalar(
        select(LessonPlanVersion).where(
            LessonPlanVersion.school_id == actor.school_id, LessonPlanVersion.id == plan_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Lesson plan not found")
    row.status = "reviewed"
    row.review_comment = body.comment
    row.reviewed_by_user_id = actor.user_id
    await db.flush()
    return row


async def list_lesson_plans(db: AsyncSession, school_id: uuid.UUID) -> list[LessonPlanVersion]:
    return list(
        await db.scalars(
            select(LessonPlanVersion)
            .where(LessonPlanVersion.school_id == school_id)
            .order_by(LessonPlanVersion.week_start.desc(), LessonPlanVersion.version.desc())
        )
    )


async def create_syllabus_topic(
    db: AsyncSession, actor: TenantContext, body: s.SyllabusTopicCreate
) -> SyllabusTopicPlan:
    row = SyllabusTopicPlan(school_id=actor.school_id, **body.model_dump())
    db.add(row)
    await db.flush()
    return row


async def update_syllabus_progress(
    db: AsyncSession, actor: TenantContext, topic_id: uuid.UUID, body: s.SyllabusProgressUpdate
) -> SyllabusTopicPlan:
    row = await db.scalar(
        select(SyllabusTopicPlan).where(
            SyllabusTopicPlan.school_id == actor.school_id, SyllabusTopicPlan.id == topic_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Syllabus topic not found")
    if body.covered_topics > row.total_topics:
        raise HTTPException(
            status_code=422,
            detail=f"Covered topics ({body.covered_topics}) cannot exceed total topics ({row.total_topics})",
        )
    row.covered_topics = body.covered_topics
    await db.flush()
    return row


async def list_syllabus_topics(db: AsyncSession, school_id: uuid.UUID) -> list[SyllabusTopicPlan]:
    return list(
        await db.scalars(
            select(SyllabusTopicPlan).where(SyllabusTopicPlan.school_id == school_id)
        )
    )


async def create_early_support_flag(
    db: AsyncSession, actor: TenantContext, body: s.EarlySupportFlagCreate
) -> EarlySupportFlag:
    row = EarlySupportFlag(
        school_id=actor.school_id,
        student_id=body.student_id,
        source_type=body.source_type,
        reason=body.reason,
        evidence_json=body.evidence_json,
        status="open",
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.support_flag.created",
        target_type="early_support_flag",
        target_id=str(row.id),
        metadata={"source_type": body.source_type},
    )
    return row


async def decide_early_support_flag(
    db: AsyncSession, actor: TenantContext, flag_id: uuid.UUID, body: s.EarlySupportDecisionRequest
) -> EarlySupportFlag:
    row = await db.scalar(
        select(EarlySupportFlag).where(
            EarlySupportFlag.school_id == actor.school_id, EarlySupportFlag.id == flag_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Support flag not found")
    row.status = body.status
    row.decision_note = body.decision_note
    row.decided_by_user_id = actor.user_id
    await db.flush()
    return row


async def list_early_support_flags(db: AsyncSession, school_id: uuid.UUID) -> list[EarlySupportFlag]:
    return list(
        await db.scalars(
            select(EarlySupportFlag)
            .where(EarlySupportFlag.school_id == school_id)
            .order_by(EarlySupportFlag.created_at.desc())
        )
    )


async def draft_weekly_summary(
    db: AsyncSession, actor: TenantContext, body: s.WeeklySummaryDraftRequest
) -> WeeklyStudentSummary:
    sid = actor.school_id
    week_end = body.week_start + timedelta(days=6)

    att_rows = list(
        await db.scalars(
            select(AttendanceMark)
            .join(
                AttendanceRegister,
                and_(
                    AttendanceRegister.school_id == AttendanceMark.school_id,
                    AttendanceRegister.id == AttendanceMark.register_id,
                ),
            )
            .where(
                AttendanceMark.school_id == sid,
                AttendanceMark.student_id == body.student_id,
                AttendanceRegister.register_date >= body.week_start,
                AttendanceRegister.register_date <= week_end,
            )
        )
    )
    hw_rows = list(
        await db.scalars(
            select(HomeworkCompletion)
            .join(
                HomeworkTask,
                and_(
                    HomeworkTask.school_id == HomeworkCompletion.school_id,
                    HomeworkTask.id == HomeworkCompletion.homework_id,
                ),
            )
            .where(
                HomeworkCompletion.school_id == sid,
                HomeworkCompletion.student_id == body.student_id,
                HomeworkTask.due_date >= body.week_start,
                HomeworkTask.due_date <= week_end,
            )
        )
    )
    score_rows = list(
        await db.scalars(
            select(ScoreEntry)
            .join(
                ExamAssessment,
                and_(
                    ExamAssessment.school_id == ScoreEntry.school_id,
                    ExamAssessment.id == ScoreEntry.assessment_id,
                ),
            )
            .where(
                ScoreEntry.school_id == sid,
                ScoreEntry.student_id == body.student_id,
                ExamAssessment.exam_date >= body.week_start,
                ExamAssessment.exam_date <= week_end,
            )
        )
    )

    present_count = sum(1 for a in att_rows if a.status in ("present", "late"))
    absent_count = sum(1 for a in att_rows if a.status == "absent")
    hw_completed = sum(1 for h in hw_rows if h.completion_status == "completed")
    scored_count = sum(1 for sc in score_rows if sc.status == "scored")

    metrics = {
        "attendance_present": present_count,
        "attendance_absent": absent_count,
        "homework_completed": hw_completed,
        "assessments_scored": scored_count,
    }
    refs = {
        "attendance_mark_ids": [str(a.id) for a in att_rows],
        "homework_completion_ids": [str(h.id) for h in hw_rows[:10]],
        "score_entry_ids": [str(sc.id) for sc in score_rows[:10]],
    }
    base_draft = (
        f"Week {body.week_start.isoformat()}: Present {present_count} day(s), "
        f"Absent {absent_count} day(s), Homework completed {hw_completed}, "
        f"Scored assessments {scored_count}."
    )
    if body.use_ai_assist:
        base_draft = f"[Template-Assisted Draft — Requires Teacher Review] {base_draft}"

    existing = await db.scalar(
        select(WeeklyStudentSummary).where(
            WeeklyStudentSummary.school_id == sid,
            WeeklyStudentSummary.student_id == body.student_id,
            WeeklyStudentSummary.week_start == body.week_start,
        )
    )
    if existing is None:
        existing = WeeklyStudentSummary(
            school_id=sid,
            student_id=body.student_id,
            week_start=body.week_start,
            deterministic_metrics_json=metrics,
            source_refs_json=refs,
            draft_narrative=base_draft,
            teacher_edited_narrative=base_draft,
            is_ai_assisted=body.use_ai_assist,
            status="draft",
        )
        db.add(existing)
    else:
        existing.deterministic_metrics_json = metrics
        existing.source_refs_json = refs
        existing.draft_narrative = base_draft
        existing.is_ai_assisted = body.use_ai_assist
        existing.status = "draft"
    await db.flush()
    return existing


async def approve_weekly_summary(
    db: AsyncSession, actor: TenantContext, summary_id: uuid.UUID, body: s.WeeklySummaryApproveRequest
) -> WeeklyStudentSummary:
    row = await db.scalar(
        select(WeeklyStudentSummary).where(
            WeeklyStudentSummary.school_id == actor.school_id, WeeklyStudentSummary.id == summary_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Weekly summary not found")
    row.teacher_edited_narrative = body.teacher_edited_narrative
    row.approved_by_user_id = actor.user_id
    row.approved_at = datetime.now(UTC)
    row.status = "published" if body.publish_to_family else "approved"
    await db.flush()
    return row


async def list_guardian_weekly_summaries(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> list[WeeklyStudentSummary]:
    if actor.context_type == "guardian":
        link = await db.scalar(
            select(StudentGuardianLink)
            .join(
                Guardian,
                and_(
                    Guardian.school_id == StudentGuardianLink.school_id,
                    Guardian.id == StudentGuardianLink.guardian_id,
                ),
            )
            .where(
                StudentGuardianLink.school_id == actor.school_id,
                Guardian.user_id == actor.user_id,
                StudentGuardianLink.student_id == student_id,
                StudentGuardianLink.verification_status == "verified",
                StudentGuardianLink.revoked_at.is_(None),
                StudentGuardianLink.can_view_academics.is_(True),
            )
        )
        if link is None:
            raise HTTPException(status_code=403, detail="Guardian academic access required")
    return list(
        await db.scalars(
            select(WeeklyStudentSummary)
            .where(
                WeeklyStudentSummary.school_id == actor.school_id,
                WeeklyStudentSummary.student_id == student_id,
                WeeklyStudentSummary.status == "published",
            )
            .order_by(WeeklyStudentSummary.week_start.desc())
        )
    )
