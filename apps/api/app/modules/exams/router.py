import uuid

from fastapi import APIRouter, Depends, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.documents.kit import picture
from app.modules.approvals.decisions import decide_record
from app.modules.exams import schemas as s
from app.modules.exams import service

router = APIRouter(prefix="/schools/{school_id}", tags=["exams"])


@router.post("/exams/grading-scales", response_model=s.GradingScaleOut)
async def create_grading_scale(
    body: s.GradingScaleCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_grading_scale(db, actor, body)
    await db.commit()
    return row


@router.get("/exams/grading-scales", response_model=list[s.GradingScaleOut])
async def list_grading_scales(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_grading_scales(db, actor.school_id)


@router.post("/exams/sessions", response_model=s.ExamSessionOut)
async def create_exam_session(
    body: s.ExamSessionCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_exam_session(db, actor, body)
    await db.commit()
    return row


@router.get("/exams/sessions", response_model=list[s.ExamSessionOut])
async def list_exam_sessions(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_exam_sessions(db, actor.school_id)


@router.post("/exams/assessments", response_model=s.AssessmentOut)
async def create_assessment(
    body: s.AssessmentCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_assessment(db, actor, body)
    await db.commit()
    return row


@router.patch("/exams/assessments/{assessment_id}/date", response_model=s.AssessmentOut)
async def update_assessment_date(
    assessment_id: uuid.UUID,
    body: s.AssessmentDateUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.update_assessment_date(db, actor, assessment_id, body)
    await db.commit()
    return row


@router.put(
    "/exams/sessions/{exam_session_id}/sections/{section_id}/weights",
    response_model=list[s.AssessmentOut],
)
async def update_assessment_weights(
    exam_session_id: uuid.UUID,
    section_id: uuid.UUID,
    body: s.AssessmentWeightsUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    rows = await service.update_assessment_weights(db, actor, exam_session_id, section_id, body)
    await db.commit()
    return rows


@router.get(
    "/exams/sessions/{exam_session_id}/sections/{section_id}/results",
    response_model=s.ClassResultsOut,
)
async def list_class_results(
    exam_session_id: uuid.UUID,
    section_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_class_results(db, actor, exam_session_id, section_id)


@router.get("/exams/assessments", response_model=list[s.AssessmentOut])
async def list_assessments(
    exam_session_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_assessments(db, actor.school_id, exam_session_id=exam_session_id)


@router.get("/exams/sessions/{exam_session_id}/roll-slips/{student_id}/pdf")
async def download_roll_slip_pdf(
    exam_session_id: uuid.UUID,
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    pdf = await service.render_roll_slip_pdf(db, actor.school_id, exam_session_id, student_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="roll-slip-{student_id}.pdf"'},
    )


@router.put("/exams/assessments/{assessment_id}/scores", response_model=list[s.ScoreEntryOut])
async def upsert_scores(
    assessment_id: uuid.UUID,
    body: s.ScoreBatchUpsertRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    rows = await service.upsert_scores_batch(db, actor, assessment_id, body)
    await db.commit()
    return rows


@router.get("/exams/assessments/{assessment_id}/scores", response_model=list[s.ScoreEntryOut])
async def list_scores(
    assessment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_score_entries(db, actor.school_id, assessment_id)


@router.get("/exams/assessments/{assessment_id}/register.csv")
async def export_mark_register_csv(
    assessment_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    csv_body = await service.export_mark_register_csv(db, actor.school_id, assessment_id)
    return Response(
        content=csv_body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="mark-register-{assessment_id}.csv"'},
    )


@router.get(
    "/exams/sessions/{exam_session_id}/students/{student_id}/preview",
    response_model=s.WeightedResultPreviewOut,
)
async def preview_student_result(
    exam_session_id: uuid.UUID,
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    preview, _ = await service.preview_student_weighted_result(
        db, actor.school_id, exam_session_id, student_id
    )
    return preview


@router.post("/results/submit", response_model=s.ResultSnapshotOut)
async def submit_result_snapshot(
    body: s.ResultSubmitRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.submit")),
):
    db, actor = tenant_db
    row = await service.submit_result_snapshot(db, actor, body)
    await db.commit()
    return row


@router.get("/results", response_model=list[s.ResultSnapshotOut])
async def list_result_snapshots(
    exam_session_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_result_snapshots(db, actor.school_id, exam_session_id=exam_session_id)


@router.post("/results/{snapshot_id}/approve", response_model=s.ResultSnapshotOut)
async def approve_result_snapshot(
    snapshot_id: uuid.UUID,
    body: s.ResultReviewDecisionRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("results.approve")),
):
    db, actor = tenant_db
    # The school's approval rule, when there is one, decides who may approve and in how many stages.
    if not await decide_record(db, actor, "result_snapshot", snapshot_id, True, body.comment):
        await service.approve_result_snapshot(db, actor, snapshot_id, body)
    row = await service.get_result_snapshot(db, actor.school_id, snapshot_id)
    await db.commit()
    return row


@router.post("/results/{snapshot_id}/reject", response_model=s.ResultSnapshotOut)
async def reject_result_snapshot(
    snapshot_id: uuid.UUID,
    body: s.ResultReviewDecisionRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("results.approve")),
):
    db, actor = tenant_db
    # Taking back an approval that is not published yet is not a new decision on the request.
    approved = (await service.get_result_snapshot(db, actor.school_id, snapshot_id)).status == "approved"
    if approved or not await decide_record(db, actor, "result_snapshot", snapshot_id, False, body.comment):
        await service.reject_result_snapshot(db, actor, snapshot_id, body)
    row = await service.get_result_snapshot(db, actor.school_id, snapshot_id)
    await db.commit()
    return row


@router.post("/results/{snapshot_id}/publish", response_model=s.ResultSnapshotOut)
async def publish_result_snapshot(
    snapshot_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("results.approve")),
):
    db, actor = tenant_db
    row = await service.publish_result_snapshot(db, actor, snapshot_id)
    await db.commit()
    return row


@router.get("/results/{snapshot_id}/report-card.pdf")
async def download_report_card_pdf(
    snapshot_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    pdf = await service.get_report_card_pdf(db, actor, snapshot_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="report-card-{snapshot_id}.pdf"'},
    )


@router.get("/results/{snapshot_id}/report-card/preview")
async def preview_report_card(
    snapshot_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    pdf = await service.get_report_card_pdf(db, actor, snapshot_id)
    return Response(content=await run_in_threadpool(picture, pdf), media_type="image/png")


@router.get("/family/children/{student_id}/results", response_model=list[s.ResultSnapshotOut])
async def list_family_published_results(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.list_guardian_published_results(db, actor, student_id)


@router.get("/exams/trends", response_model=s.PerformanceTrendsOut)
async def get_performance_trends(
    student_id: uuid.UUID,
    subject_id: uuid.UUID,
    assessment_type: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_performance_trends(
        db, actor, student_id=student_id, subject_id=subject_id, assessment_type=assessment_type
    )


@router.get(
    "/exams/students/{student_id}/academic-history",
    response_model=list[s.HistoricEnrolmentResultOut],
)
async def get_student_academic_history(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_student_academic_history(db, actor, student_id)
