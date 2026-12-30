import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.attendance.models import AttendanceMark, AttendanceRegister
from app.modules.exams.models import ExamAssessment, ScoreEntry
from app.modules.files.models import AuditEvent
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.homework.models import HomeworkCompletion, HomeworkTask
from app.modules.notifications.messages import send_notice
from app.modules.planning import schemas as s
from app.modules.planning.models import (
    LessonPlanVersion,
    SyllabusTopicPlan,
    WeeklyStudentSummary,
)
from app.modules.setup.models import SchoolSetting, Section, Subject, Term
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.tenancy.models import Campus, Membership, Role, RoleGrant, RolePermission, User


async def _leaders(db, sid, users, *, membership_id=None):
    """Current leadership grants, scoped to the campus of the plan."""
    today = date.today()
    stmt = (
        select(Membership.user_id, Role.code, RoleGrant.campus_id)
        .join_from(Membership, RoleGrant, RoleGrant.membership_id == Membership.id)
        .join(Role, Role.id == RoleGrant.role_id)
        .join(RolePermission, RolePermission.role_id == Role.id)
        .where(
            Membership.school_id == sid, Membership.context_type == "staff", Membership.status == "active",
            Membership.user_id.in_(users), RoleGrant.school_id == sid, Role.school_id == sid,
            Role.is_system.is_(True), Role.code.in_(["owner", "principal"]),
            RolePermission.school_id == sid, RolePermission.permission_key == "setup.manage",
            RoleGrant.section_id.is_(None), RoleGrant.subject_id.is_(None),
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
    )
    if membership_id is not None:
        stmt = stmt.where(Membership.id == membership_id)
    return set((await db.execute(stmt)).all())


def _leader(grants, user, campus):
    for role in ("owner", "principal"):
        if (user, role, None) in grants or (user, role, campus) in grants:
            return role
    return "teacher"


async def leadership_for_audiences(db, actor, campuses):
    """Highest active role covering every old and new audience."""
    grants = await _leaders(db, actor.school_id, [actor.user_id], membership_id=actor.membership_id)
    roles = {_leader(grants, actor.user_id, campus) for campus in campuses}
    if roles == {"owner"}:
        return "owner"
    return "principal" if roles and "teacher" not in roles else "teacher"


async def leadership_campuses(db: AsyncSession, actor: TenantContext) -> dict[uuid.UUID, str]:
    if actor.context_type != "staff":
        return {}
    grants = await _leaders(db, actor.school_id, [actor.user_id], membership_id=actor.membership_id)
    if not grants:
        return {}
    campuses = await db.scalars(select(Campus.id).where(Campus.school_id == actor.school_id))
    return {c: role for c in campuses if (role := _leader(grants, actor.user_id, c)) != "teacher"}


async def review_policy(db: AsyncSession, actor: TenantContext) -> s.LessonReviewPolicy:
    sid = actor.school_id
    grants = await _leaders(db, sid, [actor.user_id], membership_id=actor.membership_id)
    campuses = list(await db.scalars(select(Campus.id).where(Campus.school_id == sid)))
    setting = await db.scalar(select(SchoolSetting).where(
        SchoolSetting.school_id == sid, SchoolSetting.key == "lesson_plan_policy",
    ))
    return s.LessonReviewPolicy(
        can_configure=(actor.user_id, "owner", None) in grants,
        version=setting.version if setting else 0,
        principal_requires_owner=setting.value.get("principal_requires_owner", True) if setting else True,
        owner_campuses=[c for c in campuses if _leader(grants, actor.user_id, c) == "owner"],
        principal_campuses=[c for c in campuses if _leader(grants, actor.user_id, c) == "principal"],
    )


async def _review_access(db, actor, rows):
    """Use the route recorded at submission. Older weeks fall back to the author's current role."""
    pending = [row for row in rows if row.status == "submitted"]
    if not pending:
        return {}
    sid = actor.school_id
    grants = await _leaders(db, sid, {actor.user_id, *(p.created_by_user_id for p in pending)})
    campuses = dict((await db.execute(select(Section.id, Section.campus_id).where(
        Section.school_id == sid, Section.id.in_({p.section_id for p in pending}),
    ))).all())
    routes = dict((await db.execute(select(AuditEvent.target_id, AuditEvent.metadata_json).where(
        AuditEvent.school_id == sid, AuditEvent.action == "planning.lesson_plan.routed",
        AuditEvent.target_type == "lesson_plan", AuditEvent.target_id.in_([str(p.id) for p in pending]),
    ))).all())
    access = {}
    for row in pending:
        campus = campuses[row.section_id]
        role = _leader(grants, actor.user_id, campus)
        owner_only = routes.get(str(row.id), {}).get(
            "owner_only", _leader(grants, row.created_by_user_id, campus) != "teacher"
        )
        eligible = role == "owner" or (role == "principal" and not owner_only)
        access[row.id] = (eligible and actor.user_id != row.created_by_user_id, owner_only)
    return access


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
    policy = await review_policy(db, actor)
    campus = await db.scalar(select(Section.campus_id).where(Section.school_id == sid, Section.id == body.section_id))
    owner = campus in policy.owner_campuses
    principal = campus in policy.principal_campuses
    finalize = owner or (principal and not policy.principal_requires_owner)
    if body.submit_for_review and body.expect_finalize is not None and body.expect_finalize != finalize:
        raise HTTPException(409, "Lesson plan review rules changed. Refresh before submitting.")
    submitted_status = "reviewed" if finalize else "submitted"
    routed = []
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

    if any(saved[key].created_by_user_id != actor.user_id for key in body.removed_weeks):
        raise HTTPException(status_code=403, detail="Only the author can remove this week")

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
            status=submitted_status if body.submit_for_review else "draft",
            created_by_user_id=actor.user_id,
        )
        if before and _content(before) == _content(row):
            if before.created_by_user_id != actor.user_id:
                continue
            if body.submit_for_review and (
                before.status == "draft" or (owner and before.status == "submitted")
            ):
                before.status = submitted_status
                routed.append(before)
                changed += 1
                continue
            if before.status != "returned" or not body.submit_for_review:
                continue
        if before and before.created_by_user_id != actor.user_id and before.status != "reviewed":
            raise HTTPException(status_code=403, detail="Only the author can change a week still in review or draft")
        # Versions are unique per start date too, so a week moved onto another's old date goes above it.
        row.version = max(before.version if before else 0, top_version.get(week.week_start, 0)) + 1
        top_version[week.week_start] = row.version
        db.add(row)
        if body.submit_for_review:
            routed.append(row)
        changed += 1
    await db.flush()
    for plan in routed:
        await record_audit_event(
            db, school_id=sid, actor_user_id=actor.user_id, actor_context=actor.context_type,
            action="planning.lesson_plan.finalized" if finalize else "planning.lesson_plan.routed",
            target_type="lesson_plan", target_id=str(plan.id), revision=plan.version,
            metadata={"owner_only": principal and not finalize, "policy_version": policy.version},
        )
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=("planning.lesson_plans.saved" if not body.submit_for_review else
                "planning.lesson_plans.finalized" if finalize else "planning.lesson_plans.submitted"),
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
    if row.created_by_user_id == actor.user_id:
        raise HTTPException(403, "You cannot review your own lesson plan")
    if not (await _review_access(db, actor, [row]))[row.id][0]:
        raise HTTPException(403, "You are not an eligible reviewer for this week")
    comment = body.comment.strip()
    if body.decision == "returned" and not comment:
        raise _invalid([(("comment",), "Tell the author what to change")])
    row.status = body.decision
    row.review_comment = comment or None
    row.reviewed_by_user_id = actor.user_id
    await db.flush()
    if row.status == "returned":
        member = await db.scalar(select(Membership.id).where(
            Membership.school_id == actor.school_id,
            Membership.user_id == row.created_by_user_id,
            Membership.context_type == "staff",
            Membership.status == "active",
        ))
        if member is not None:
            subject = await db.scalar(select(Subject.name).where(
                Subject.school_id == actor.school_id, Subject.id == row.subject_id
            ))
            await send_notice(
                db, actor.school_id, ("lesson_plan_returned", row.id),
                f"Lesson plan changes requested for week {row.week_number or row.week_start}",
                staff=[member],
                staff_body=(
                    f"{subject or 'Lesson plan'} · Week starting {row.week_start}\n"
                    "Open Planning & Support and choose Open week under Changes requested "
                    "to read the feedback and resubmit."
                ),
            )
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
    records = (await db.execute(stmt)).all()
    access = await _review_access(db, actor, [row for row, _, _ in records])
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
            is_author=row.created_by_user_id == actor.user_id,
            can_review=access.get(row.id, (False, False))[0],
            owner_review_required=access.get(row.id, (False, False))[1],
            finalized=row.status == "reviewed" and row.reviewed_by_user_id is None,
            created_by=created_by,
            reviewed_by=reviewed_by,
            created_at=row.created_at,
        )
        for row, created_by, reviewed_by in records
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


def _superseded_topics(school_id: uuid.UUID):
    """Ignore unused, zero-progress topics from replaced returns, never the saved versions."""
    plan = LessonPlanVersion
    versions = select(
        plan.status, plan.version, plan.topics_json,
        func.max(plan.version).over(partition_by=plan.week_key).label("latest"),
    ).where(plan.school_id == school_id).subquery()
    refs = select(
        versions.c.status, versions.c.version, versions.c.latest,
        func.jsonb_array_elements(versions.c.topics_json).label("topic"),
    ).subquery()
    topic_id = refs.c.topic.op("->>", return_type=String)("id")
    replaced = (
        select(topic_id)
        .where(topic_id.is_not(None))
        .group_by(topic_id)
        .having(
            func.bool_or(refs.c.status == "returned"),
            ~func.bool_or(or_(refs.c.version == refs.c.latest, refs.c.status == "reviewed")),
        )
    )
    # A syllabus item added independently by a manager stays required even if no week uses it.
    manual = select(AuditEvent.target_id).where(
        AuditEvent.school_id == school_id,
        AuditEvent.target_type == "syllabus_topic",
        AuditEvent.action == "planning.syllabus_topic.added",
    )
    key = SyllabusTopicPlan.id.cast(String)
    return and_(SyllabusTopicPlan.covered_topics == 0, key.in_(replaced), ~key.in_(manual))


async def create_syllabus_topic(
    db: AsyncSession, actor: TenantContext, body: s.SyllabusTopicCreate
) -> s.SyllabusTopicOut:
    term = await _check_place(db, actor, body.section_id, body.subject_id, body.term_id)
    title = " ".join(body.title.split())
    if len(title) < 2:
        raise _invalid([(("title",), "Write the topic's title")])
    row = await db.scalar(
        select(SyllabusTopicPlan).where(
            SyllabusTopicPlan.school_id == actor.school_id,
            SyllabusTopicPlan.section_id == body.section_id,
            SyllabusTopicPlan.subject_id == body.subject_id,
            _same_term(term),
            func.lower(SyllabusTopicPlan.title) == title.lower(),
        ).with_for_update()
    )
    if row is None:
        row = _new_topic(actor, body.section_id, body.subject_id, term, title)
        db.add(row)
        await db.flush()
    elif not await db.scalar(select(SyllabusTopicPlan.id).where(
        SyllabusTopicPlan.school_id == actor.school_id,
        SyllabusTopicPlan.id == row.id,
        _superseded_topics(actor.school_id),
    )):
        raise _invalid([(("title",), "This topic is already in the syllabus")])
    # Re-adding a historical title restores its original identity.
    await record_audit_event(
        db, school_id=actor.school_id, actor_user_id=actor.user_id, actor_context=actor.context_type,
        action="planning.syllabus_topic.added", target_type="syllabus_topic", target_id=str(row.id),
    )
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
        .where(~_superseded_topics(actor.school_id))
        .order_by(SyllabusTopicPlan.title.asc())
    )
    return [_topic_out(row) for row in rows]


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
