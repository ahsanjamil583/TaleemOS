import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import record_audit_event
from app.core.policy import has_permission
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
from app.modules.setup.models import Section, Subject, Term
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.tenancy.models import Campus, User


def _invalid(errors: list[tuple[tuple, str]]) -> HTTPException:
    """The same shape as FastAPI's own validation errors, so a form can show each beside its field."""
    detail = [{"loc": ["body", *loc], "msg": msg, "type": "value_error"} for loc, msg in errors]
    return HTTPException(status_code=422, detail=detail)


def _teaches(actor: TenantContext):
    """The actor's own class and subject assignments, including ones that start later."""
    return (
        select(TeachingAssignment.section_id, TeachingAssignment.subject_id)
        .join(StaffProfile, StaffProfile.id == TeachingAssignment.staff_profile_id)
        .where(
            StaffProfile.school_id == actor.school_id,
            StaffProfile.membership_id == actor.membership_id,
            TeachingAssignment.school_id == actor.school_id,
            TeachingAssignment.revoked_at.is_(None),
            or_(TeachingAssignment.ends_on.is_(None), TeachingAssignment.ends_on >= date.today()),
        )
    )


async def _in_reach(db: AsyncSession, actor: TenantContext, model):
    """Planners see every class of the campuses they manage; teachers see what they teach."""
    campuses = [
        campus
        for campus in await db.scalars(select(Campus.id).where(Campus.school_id == actor.school_id))
        if await has_permission(db, actor, "setup.manage", campus_id=campus)
    ]
    managed = select(Section.id).where(Section.school_id == actor.school_id, Section.campus_id.in_(campuses))
    own = _teaches(actor).where(
        TeachingAssignment.section_id == model.section_id,
        or_(TeachingAssignment.subject_id.is_(None), TeachingAssignment.subject_id == model.subject_id),
    )
    return or_(model.section_id.in_(managed), own.exists())


async def _check_place(
    db: AsyncSession, actor: TenantContext, section_id: uuid.UUID, subject_id: uuid.UUID, term_id: uuid.UUID
) -> Term:
    """Check class, subject and term belong together and to the actor, and lock the class's plans."""
    sid = actor.school_id
    section = await db.scalar(
        select(Section).where(Section.school_id == sid, Section.id == section_id).with_for_update()
    )
    if section is None:
        raise _invalid([(("section_id",), "Choose a section from your school")])
    if await db.scalar(select(Subject.id).where(Subject.school_id == sid, Subject.id == subject_id)) is None:
        raise _invalid([(("subject_id",), "Choose a subject from your school")])
    term = await db.scalar(select(Term).where(Term.school_id == sid, Term.id == term_id))
    if term is None or term.school_year_id != section.school_year_id:
        raise _invalid([(("term_id",), "Choose a term from this class's academic year")])
    if not await has_permission(db, actor, "setup.manage", campus_id=section.campus_id):
        taught = (await db.execute(_teaches(actor))).all()
        if not any(s_id == section_id and subj in (None, subject_id) for s_id, subj in taught):
            raise HTTPException(status_code=403, detail="You are not assigned to teach this subject in this section")
    return term


def _newest(school_id: uuid.UUID):
    """Subquery-ready select of each week's latest version."""
    return (
        select(LessonPlanVersion)
        .where(LessonPlanVersion.school_id == school_id)
        .ext(distinct_on(LessonPlanVersion.week_key))
        .order_by(LessonPlanVersion.week_key, LessonPlanVersion.version.desc())
    )


def _content(row: LessonPlanVersion) -> tuple:
    return (
        row.term_id, row.week_number, row.week_start, row.week_end, row.topics_json,
        row.objectives, row.planned_content, row.resources, row.homework, row.assessment,
    )  # fmt: skip


def _end(start: date, end: date | None) -> date:
    return end or start + timedelta(days=6)


def _week_errors(body: s.LessonPlanSave, others: list[LessonPlanVersion]) -> list[tuple[tuple, str]]:
    """Everything wrong with the weeks themselves, measured against the class's other saved weeks."""
    errors: list[tuple[tuple, str]] = []
    numbers = {row.week_number for row in others if row.term_id == body.term_id}
    spans = [(row.week_start, _end(row.week_start, row.week_end), row.week_number) for row in others]
    for i, week in enumerate(body.weeks):
        at = lambda field, i=i: ("weeks", i, field)  # noqa: E731
        if week.week_number in numbers:
            errors.append((at("week_number"), f"Week {week.week_number} is already in this plan"))
        numbers.add(week.week_number)
        if week.week_end < week.week_start:
            errors.append((at("week_end"), "End date must be on or after the start date"))
        elif week.week_end - week.week_start > timedelta(days=6):
            errors.append((at("week_end"), "A week can be at most 7 days long"))
        else:
            for start, end, number in spans:
                if week.week_start <= end and start <= week.week_end:
                    errors.append((at("week_start"), f"These dates overlap with week {number or start}"))
                    break
            spans.append((week.week_start, week.week_end, week.week_number))
        for topic in week.topics:
            if topic.id is None and len(topic.title.split()) == 0:
                errors.append((at("topics"), "A topic needs a title"))
                break
        if body.submit_for_review:
            if not week.topics:
                errors.append((at("topics"), "Add at least one topic"))
            if not week.objectives.strip():
                errors.append((at("objectives"), "Write the learning objectives"))
            if not week.activities.strip():
                errors.append((at("activities"), "Write the teaching activities"))
    return errors


async def _link_topics(
    db: AsyncSession, actor: TenantContext, body: s.LessonPlanSave, term: Term
) -> list[list[dict]]:
    """Resolve each week's topics to syllabus topics, creating the ones that are new."""
    known = list(
        await db.scalars(
            select(SyllabusTopicPlan).where(
                SyllabusTopicPlan.school_id == actor.school_id,
                SyllabusTopicPlan.section_id == body.section_id,
                SyllabusTopicPlan.subject_id == body.subject_id,
                _same_term(term),
            )
        )
    )
    by_id = {topic.id: topic for topic in known}
    by_title = {topic.title.casefold(): topic for topic in known}
    errors: list[tuple[tuple, str]] = []
    linked: list[list[dict]] = []
    for i, week in enumerate(body.weeks):
        found: dict[uuid.UUID, str] = {}
        for item in week.topics:
            title = " ".join(item.title.split())
            topic = by_id.get(item.id) if item.id else by_title.get(title.casefold())
            if topic is None and item.id:
                errors.append((("weeks", i, "topics"), "One of these topics is no longer in the syllabus. Remove it"))
                break
            if topic is None:
                topic = _new_topic(actor, body.section_id, body.subject_id, term, title)
                db.add(topic)
                await db.flush()
                by_title[title.casefold()] = by_id[topic.id] = topic
            found[topic.id] = topic.title
        linked.append([{"id": str(key), "title": title} for key, title in found.items()])
    if errors:
        raise _invalid(errors)
    return linked


async def save_lesson_plans(db: AsyncSession, actor: TenantContext, body: s.LessonPlanSave) -> list[s.LessonPlanOut]:
    """Save several weeks together. A changed week becomes a new version; older versions are kept."""
    sid = actor.school_id
    term = await _check_place(db, actor, body.section_id, body.subject_id, body.term_id)
    if not body.weeks and not body.removed_weeks:
        raise _invalid([(("weeks",), "Add at least one week")])
    newest = aliased(LessonPlanVersion, _newest(sid).subquery())
    saved = {
        row.week_key: row
        for row in await db.scalars(
            select(newest).where(
                newest.section_id == body.section_id,
                newest.subject_id == body.subject_id,
                newest.status != "removed",
            )
        )
    }
    keys = [week.week_key for week in body.weeks if week.week_key]
    touched = {*keys, *body.removed_weeks}
    if len(touched) != len(keys) + len(body.removed_weeks):
        raise HTTPException(status_code=422, detail="A week was sent twice. Reload the plan and try again")
    if any(week.week_key and week.week_key not in saved for week in body.weeks) or any(
        key not in saved for key in body.removed_weeks
    ):
        raise HTTPException(status_code=409, detail="A week in this plan was removed by someone else. Reload the plan")
    for week in body.weeks:
        if week.week_key and saved[week.week_key].version != week.base_version:
            raise HTTPException(
                status_code=409,
                detail=f"Week {week.week_number} was changed since you opened it. Reload the plan before saving",
            )
    if any(saved[key].status == "reviewed" for key in body.removed_weeks):
        raise HTTPException(status_code=409, detail="A reviewed week cannot be removed. Edit it instead")

    errors = _week_errors(body, [row for key, row in saved.items() if key not in touched])
    if errors:
        raise _invalid(errors)
    topics = await _link_topics(db, actor, body, term)

    for key in body.removed_weeks:
        saved[key].status = "removed"
    top_version = {
        start: version
        for start, version in await db.execute(
            select(LessonPlanVersion.week_start, func.max(LessonPlanVersion.version))
            .where(
                LessonPlanVersion.school_id == sid,
                LessonPlanVersion.section_id == body.section_id,
                LessonPlanVersion.subject_id == body.subject_id,
            )
            .group_by(LessonPlanVersion.week_start)
        )
    }
    changed = 0
    for week, linked in zip(body.weeks, topics, strict=True):
        before = saved.get(week.week_key) if week.week_key else None
        row = LessonPlanVersion(
            school_id=sid,
            section_id=body.section_id,
            subject_id=body.subject_id,
            week_key=week.week_key or uuid.uuid4(),
            term_id=term.id,
            week_number=week.week_number,
            week_start=week.week_start,
            week_end=week.week_end,
            topics_json=linked,
            objectives=week.objectives.strip(),
            planned_content=week.activities.strip(),
            resources=week.resources.strip(),
            homework=week.homework.strip(),
            assessment=week.assessment.strip(),
            actual_covered=before.actual_covered if before else "",
            status="submitted" if body.submit_for_review else "draft",
            created_by_user_id=actor.user_id,
        )
        if before and _content(before) == _content(row):
            if before.status == "draft" and body.submit_for_review:
                before.status = "submitted"
                changed += 1
                continue
            if before.status != "returned" or not body.submit_for_review:
                continue
        # Versions are unique per start date too, so a week moved onto another's old date goes above it.
        row.version = max(before.version if before else 0, top_version.get(week.week_start, 0)) + 1
        top_version[week.week_start] = row.version
        db.add(row)
        changed += 1
    await db.flush()
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.lesson_plans.submitted" if body.submit_for_review else "planning.lesson_plans.saved",
        target_type="section",
        target_id=str(body.section_id),
        metadata={
            "subject_id": str(body.subject_id),
            "term_id": str(term.id),
            "weeks_changed": changed,
            "weeks_removed": len(body.removed_weeks),
        },
    )
    rows = await list_lesson_plans(db, actor)
    return [r for r in rows if (r.section_id, r.subject_id, r.term_id) == (body.section_id, body.subject_id, term.id)]


async def review_lesson_plan(
    db: AsyncSession, actor: TenantContext, plan_id: uuid.UUID, body: s.LessonPlanReviewRequest
) -> s.LessonPlanOut:
    row = await db.scalar(
        select(LessonPlanVersion)
        .where(
            LessonPlanVersion.school_id == actor.school_id,
            LessonPlanVersion.id == plan_id,
            await _in_reach(db, actor, LessonPlanVersion),
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Lesson plan not found")
    latest = await db.scalar(
        select(func.max(LessonPlanVersion.version)).where(
            LessonPlanVersion.school_id == actor.school_id, LessonPlanVersion.week_key == row.week_key
        )
    )
    if row.version != latest:
        raise HTTPException(status_code=409, detail="The teacher saved a newer version. Reload to review it")
    if row.status != "submitted":
        raise HTTPException(status_code=409, detail="Only a week that is waiting for review can be reviewed")
    comment = body.comment.strip()
    if body.decision == "returned" and not comment:
        raise _invalid([(("comment",), "Tell the teacher what to change")])
    row.status = body.decision
    row.review_comment = comment or None
    row.reviewed_by_user_id = actor.user_id
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"planning.lesson_plan.{body.decision}",
        target_type="lesson_plan",
        target_id=str(row.id),
        revision=row.version,
    )
    return next(p for p in await list_lesson_plans(db, actor, week_key=row.week_key) if p.id == row.id)


async def list_lesson_plans(
    db: AsyncSession, actor: TenantContext, week_key: uuid.UUID | None = None
) -> list[s.LessonPlanOut]:
    """Each week's current version, or every version of one week."""
    plan, author, reviewer = LessonPlanVersion, aliased(User), aliased(User)
    if week_key is None:
        plan = aliased(LessonPlanVersion, _newest(actor.school_id).subquery())
    stmt = (
        select(plan, author.full_name, reviewer.full_name)
        .outerjoin(author, author.id == plan.created_by_user_id)
        .outerjoin(reviewer, reviewer.id == plan.reviewed_by_user_id)
        .where(plan.school_id == actor.school_id, await _in_reach(db, actor, plan))
    )
    if week_key is None:
        stmt = stmt.where(plan.status != "removed").order_by(plan.week_start.asc())
    else:
        stmt = stmt.where(plan.week_key == week_key).order_by(plan.version.desc())
    return [
        s.LessonPlanOut(
            id=row.id,
            week_key=row.week_key,
            section_id=row.section_id,
            subject_id=row.subject_id,
            term_id=row.term_id,
            week_number=row.week_number,
            week_start=row.week_start,
            week_end=row.week_end,
            version=row.version,
            topics=row.topics_json,
            objectives=row.objectives,
            activities=row.planned_content,
            resources=row.resources,
            homework=row.homework,
            assessment=row.assessment,
            status=row.status,
            review_comment=row.review_comment,
            created_by=created_by,
            reviewed_by=reviewed_by,
            created_at=row.created_at,
        )
        for row, created_by, reviewed_by in await db.execute(stmt)
    ]


def _same_term(term: Term):
    """Topics from before terms were linked carry only the term's name."""
    return or_(
        SyllabusTopicPlan.term_id == term.id,
        and_(SyllabusTopicPlan.term_id.is_(None), SyllabusTopicPlan.term == term.name[:64]),
    )


def _new_topic(
    actor: TenantContext, section_id: uuid.UUID, subject_id: uuid.UUID, term: Term, title: str
) -> SyllabusTopicPlan:
    # Counted out of 100, so covered_topics is the percentage.
    return SyllabusTopicPlan(
        school_id=actor.school_id, section_id=section_id, subject_id=subject_id,
        term_id=term.id, term=term.name[:64], title=title, total_topics=100, covered_topics=0,
    )  # fmt: skip


def _topic_out(row: SyllabusTopicPlan) -> s.SyllabusTopicOut:
    return s.SyllabusTopicOut(
        id=row.id,
        section_id=row.section_id,
        subject_id=row.subject_id,
        term_id=row.term_id,
        term=row.term,
        title=row.title,
        coverage_percent=row.covered_topics * 100 // row.total_topics,
    )


async def create_syllabus_topic(
    db: AsyncSession, actor: TenantContext, body: s.SyllabusTopicCreate
) -> s.SyllabusTopicOut:
    term = await _check_place(db, actor, body.section_id, body.subject_id, body.term_id)
    title = " ".join(body.title.split())
    if len(title) < 2:
        raise _invalid([(("title",), "Write the topic's title")])
    exists = await db.scalar(
        select(SyllabusTopicPlan.id).where(
            SyllabusTopicPlan.school_id == actor.school_id,
            SyllabusTopicPlan.section_id == body.section_id,
            SyllabusTopicPlan.subject_id == body.subject_id,
            _same_term(term),
            func.lower(SyllabusTopicPlan.title) == title.lower(),
        )
    )
    if exists:
        raise _invalid([(("title",), "This topic is already in the syllabus")])
    row = _new_topic(actor, body.section_id, body.subject_id, term, title)
    db.add(row)
    await db.flush()
    return _topic_out(row)


async def _load_topic(db: AsyncSession, actor: TenantContext, topic_id: uuid.UUID) -> SyllabusTopicPlan:
    row = await db.scalar(
        select(SyllabusTopicPlan)
        .where(
            SyllabusTopicPlan.school_id == actor.school_id,
            SyllabusTopicPlan.id == topic_id,
            await _in_reach(db, actor, SyllabusTopicPlan),
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Syllabus topic not found")
    return row


async def update_syllabus_progress(
    db: AsyncSession, actor: TenantContext, topic_id: uuid.UUID, body: s.SyllabusProgressUpdate
) -> s.SyllabusTopicOut:
    row = await _load_topic(db, actor, topic_id)
    row.total_topics, row.covered_topics = 100, body.coverage_percent
    await db.flush()
    return _topic_out(row)


async def delete_syllabus_topic(db: AsyncSession, actor: TenantContext, topic_id: uuid.UUID) -> None:
    row = await _load_topic(db, actor, topic_id)
    used = [p for p in await list_lesson_plans(db, actor) if any(t.id == topic_id for t in p.topics)]
    if used:
        weeks = ", ".join(str(p.week_number or p.week_start) for p in used)
        raise HTTPException(status_code=409, detail=f"This topic is planned for week {weeks}. Remove it there first")
    title = row.title
    await db.delete(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="planning.syllabus_topic.deleted",
        target_type="syllabus_topic",
        target_id=str(topic_id),
        metadata={"title": title},
    )


async def list_syllabus_topics(db: AsyncSession, actor: TenantContext) -> list[s.SyllabusTopicOut]:
    rows = await db.scalars(
        select(SyllabusTopicPlan)
        .where(SyllabusTopicPlan.school_id == actor.school_id, await _in_reach(db, actor, SyllabusTopicPlan))
        .order_by(SyllabusTopicPlan.title.asc())
    )
    return [_topic_out(row) for row in rows]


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

    present_count = sum(1 for a in att_rows if a.status in ("P", "L", "H"))
    absent_count = sum(1 for a in att_rows if a.status == "A")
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
