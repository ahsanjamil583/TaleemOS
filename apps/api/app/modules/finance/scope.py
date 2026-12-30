"""Resolve fee access from billed enrolments, never from caller-supplied campus IDs."""

import uuid
from collections import defaultdict

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.finance.models import FeeInvoice, FeePaymentSubmissionAllocation
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.setup.models import Section
from app.modules.students.models import Enrolment


def fee_links(sid):
    return (
        select(StudentGuardianLink.student_id)
        .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
        .where(
            Guardian.school_id == sid,
            Guardian.status == "active",
            StudentGuardianLink.school_id == sid,
            StudentGuardianLink.can_view_fees.is_(True),
            StudentGuardianLink.verification_status == "verified",
            StudentGuardianLink.revoked_at.is_(None),
            or_(StudentGuardianLink.expires_at.is_(None), StudentGuardianLink.expires_at > func.now()),
        )
    )


async def authorized_submissions(db, sid, guardian_id):
    alloc = FeePaymentSubmissionAllocation
    students = fee_links(sid).where(Guardian.id == guardian_id)
    return set(
        await db.scalars(
            select(alloc.submission_id)
            .where(alloc.school_id == sid)
            .group_by(alloc.submission_id)
            .having(func.bool_and(alloc.student_id.in_(students)))
        )
    )


def campus_enrolments(sid, allowed):
    return (
        select(Enrolment.id)
        .join(Section, Section.id == Enrolment.section_id)
        .where(Section.school_id == sid, Enrolment.school_id == sid, Section.campus_id.in_(allowed))
    )


async def guardian_campuses(db, actor):
    students = fee_links(actor.school_id).where(Guardian.user_id == actor.user_id)
    return set(
        await db.scalars(
            select(Section.campus_id)
            .join(Enrolment, Enrolment.section_id == Section.id)
            .where(
                Section.school_id == actor.school_id,
                Enrolment.school_id == actor.school_id,
                Enrolment.student_id.in_(students),
                Enrolment.status == "active",
            )
        )
    )


async def submission_campuses(
    db: AsyncSession, school_id: uuid.UUID, sub_ids: list[uuid.UUID]
) -> dict[uuid.UUID, set[uuid.UUID]]:
    if not sub_ids:
        return {}
    rows = (
        await db.execute(
            select(FeePaymentSubmissionAllocation.submission_id, Section.campus_id)
            .outerjoin(
                FeeInvoice,
                and_(
                    FeeInvoice.school_id == FeePaymentSubmissionAllocation.school_id,
                    FeeInvoice.id == FeePaymentSubmissionAllocation.invoice_id,
                ),
            )
            .outerjoin(
                Enrolment,
                and_(
                    Enrolment.school_id == FeeInvoice.school_id,
                    Enrolment.id == FeeInvoice.enrolment_id,
                ),
            )
            .outerjoin(
                Section,
                and_(
                    Section.school_id == Enrolment.school_id,
                    Section.id == Enrolment.section_id,
                ),
            )
            .where(
                FeePaymentSubmissionAllocation.school_id == school_id,
                FeePaymentSubmissionAllocation.submission_id.in_(sub_ids),
            )
        )
    ).all()
    out: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for sid_val, cid in rows:
        out[sid_val].add(cid)
    return out


async def verification_sections(db, sid, allowed):
    from app.modules.setup.models import ClassLevel
    from app.modules.tenancy.models import Campus

    stmt = (
        select(
            Campus.id.label("campus_id"),
            Campus.name.label("campus"),
            ClassLevel.id.label("class_id"),
            ClassLevel.name.label("class_name"),
            Section.id.label("section_id"),
            Section.name.label("section"),
        )
        .select_from(Section)
        .join(ClassLevel, ClassLevel.id == Section.class_level_id)
        .join(Campus, Campus.id == Section.campus_id)
        .where(Section.school_id == sid, ClassLevel.school_id == sid, Campus.school_id == sid)
        .order_by(Campus.name, ClassLevel.sort_order, Section.name)
    )
    if allowed is not None:
        stmt = stmt.where(Section.campus_id.in_(allowed))
    return (await db.execute(stmt)).mappings().all()
