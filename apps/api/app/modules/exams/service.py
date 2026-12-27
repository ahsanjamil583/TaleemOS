import csv
import hashlib
import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.attendance.models import AttendanceMark
from app.modules.approvals.service import (
    ALREADY_WAITING,
    ask_approval,
    status_of,
    waiting_request,
    withdraw_request,
)
from app.modules.documents import designs
from app.modules.documents.service import _resolve_template_snapshot, build_letterhead, load_people
from app.modules.exams import schemas as s
from app.modules.exams.models import (
    ExamAssessment,
    ExamSession,
    GradingScale,
    ResultSnapshot,
    ScoreEntry,
)
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.imports.parser import sanitize_csv_cell
from app.modules.setup.models import Section, Subject
from app.modules.students.models import Enrolment, Student
from app.modules.students.service import scoped_sections
from app.modules.tenancy.models import SchoolYear, User


def validate_grade_bands(bands: list[s.GradeBandInput]) -> list[dict]:
    """Validate that grade bands cover 0..100 contiguously with no gaps or overlaps."""
    ordered = sorted(bands, key=lambda b: b.min_percent)
    if ordered[0].min_percent != Decimal("0"):
        raise HTTPException(status_code=422, detail="Grade bands must start at 0%")
    if ordered[-1].max_percent != Decimal("100"):
        raise HTTPException(status_code=422, detail="Grade bands must end at 100%")
    for i, b in enumerate(ordered):
        if b.min_percent >= b.max_percent:
            raise HTTPException(status_code=422, detail=f"Invalid band range for {b.label}")
        if i > 0 and b.min_percent != ordered[i - 1].max_percent:
            raise HTTPException(
                status_code=422,
                detail=f"Gap or overlap detected between {ordered[i - 1].label} and {b.label}",
            )
    return [
        {
            "label": b.label,
            "min_percent": str(b.min_percent),
            "max_percent": str(b.max_percent),
        }
        for b in ordered
    ]


def match_grade_label(percentage: Decimal, bands: list[dict]) -> str:
    """Match rounded percentage against contiguous grade bands (top band inclusive of 100)."""
    for idx, b in enumerate(bands):
        lo = Decimal(str(b["min_percent"]))
        hi = Decimal(str(b["max_percent"]))
        is_last = idx == len(bands) - 1
        if (percentage >= lo and percentage < hi) or (is_last and percentage == hi):
            return str(b["label"])
    return "N/A"


def calculate_weighted_result(
    items: list[tuple[ExamAssessment, ScoreEntry | None]],
    bands: list[dict],
    rounding_decimals: int = 1,
) -> tuple[Decimal, str, bool, list[dict]]:
    """Compute Decimal weighted percentage, grade label, and component breakdown."""
    if not items:
        raise HTTPException(status_code=422, detail="No assessments found for calculation")

    total_weight = sum((a.weight_percent for a, _ in items), Decimal("0"))
    if total_weight != Decimal("100"):
        raise HTTPException(
            status_code=422,
            detail=f"This class's assessment weights add up to {total_weight.normalize():f}%, but they must total 100%",
        )
    # An exempt paper is left out, and the other papers share its weight.
    counted = sum((a.weight_percent for a, e in items if e is None or e.status != "exempt"), Decimal("0"))
    if counted == 0:
        raise HTTPException(status_code=422, detail="The student is exempt from every assessment")

    total_points = Decimal("0")
    has_missing = False
    components: list[dict] = []

    for assessment, entry in items:
        max_total = assessment.theory_max_marks + assessment.practical_max_marks
        status_val = entry.status if entry else "missing"
        if status_val == "missing":
            has_missing = True
            contribution = Decimal("0")
            obtained_display = "MISSING"
        elif status_val == "absent":
            contribution = Decimal("0")
            obtained_display = "ABSENT"
        elif status_val == "exempt":
            contribution = Decimal("0")
            obtained_display = "EXEMPT"
        else:
            t_marks = entry.theory_marks or Decimal("0") if entry else Decimal("0")
            p_marks = entry.practical_marks or Decimal("0") if entry else Decimal("0")
            obtained = t_marks + p_marks
            contribution = (
                (obtained / max_total) * assessment.weight_percent * 100 / counted
                if max_total > 0
                else Decimal("0")
            )
            obtained_display = str(obtained)

        total_points += contribution
        components.append(
            {
                "assessment_id": str(assessment.id),
                "title": assessment.title,
                "type": assessment.assessment_type,
                "status": status_val,
                "obtained": obtained_display,
                "max_marks": str(max_total),
                "weight_percent": str(assessment.weight_percent),
                "contribution": str(contribution.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            }
        )

    quant = Decimal("1") if rounding_decimals == 0 else Decimal("0." + "0" * (rounding_decimals - 1) + "1")
    rounded_pct = total_points.quantize(quant, rounding=ROUND_HALF_UP)
    grade = match_grade_label(rounded_pct, bands)
    return rounded_pct, grade, has_missing, components


def compute_marks_version_hash(entries: list[ScoreEntry]) -> str:
    """Deterministic SHA-256 hash of student score entries for stale-approval detection."""
    parts = []
    for e in sorted(entries, key=lambda x: str(x.assessment_id)):
        parts.append(
            f"{e.assessment_id}:{e.status}:{e.theory_marks}:{e.practical_marks}"
        )
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


async def create_grading_scale(
    db: AsyncSession, actor: TenantContext, body: s.GradingScaleCreate
) -> GradingScale:
    bands_json = validate_grade_bands(body.bands)
    max_ver = await db.scalar(
        select(func.coalesce(func.max(GradingScale.version), 0)).where(
            GradingScale.school_id == actor.school_id,
            GradingScale.name == body.name,
        )
    )
    row = GradingScale(
        school_id=actor.school_id,
        name=body.name,
        version=(max_ver or 0) + 1,
        bands_json=bands_json,
        rounding_decimals=body.rounding_decimals,
        is_active=True,
    )
    db.add(row)
    await db.flush()
    return row


async def list_grading_scales(db: AsyncSession, school_id: uuid.UUID) -> list[GradingScale]:
    rows = await db.scalars(
        select(GradingScale).where(GradingScale.school_id == school_id).order_by(GradingScale.created_at.desc())
    )
    return list(rows)


async def create_exam_session(
    db: AsyncSession, actor: TenantContext, body: s.ExamSessionCreate
) -> ExamSession:
    scale = await db.scalar(
        select(GradingScale).where(
            GradingScale.school_id == actor.school_id, GradingScale.id == body.grading_scale_id
        )
    )
    if scale is None:
        raise HTTPException(status_code=404, detail="Grading scale not found")
    row = ExamSession(
        school_id=actor.school_id,
        name=body.name,
        term=body.term,
        grading_scale_id=body.grading_scale_id,
        require_approval=body.require_approval,
        status="draft",
        created_by_user_id=actor.user_id,
    )
    db.add(row)
    await db.flush()
    return row


async def list_exam_sessions(db: AsyncSession, school_id: uuid.UUID) -> list[ExamSession]:
    rows = await db.scalars(
        select(ExamSession).where(ExamSession.school_id == school_id).order_by(ExamSession.created_at.desc())
    )
    return list(rows)


async def create_assessment(
    db: AsyncSession, actor: TenantContext, body: s.AssessmentCreate
) -> ExamAssessment:
    if body.theory_max_marks + body.practical_max_marks <= 0:
        raise HTTPException(status_code=422, detail="Total maximum marks must be positive")
    row = ExamAssessment(
        school_id=actor.school_id,
        **body.model_dump(),
    )
    db.add(row)
    await db.flush()
    return row


async def update_assessment_date(
    db: AsyncSession, actor: TenantContext, assessment_id: uuid.UUID, body: s.AssessmentDateUpdate
) -> ExamAssessment:
    row = await db.scalar(
        select(ExamAssessment).where(
            ExamAssessment.school_id == actor.school_id, ExamAssessment.id == assessment_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    row.exam_date = body.exam_date
    if body.room is not None:
        row.room = body.room
    row.revision += 1
    await db.flush()
    return row


async def update_assessment_weights(
    db: AsyncSession,
    actor: TenantContext,
    exam_session_id: uuid.UUID,
    section_id: uuid.UUID,
    body: s.AssessmentWeightsUpdate,
) -> list[ExamAssessment]:
    """Set the weights of all of a class's papers together, so that they always total 100%."""
    rows = list(
        await db.scalars(
            select(ExamAssessment)
            .where(
                ExamAssessment.school_id == actor.school_id,
                ExamAssessment.exam_session_id == exam_session_id,
                ExamAssessment.section_id == section_id,
            )
            .order_by(ExamAssessment.exam_date.asc(), ExamAssessment.title.asc())
            .with_for_update()
        )
    )
    if not rows:
        raise HTTPException(status_code=404, detail="No assessments found for this class")
    weights = {w.assessment_id: w.weight_percent for w in body.weights}
    if len(weights) != len(body.weights) or set(weights) != {row.id for row in rows}:
        raise HTTPException(status_code=422, detail="Give one weight for every assessment of this class")
    total = sum(weights.values(), Decimal("0"))
    if total != Decimal("100"):
        raise HTTPException(
            status_code=422, detail=f"Weights add up to {total.normalize():f}%, but they must total 100%"
        )
    before = {str(row.id): str(row.weight_percent) for row in rows}
    for row in rows:
        if row.weight_percent != weights[row.id]:
            row.weight_percent = weights[row.id]
            row.revision += 1
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="exams.assessment_weights.updated",
        target_type="exam_session",
        target_id=str(exam_session_id),
        metadata={
            "section_id": str(section_id),
            "before": before,
            "after": {str(row.id): str(weights[row.id]) for row in rows},
        },
    )
    return rows


async def list_assessments(
    db: AsyncSession, school_id: uuid.UUID, exam_session_id: uuid.UUID | None = None
) -> list[ExamAssessment]:
    stmt = select(ExamAssessment).where(ExamAssessment.school_id == school_id)
    if exam_session_id:
        stmt = stmt.where(ExamAssessment.exam_session_id == exam_session_id)
    rows = await db.scalars(
        stmt.order_by(ExamAssessment.exam_date.asc(), ExamAssessment.title.asc(), ExamAssessment.id)
    )
    return list(rows)


async def render_roll_slip_pdf(
    db: AsyncSession, school_id: uuid.UUID, exam_session_id: uuid.UUID, student_id: uuid.UUID
) -> bytes:
    student = await db.scalar(
        select(Student).where(Student.school_id == school_id, Student.id == student_id)
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    enr = await db.scalar(
        select(Enrolment)
        .where(Enrolment.school_id == school_id, Enrolment.student_id == student_id, Enrolment.status == "active")
        .limit(1)
    )
    if enr is None:
        raise HTTPException(status_code=404, detail="Active enrolment not found")
    session_obj = await db.scalar(
        select(ExamSession).where(ExamSession.school_id == school_id, ExamSession.id == exam_session_id)
    )
    assessments = list(
        await db.scalars(
            select(ExamAssessment)
            .where(
                ExamAssessment.school_id == school_id,
                ExamAssessment.exam_session_id == exam_session_id,
                ExamAssessment.section_id == enr.section_id,
            )
            .order_by(ExamAssessment.exam_date.asc())
        )
    )
    _, _, logo_url, header, sig, wording = await _resolve_template_snapshot(db, school_id, "exam_slip")
    head = await build_letterhead(db, school_id, "exam_slip", header, sig, logo_url, wording)
    person = (await load_people(db, school_id, [student]))[student.id]
    return await run_in_threadpool(
        designs.exam_slip,
        head,
        person,
        exam=session_obj.name if session_obj else "",
        papers=[(a.exam_date, a.title, a.assessment_type, a.room or "") for a in assessments],
    )


async def upsert_scores_batch(
    db: AsyncSession, actor: TenantContext, assessment_id: uuid.UUID, body: s.ScoreBatchUpsertRequest
) -> list[ScoreEntry]:
    sid = actor.school_id
    assessment = await db.scalar(
        select(ExamAssessment).where(ExamAssessment.school_id == sid, ExamAssessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")

    enrolled = set(
        await db.scalars(
            select(Enrolment.student_id).where(
                Enrolment.school_id == sid,
                Enrolment.section_id == assessment.section_id,
                Enrolment.status == "active",
            )
        )
    )
    saved: list[ScoreEntry] = []
    for item in body.entries:
        if item.student_id not in enrolled:
            raise HTTPException(status_code=422, detail="This student is not in the class that takes this assessment")
        if item.status == "scored":
            if item.theory_marks is not None and (
                item.theory_marks < 0 or item.theory_marks > assessment.theory_max_marks
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"Theory marks must be between 0 and {assessment.theory_max_marks}",
                )
            if item.practical_marks is not None and (
                item.practical_marks < 0 or item.practical_marks > assessment.practical_max_marks
            ):
                raise HTTPException(
                    status_code=422,
                    detail=f"Practical marks must be between 0 and {assessment.practical_max_marks}",
                )
            if item.theory_marks is None and item.practical_marks is None:
                raise HTTPException(status_code=422, detail="Scored entry requires theory or practical marks")
        else:
            if item.theory_marks is not None or item.practical_marks is not None:
                raise HTTPException(
                    status_code=422,
                    detail=f"Status '{item.status}' must not carry numeric marks",
                )

        existing = await db.scalar(
            select(ScoreEntry).where(
                ScoreEntry.school_id == sid,
                ScoreEntry.assessment_id == assessment_id,
                ScoreEntry.student_id == item.student_id,
            )
        )
        if existing is None:
            existing = ScoreEntry(
                school_id=sid,
                assessment_id=assessment_id,
                student_id=item.student_id,
                status=item.status,
                theory_marks=item.theory_marks,
                practical_marks=item.practical_marks,
                remarks=item.remarks,
                entered_by_user_id=actor.user_id,
            )
            db.add(existing)
        else:
            existing.status = item.status
            existing.theory_marks = item.theory_marks
            existing.practical_marks = item.practical_marks
            existing.remarks = item.remarks
            existing.entered_by_user_id = actor.user_id
        saved.append(existing)

    await db.flush()
    for row in saved:  # a changed row's updated_at is set by the database
        await db.refresh(row)
    return saved


async def list_score_entries(
    db: AsyncSession, school_id: uuid.UUID, assessment_id: uuid.UUID
) -> list[ScoreEntry]:
    rows = await db.scalars(
        select(ScoreEntry).where(
            ScoreEntry.school_id == school_id, ScoreEntry.assessment_id == assessment_id
        )
    )
    return list(rows)


async def export_mark_register_csv(
    db: AsyncSession, school_id: uuid.UUID, assessment_id: uuid.UUID
) -> str:
    assessment = await db.scalar(
        select(ExamAssessment).where(ExamAssessment.school_id == school_id, ExamAssessment.id == assessment_id)
    )
    if assessment is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    enrolments = (
        await db.execute(
            select(Enrolment, Student)
            .join(Student, and_(Student.school_id == Enrolment.school_id, Student.id == Enrolment.student_id))
            .where(
                Enrolment.school_id == school_id,
                Enrolment.section_id == assessment.section_id,
                Enrolment.status == "active",
            )
            .order_by(Enrolment.roll_no.asc())
        )
    ).all()
    entries = {
        e.student_id: e
        for e in await list_score_entries(db, school_id, assessment_id)
    }

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Roll_No", "Admission_No", "Student_Name", "Status", "Theory_Marks", "Practical_Marks"])
    for enr, st in enrolments:
        entry = entries.get(st.id)
        if entry is None or entry.status == "missing":
            writer.writerow([sanitize_csv_cell(enr.roll_no), sanitize_csv_cell(st.admission_no), sanitize_csv_cell(st.full_name), "MISSING", "", ""])
        elif entry.status in ("absent", "exempt"):
            writer.writerow([sanitize_csv_cell(enr.roll_no), sanitize_csv_cell(st.admission_no), sanitize_csv_cell(st.full_name), entry.status.upper(), "", ""])
        else:
            writer.writerow(
                [
                    sanitize_csv_cell(enr.roll_no),
                    sanitize_csv_cell(st.admission_no),
                    sanitize_csv_cell(st.full_name),
                    "SCORED",
                    str(entry.theory_marks) if entry.theory_marks is not None else "0",
                    str(entry.practical_marks) if entry.practical_marks is not None else "0",
                ]
            )
    return buf.getvalue()


async def preview_student_weighted_result(
    db: AsyncSession, school_id: uuid.UUID, exam_session_id: uuid.UUID, student_id: uuid.UUID
) -> tuple[s.WeightedResultPreviewOut, str]:
    session_obj = await db.scalar(
        select(ExamSession).where(ExamSession.school_id == school_id, ExamSession.id == exam_session_id)
    )
    if session_obj is None:
        raise HTTPException(status_code=404, detail="Exam session not found")
    scale = await db.scalar(
        select(GradingScale).where(
            GradingScale.school_id == school_id, GradingScale.id == session_obj.grading_scale_id
        )
    )
    # With more than one active class, use the newest one that sits this exam.
    enr = await db.scalar(
        select(Enrolment)
        .where(Enrolment.school_id == school_id, Enrolment.student_id == student_id, Enrolment.status == "active")
        .order_by(
            Enrolment.section_id.in_(
                select(ExamAssessment.section_id).where(
                    ExamAssessment.school_id == school_id, ExamAssessment.exam_session_id == exam_session_id
                )
            ).desc(),
            Enrolment.starts_on.desc(),
            Enrolment.id,
        )
        .limit(1)
    )
    if enr is None:
        raise HTTPException(status_code=404, detail="Active enrolment not found")

    assessments = list(
        await db.scalars(
            select(ExamAssessment)
            .where(
                ExamAssessment.school_id == school_id,
                ExamAssessment.exam_session_id == exam_session_id,
                ExamAssessment.section_id == enr.section_id,
            )
            .order_by(ExamAssessment.exam_date.asc(), ExamAssessment.title.asc(), ExamAssessment.id)
        )
    )
    a_ids = [a.id for a in assessments]
    entries_list = list(
        await db.scalars(
            select(ScoreEntry).where(
                ScoreEntry.school_id == school_id,
                ScoreEntry.student_id == student_id,
                ScoreEntry.assessment_id.in_(a_ids) if a_ids else False,
            )
        )
    )
    by_aid = {e.assessment_id: e for e in entries_list}
    items = [(a, by_aid.get(a.id)) for a in assessments]
    pct, grade, has_missing, components = calculate_weighted_result(
        items, scale.bands_json, scale.rounding_decimals
    )
    marks_hash = compute_marks_version_hash(entries_list)
    return (
        s.WeightedResultPreviewOut(
            student_id=student_id,
            exam_session_id=exam_session_id,
            percentage=pct,
            grade_label=grade,
            has_missing=has_missing,
            components=components,
        ),
        marks_hash,
    )


async def list_class_results(
    db: AsyncSession, actor: TenantContext, exam_session_id: uuid.UUID, section_id: uuid.UUID
) -> s.ClassResultsOut:
    """Each student's calculated result and newest snapshot, for review by staff."""
    sid = actor.school_id
    session_obj = await db.scalar(
        select(ExamSession).where(ExamSession.school_id == sid, ExamSession.id == exam_session_id)
    )
    in_reach = select(Section.id).where(Section.school_id == sid, Section.id == section_id)
    scope = await scoped_sections(db, actor, "students.read")
    if scope is not None:
        in_reach = in_reach.where(Section.id.in_(scope))
    if session_obj is None or await db.scalar(in_reach) is None:
        raise HTTPException(status_code=404, detail="Exam session or class not found")
    scale = await db.scalar(
        select(GradingScale).where(GradingScale.school_id == sid, GradingScale.id == session_obj.grading_scale_id)
    )
    assessments = [
        a for a in await list_assessments(db, sid, exam_session_id=exam_session_id) if a.section_id == section_id
    ]
    roster = (
        await db.execute(
            select(Student, Enrolment.roll_no)
            .join(Enrolment, and_(Enrolment.school_id == Student.school_id, Enrolment.student_id == Student.id))
            .where(Student.school_id == sid, Enrolment.section_id == section_id, Enrolment.status == "active")
            .order_by(Student.full_name.asc(), Student.id.asc())
        )
    ).all()
    ids = [student.id for student, _ in roster]
    scores = {
        (e.student_id, e.assessment_id): e
        for e in await db.scalars(
            select(ScoreEntry).where(
                ScoreEntry.school_id == sid,
                ScoreEntry.student_id.in_(ids),
                ScoreEntry.assessment_id.in_([a.id for a in assessments]),
            )
        )
    }
    newest = {
        snap.student_id: (snap, name)
        for snap, name in await db.execute(
            select(ResultSnapshot, User.full_name)
            .outerjoin(User, User.id == ResultSnapshot.submitted_by_user_id)
            .where(
                ResultSnapshot.school_id == sid,
                ResultSnapshot.exam_session_id == exam_session_id,
                ResultSnapshot.student_id.in_(ids),
            )
            .order_by(ResultSnapshot.snapshot_version.asc())
        )
    }
    parents = {
        student_id: count
        for student_id, count in await db.execute(
            select(StudentGuardianLink.student_id, func.count(func.distinct(Guardian.user_id)))
            .join(
                Guardian,
                and_(
                    Guardian.school_id == StudentGuardianLink.school_id,
                    Guardian.id == StudentGuardianLink.guardian_id,
                ),
            )
            .where(
                StudentGuardianLink.school_id == sid,
                StudentGuardianLink.student_id.in_(ids),
                StudentGuardianLink.verification_status == "verified",
                StudentGuardianLink.revoked_at.is_(None),
                StudentGuardianLink.can_view_academics.is_(True),
                Guardian.user_id.is_not(None),
            )
            .group_by(StudentGuardianLink.student_id)
        )
    }

    rows: list[s.StudentResultRow] = []
    for student, roll_no in roster:
        items = [(a, scores.get((student.id, a.id))) for a in assessments]
        try:
            percentage, grade, _, components = calculate_weighted_result(
                items, scale.bands_json, scale.rounding_decimals
            )
        except HTTPException:  # weights are not 100% yet, or every paper is exempt
            percentage, grade, components = None, None, []
        missing = [a.title for a, e in items if e is None or e.status == "missing"]
        snap, submitted_by = newest.get(student.id, (None, None))
        entries = [e for _, e in items if e is not None]
        rows.append(
            s.StudentResultRow(
                student_id=student.id,
                full_name=student.full_name,
                admission_no=student.admission_no,
                roll_no=roll_no,
                percentage=None if missing else percentage,
                grade_label=None if missing else grade,
                missing=missing,
                components=components,
                snapshot=s.ResultSnapshotOut.model_validate(snap, from_attributes=True) if snap else None,
                submitted_by=submitted_by,
                submitted_by_me=snap is not None and snap.submitted_by_user_id == actor.user_id,
                out_of_date=snap is not None
                and _marks_changed(snap, compute_marks_version_hash(entries), components),
                parents_with_access=parents.get(student.id, 0),
            )
        )
    return s.ClassResultsOut(
        exam_session_id=exam_session_id,
        section_id=section_id,
        require_approval=session_obj.require_approval,
        total_weight=sum((a.weight_percent for a in assessments), Decimal("0")),
        assessments=[s.AssessmentOut.model_validate(a, from_attributes=True) for a in assessments],
        students=rows,
    )


def _marks_changed(snap: ResultSnapshot, marks_hash: str, components: list[dict]) -> bool:
    """Whether marks, or the weights and totals they count against, differ from what was submitted."""

    def by_paper(rows: list[dict]) -> list[dict]:
        return sorted(rows, key=lambda row: str(row.get("assessment_id")))

    # Papers can share a date, so their order alone does not mean anything changed.
    return marks_hash != snap.marks_version_hash or by_paper(components) != by_paper(
        snap.payload_json.get("components", [])
    )


async def _assert_marks_unchanged(db: AsyncSession, snap: ResultSnapshot, detail: str) -> None:
    preview, current_hash = await preview_student_weighted_result(
        db, snap.school_id, snap.exam_session_id, snap.student_id
    )
    if _marks_changed(snap, current_hash, preview.components):
        raise HTTPException(status_code=409, detail=detail)


async def _draw_report_card(db: AsyncSession, snap: ResultSnapshot, *, draft: bool = False) -> bytes:
    sid = snap.school_id
    student = await db.scalar(select(Student).where(Student.school_id == sid, Student.id == snap.student_id))
    session_obj = await db.scalar(
        select(ExamSession).where(ExamSession.school_id == sid, ExamSession.id == snap.exam_session_id)
    )
    if student is None:
        raise HTTPException(status_code=404, detail="Student not found")
    _, _, logo_url, header, _, _ = await _resolve_template_snapshot(db, sid, "report_card")
    head = await build_letterhead(db, sid, "report_card", header, snap.signature_snapshot, logo_url)
    head.number = f"RC-{str(snap.id)[:8].upper()}-V{snap.snapshot_version}"
    head.draft = draft
    return await run_in_threadpool(
        designs.report_card,
        head,
        (await load_people(db, sid, [student]))[student.id],
        exam=session_obj.name if session_obj else "",
        percentage=snap.percentage_text,
        grade=snap.grade_label,
        components=snap.payload_json.get("components", []),
        attendance=snap.attendance_summary_json or {},
        comment=snap.teacher_comment,
    )


async def submit_result_snapshot(
    db: AsyncSession, actor: TenantContext, body: s.ResultSubmitRequest
) -> ResultSnapshot:
    sid = actor.school_id
    preview, marks_hash = await preview_student_weighted_result(
        db, sid, body.exam_session_id, body.student_id
    )
    if preview.has_missing:
        raise HTTPException(status_code=409, detail="Cannot submit result while marks are missing")

    session_obj = await db.scalar(
        select(ExamSession).where(ExamSession.school_id == sid, ExamSession.id == body.exam_session_id)
    )
    # Locking the pupil makes a double click wait, so the second one finds the first.
    await db.execute(
        select(Student.id).where(Student.school_id == sid, Student.id == body.student_id).with_for_update()
    )
    previous = await db.scalar(
        select(ResultSnapshot)
        .where(
            ResultSnapshot.school_id == sid,
            ResultSnapshot.exam_session_id == body.exam_session_id,
            ResultSnapshot.student_id == body.student_id,
        )
        .order_by(ResultSnapshot.snapshot_version.desc())
        .limit(1)
    )
    needs_approval = bool(session_obj and session_obj.require_approval)
    if needs_approval and previous is not None and previous.status == "submitted":
        waiting = await waiting_request(db, sid, "result_snapshot", previous.id)
        if (
            waiting is not None
            and status_of(waiting) == "pending"
            and previous.submitted_by_user_id == actor.user_id
            and previous.teacher_comment == body.teacher_comment
            and not _marks_changed(previous, marks_hash, preview.components)
        ):
            raise HTTPException(409, ALREADY_WAITING)
        await withdraw_request(db, actor, "result_snapshot", previous.id, "Replaced by a newer submission")
    marks_counts = (
        await db.execute(
            select(AttendanceMark.status, func.count())
            .where(AttendanceMark.school_id == sid, AttendanceMark.student_id == body.student_id)
            .group_by(AttendanceMark.status)
        )
    ).all()
    att_summary = {str(st): int(cnt) for st, cnt in marks_counts}

    tmpl_id, tmpl_ver, _, _, sig, _ = await _resolve_template_snapshot(db, sid, "report_card")
    initial_status = "submitted" if needs_approval else "approved"

    snap = ResultSnapshot(
        school_id=sid,
        exam_session_id=body.exam_session_id,
        student_id=body.student_id,
        snapshot_version=(previous.snapshot_version if previous else 0) + 1,
        marks_version_hash=marks_hash,
        status=initial_status,
        percentage_text=str(preview.percentage),
        grade_label=preview.grade_label,
        teacher_comment=body.teacher_comment,
        attendance_summary_json=att_summary,
        payload_json={"components": preview.components},
        template_id=tmpl_id,
        template_version=tmpl_ver,
        signature_snapshot=sig,
        submitted_by_user_id=actor.user_id,
        approved_by_user_id=None if initial_status == "submitted" else actor.user_id,
    )
    db.add(snap)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="exams.result_snapshot.submitted",
        target_type="result_snapshot",
        target_id=str(snap.id),
        revision=snap.snapshot_version,
    )
    if needs_approval:
        await ask_approval(db, actor, "results", "result_snapshot", snap.id)
    return snap


async def approve_result_snapshot(
    db: AsyncSession,
    actor: TenantContext,
    snapshot_id: uuid.UUID,
    body: s.ResultReviewDecisionRequest,
    *,
    self_allowed: bool = False,
) -> ResultSnapshot:
    sid = actor.school_id
    snap = await db.scalar(
        select(ResultSnapshot)
        .where(ResultSnapshot.school_id == sid, ResultSnapshot.id == snapshot_id)
        .with_for_update()
    )
    if snap is None:
        raise HTTPException(status_code=404, detail="Result snapshot not found")
    if snap.status != "submitted":
        raise HTTPException(status_code=409, detail="Only submitted snapshots can be approved")
    if snap.submitted_by_user_id == actor.user_id and not self_allowed:
        raise HTTPException(status_code=403, detail="You submitted this result, so someone else must approve it")

    await _assert_marks_unchanged(db, snap, "Marks or weights changed after this was submitted. Submit the result again")

    snap.status = "approved"
    snap.approved_by_user_id = actor.user_id
    snap.review_comment = body.comment
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="exams.result_snapshot.approved",
        target_type="result_snapshot",
        target_id=str(snap.id),
        revision=snap.snapshot_version,
    )
    return snap


async def reject_result_snapshot(
    db: AsyncSession, actor: TenantContext, snapshot_id: uuid.UUID, body: s.ResultReviewDecisionRequest
) -> ResultSnapshot:
    sid = actor.school_id
    snap = await db.scalar(
        select(ResultSnapshot)
        .where(ResultSnapshot.school_id == sid, ResultSnapshot.id == snapshot_id)
        .with_for_update()
    )
    if snap is None:
        raise HTTPException(status_code=404, detail="Result snapshot not found")
    if snap.status not in ("submitted", "approved"):
        raise HTTPException(status_code=409, detail="Only a result that is not published yet can be rejected")
    if not body.comment.strip():
        raise HTTPException(status_code=422, detail="Give a reason for rejecting the result")
    snap.status = "rejected"
    snap.review_comment = body.comment.strip()
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="exams.result_snapshot.rejected",
        target_type="result_snapshot",
        target_id=str(snap.id),
        revision=snap.snapshot_version,
    )
    return snap


async def get_result_snapshot(db: AsyncSession, school_id: uuid.UUID, snapshot_id: uuid.UUID) -> ResultSnapshot:
    snap = await db.scalar(
        select(ResultSnapshot)
        .where(ResultSnapshot.school_id == school_id, ResultSnapshot.id == snapshot_id)
        .execution_options(populate_existing=True)
    )
    if snap is None:
        raise HTTPException(status_code=404, detail="Result snapshot not found")
    return snap


async def publish_result_snapshot(
    db: AsyncSession, actor: TenantContext, snapshot_id: uuid.UUID
) -> ResultSnapshot:
    sid = actor.school_id
    snap = await db.scalar(
        select(ResultSnapshot)
        .where(ResultSnapshot.school_id == sid, ResultSnapshot.id == snapshot_id)
        .with_for_update()
    )
    if snap is None:
        raise HTTPException(status_code=404, detail="Result snapshot not found")
    if snap.status != "approved":
        raise HTTPException(status_code=409, detail="Snapshot must be approved before publication")

    await _assert_marks_unchanged(db, snap, "Marks or weights changed after this was approved. Submit the result again")

    snap.pdf_bytes = await _draw_report_card(db, snap)
    snap.status = "published"
    snap.published_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="exams.result_snapshot.published",
        target_type="result_snapshot",
        target_id=str(snap.id),
        revision=snap.snapshot_version,
    )
    return snap


async def list_result_snapshots(
    db: AsyncSession, school_id: uuid.UUID, exam_session_id: uuid.UUID | None = None
) -> list[ResultSnapshot]:
    stmt = select(ResultSnapshot).where(ResultSnapshot.school_id == school_id)
    if exam_session_id:
        stmt = stmt.where(ResultSnapshot.exam_session_id == exam_session_id)
    rows = await db.scalars(stmt.order_by(ResultSnapshot.created_at.desc()))
    return list(rows)


async def assert_guardian_can_view_academics(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> None:
    if actor.context_type == "staff":
        for perm in ("results.approve", "students.read"):
            if await has_permission(db, actor, perm):
                return
        raise HTTPException(status_code=403, detail="Insufficient permissions")
    if actor.context_type != "guardian":
        raise HTTPException(status_code=403, detail="Insufficient permissions")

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
        raise HTTPException(status_code=403, detail="Guardian is not authorized to view academics for this student")


async def list_guardian_published_results(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> list[ResultSnapshot]:
    await assert_guardian_can_view_academics(db, actor, student_id)
    rows = await db.scalars(
        select(ResultSnapshot)
        .where(
            ResultSnapshot.school_id == actor.school_id,
            ResultSnapshot.student_id == student_id,
            ResultSnapshot.status == "published",
        )
        .order_by(ResultSnapshot.published_at.desc(), ResultSnapshot.snapshot_version.desc())
    )
    return list(rows)


async def get_report_card_pdf(
    db: AsyncSession, actor: TenantContext, snapshot_id: uuid.UUID
) -> bytes:
    snap = await db.scalar(
        select(ResultSnapshot).where(
            ResultSnapshot.school_id == actor.school_id, ResultSnapshot.id == snapshot_id
        )
    )
    # Families never learn that an unpublished result exists; staff may preview it as a draft.
    if snap is None or (actor.context_type != "staff" and snap.status != "published"):
        raise HTTPException(status_code=404, detail="Published report card not found")
    await assert_guardian_can_view_academics(db, actor, snap.student_id)
    if snap.status == "published" and snap.pdf_bytes is not None:
        return snap.pdf_bytes
    return await _draw_report_card(db, snap, draft=True)


def compute_comparable_trends(
    assessments_with_sessions: list[tuple[ExamAssessment, ExamSession]],
    entries_by_assessment: dict[uuid.UUID, ScoreEntry],
    subject_id: uuid.UUID,
) -> s.PerformanceTrendsOut:
    """Compare equivalent assessments on the same grading scale; label missing data and require tagged topics."""
    if not assessments_with_sessions:
        raise HTTPException(status_code=404, detail="No comparable assessments found")
    scale_ids = {sess.grading_scale_id for _, sess in assessments_with_sessions}
    if len(scale_ids) > 1:
        raise HTTPException(
            status_code=409,
            detail="Cannot compare assessments across different grading scales",
        )
    scale_id = next(iter(scale_ids))

    points: list[s.TrendPointOut] = []
    topic_scores: dict[str, list[Decimal]] = {}

    for assessment, _ in sorted(assessments_with_sessions, key=lambda x: x[0].exam_date):
        entry = entries_by_assessment.get(assessment.id)
        max_total = assessment.theory_max_marks + assessment.practical_max_marks
        tags = list(assessment.topic_tags or [])
        if entry is None or entry.status == "missing":
            points.append(
                s.TrendPointOut(
                    assessment_id=assessment.id,
                    exam_session_id=assessment.exam_session_id,
                    exam_date=assessment.exam_date,
                    title=assessment.title,
                    assessment_type=assessment.assessment_type,
                    status="missing",
                    percent=None,
                    label="MISSING",
                    topic_tags=tags,
                )
            )
            continue
        if entry.status in ("absent", "exempt"):
            points.append(
                s.TrendPointOut(
                    assessment_id=assessment.id,
                    exam_session_id=assessment.exam_session_id,
                    exam_date=assessment.exam_date,
                    title=assessment.title,
                    assessment_type=assessment.assessment_type,
                    status=entry.status,
                    percent=None,
                    label=entry.status.upper(),
                    topic_tags=tags,
                )
            )
            continue

        obtained = (entry.theory_marks or Decimal("0")) + (entry.practical_marks or Decimal("0"))
        pct = ((obtained / max_total) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP) if max_total > 0 else Decimal("0.0")
        points.append(
            s.TrendPointOut(
                assessment_id=assessment.id,
                exam_session_id=assessment.exam_session_id,
                exam_date=assessment.exam_date,
                title=assessment.title,
                assessment_type=assessment.assessment_type,
                status="scored",
                percent=pct,
                label=f"{pct}%",
                topic_tags=tags,
            )
        )
        for tag in tags:
            topic_scores.setdefault(tag, []).append(pct)

    topic_trends = [
        s.TopicTrendOut(
            topic=tag,
            assessment_count=len(vals),
            average_percent=(sum(vals, Decimal("0")) / Decimal(len(vals))).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            ),
        )
        for tag, vals in sorted(topic_scores.items())
    ]
    return s.PerformanceTrendsOut(
        subject_id=subject_id,
        grading_scale_id=scale_id,
        points=points,
        topic_trends=topic_trends,
    )


async def get_performance_trends(
    db: AsyncSession,
    actor: TenantContext,
    student_id: uuid.UUID,
    subject_id: uuid.UUID,
    assessment_type: str | None = None,
) -> s.PerformanceTrendsOut:
    await assert_guardian_can_view_academics(db, actor, student_id)
    stmt = (
        select(ExamAssessment, ExamSession)
        .join(
            ExamSession,
            and_(
                ExamSession.school_id == ExamAssessment.school_id,
                ExamSession.id == ExamAssessment.exam_session_id,
            ),
        )
        .where(
            ExamAssessment.school_id == actor.school_id,
            ExamAssessment.subject_id == subject_id,
        )
    )
    if assessment_type:
        stmt = stmt.where(ExamAssessment.assessment_type == assessment_type)
    rows = (await db.execute(stmt.order_by(ExamAssessment.exam_date.asc()))).all()
    a_ids = [a.id for a, _ in rows]
    entries = list(
        await db.scalars(
            select(ScoreEntry).where(
                ScoreEntry.school_id == actor.school_id,
                ScoreEntry.student_id == student_id,
                ScoreEntry.assessment_id.in_(a_ids) if a_ids else False,
            )
        )
    )
    return compute_comparable_trends(rows, {e.assessment_id: e for e in entries}, subject_id)


async def get_student_academic_history(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> list[s.HistoricEnrolmentResultOut]:
    await assert_guardian_can_view_academics(db, actor, student_id)
    enrolments = (
        await db.execute(
            select(Enrolment, Section, SchoolYear)
            .join(Section, and_(Section.school_id == Enrolment.school_id, Section.id == Enrolment.section_id))
            .join(
                SchoolYear,
                and_(SchoolYear.school_id == Enrolment.school_id, SchoolYear.id == Enrolment.school_year_id),
            )
            .where(Enrolment.school_id == actor.school_id, Enrolment.student_id == student_id)
            .order_by(Enrolment.starts_on.desc())
        )
    ).all()
    published = list(
        await db.scalars(
            select(ResultSnapshot)
            .where(
                ResultSnapshot.school_id == actor.school_id,
                ResultSnapshot.student_id == student_id,
                ResultSnapshot.status == "published",
            )
            .order_by(ResultSnapshot.published_at.desc())
        )
    )
    out: list[s.HistoricEnrolmentResultOut] = []
    for enr, sec, yr in enrolments:
        matching = [
            s.ResultSnapshotOut.model_validate(r, from_attributes=True)
            for r in published
            if r.created_at.date() >= enr.starts_on and (enr.ends_on is None or r.created_at.date() <= enr.ends_on)
        ]
        out.append(
            s.HistoricEnrolmentResultOut(
                enrolment_id=enr.id,
                section_id=sec.id,
                section_name=sec.name,
                school_year_name=yr.name,
                starts_on=enr.starts_on,
                ends_on=enr.ends_on,
                published_results=matching,
            )
        )
    return out
