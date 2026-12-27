import uuid

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.conduct import schemas as s
from app.modules.conduct.models import ConductAction, ConductCase
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.students.models import Student


async def assert_conduct_staff_access(db: AsyncSession, actor: TenantContext) -> None:
    if actor.context_type == "staff" and (
        await has_permission(db, actor, "students.read_sensitive")
        or await has_permission(db, actor, "setup.manage")
    ):
        return
    raise HTTPException(
        status_code=403,
        detail="Restricted conduct access requires students.read_sensitive or setup.manage",
    )


def _message_for_guardian(text: str, share: bool) -> str:
    text = text.strip()
    if share and not text:
        raise HTTPException(status_code=422, detail="Write the message for the parent before sharing it")
    return text


def _case_out(case: ConductCase, student_name: str, actions: list[s.ConductActionOut]) -> s.ConductCaseRestrictedOut:
    return s.ConductCaseRestrictedOut(
        id=case.id,
        student_id=case.student_id,
        student_name=student_name,
        incident_date=case.incident_date,
        category=case.category,
        private_narrative=case.private_narrative,
        guardian_summary=case.guardian_summary,
        share_with_guardian=case.share_with_guardian,
        status=case.status,
        created_at=case.created_at,
        actions=actions,
    )


async def create_conduct_case(
    db: AsyncSession, actor: TenantContext, body: s.ConductCaseCreate
) -> s.ConductCaseRestrictedOut:
    await assert_conduct_staff_access(db, actor)
    message = _message_for_guardian(body.guardian_summary, body.share_with_guardian)
    student_name = await db.scalar(
        select(Student.full_name).where(Student.school_id == actor.school_id, Student.id == body.student_id)
    )
    if student_name is None:
        raise HTTPException(status_code=404, detail="Student not found")
    row = ConductCase(
        school_id=actor.school_id,
        created_by_user_id=actor.user_id,
        status="open",
        **{**body.model_dump(), "guardian_summary": message},
    )
    db.add(row)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="conduct.case.created",
        target_type="conduct_case",
        target_id=str(row.id),
    )
    return _case_out(row, student_name, [])


async def set_guardian_message(
    db: AsyncSession, actor: TenantContext, case_id: uuid.UUID, body: s.ConductGuardianMessage
) -> None:
    """Write, change or withdraw what the verified guardians see. The private narrative is never touched."""
    await assert_conduct_staff_access(db, actor)
    message = _message_for_guardian(body.guardian_summary, body.share_with_guardian)
    case = await db.scalar(
        select(ConductCase).where(ConductCase.school_id == actor.school_id, ConductCase.id == case_id)
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Conduct case not found")
    case.guardian_summary = message
    case.share_with_guardian = body.share_with_guardian
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="conduct.case.guardian_message_changed",
        target_type="conduct_case",
        target_id=str(case.id),
    )


async def add_conduct_action(
    db: AsyncSession, actor: TenantContext, case_id: uuid.UUID, body: s.ConductActionCreate
) -> ConductAction:
    await assert_conduct_staff_access(db, actor)
    case = await db.scalar(
        select(ConductCase).where(ConductCase.school_id == actor.school_id, ConductCase.id == case_id)
    )
    if case is None:
        raise HTTPException(status_code=404, detail="Conduct case not found")
    act = ConductAction(
        school_id=actor.school_id,
        case_id=case_id,
        action_taken=body.action_taken,
        follow_up_date=body.follow_up_date,
        recorded_by_user_id=actor.user_id,
    )
    db.add(act)
    await db.flush()
    return act


async def list_restricted_cases(
    db: AsyncSession, actor: TenantContext
) -> list[s.ConductCaseRestrictedOut]:
    await assert_conduct_staff_access(db, actor)
    cases = (
        await db.execute(
            select(ConductCase, Student.full_name)
            .join(Student, and_(Student.school_id == ConductCase.school_id, Student.id == ConductCase.student_id))
            .where(ConductCase.school_id == actor.school_id)
            .order_by(ConductCase.incident_date.desc(), ConductCase.created_at.desc())
        )
    ).all()
    actions = list(
        await db.scalars(
            select(ConductAction)
            .where(ConductAction.school_id == actor.school_id)
            .order_by(ConductAction.created_at.asc())
        )
    )
    by_cid: dict[uuid.UUID, list[s.ConductActionOut]] = {}
    for a in actions:
        by_cid.setdefault(a.case_id, []).append(
            s.ConductActionOut(
                id=a.id,
                case_id=a.case_id,
                action_taken=a.action_taken,
                follow_up_date=a.follow_up_date,
                created_at=a.created_at,
            )
        )
    return [
        _case_out(case, student_name, by_cid.get(case.id, []))
        for case, student_name in cases
    ]


async def list_guardian_conduct_summaries(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID
) -> list[s.ConductCaseGuardianOut]:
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
            )
        )
        if link is None:
            raise HTTPException(status_code=403, detail="Verified guardian link required")
    else:
        await assert_conduct_staff_access(db, actor)

    cases = list(
        await db.scalars(
            select(ConductCase)
            .where(
                ConductCase.school_id == actor.school_id,
                ConductCase.student_id == student_id,
                ConductCase.share_with_guardian.is_(True),
                ConductCase.guardian_summary != "",
            )
            .order_by(ConductCase.incident_date.desc())
        )
    )
    return [
        s.ConductCaseGuardianOut(
            id=c.id,
            incident_date=c.incident_date,
            category=c.category,
            guardian_summary=c.guardian_summary,
            status=c.status,
            actions=[],
        )
        for c in cases
    ]
