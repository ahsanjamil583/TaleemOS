"""Who a calendar event, circular, trip or meeting day is for, and who may manage it.

One rule is used everywhere: `audience` says which people, and `campus_id` or `section_ids` narrows
it to one campus or to some classes. `Reader.sees` answers it for the signed-in person, and
`parents_for` and `staff_for` list everyone it holds for.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import date, datetime, timezone
from typing import NamedTuple, Protocol
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import get_actor_permissions_in_scope, writable
from app.core.tenancy import TenantContext
from app.modules.guardians.models import Guardian, StudentGuardianLink
from app.modules.notifications.messages import StaffRecipient, active_link, find_staff
from app.modules.setup.models import ClassLevel, Section
from app.modules.staff.models import StaffProfile, TeachingAssignment
from app.modules.students.models import Enrolment, Student, school_day
from app.modules.tenancy.models import Campus, Role, RoleGrant, School

WRITER = ("setup.manage", "attendance.correct")
PEOPLE = {
    "everyone": "Parents and staff",
    "parents": "Parents",
    "staff": "All staff",
    "teachers": "Teachers",
}


class Target(Protocol):
    campus_id: uuid.UUID | None
    section_ids: Sequence[uuid.UUID]


async def school_now(db: AsyncSession, school_id: uuid.UUID) -> datetime:
    """The clock on the school's wall, without a time zone, to compare with stored dates and times."""
    zone = await db.scalar(select(School.timezone).where(School.id == school_id))
    return datetime.now(timezone.utc).astimezone(ZoneInfo(zone)).replace(tzinfo=None)


class Places:
    """The school's campuses and classes, for names and for checking what was chosen."""

    def __init__(self, campuses: dict[uuid.UUID, str], sections: dict[uuid.UUID, tuple[str, uuid.UUID]]) -> None:
        self.campuses, self.sections = campuses, sections

    @classmethod
    async def load(cls, db: AsyncSession, school_id: uuid.UUID) -> "Places":
        campuses = await db.execute(select(Campus.id, Campus.name).where(Campus.school_id == school_id))
        sections = await db.execute(
            select(Section.id, ClassLevel.name, Section.name, Section.campus_id)
            .join(ClassLevel, ClassLevel.id == Section.class_level_id)
            .where(Section.school_id == school_id, ClassLevel.school_id == school_id)
            .order_by(ClassLevel.sort_order, Section.name)
        )
        return cls(
            {row.id: row.name for row in campuses},
            {sid: (f"{level} - {name}", campus) for sid, level, name, campus in sections},
        )

    def names(self, target: Target) -> str:
        """The place in words: "Grade 7 - A, Grade 7 - B", a campus, or the whole school."""
        if target.section_ids:
            chosen = [name for sid, (name, _) in self.sections.items() if sid in set(target.section_ids)]
            return ", ".join(chosen) or "Classes that no longer exist"
        if target.campus_id:
            return self.campuses.get(target.campus_id, "A campus that no longer exists")
        return "Whole school"

    def label(self, target: Target, audience: str = "parents") -> str:
        return f"{PEOPLE[audience]}: {self.names(target)}"

    def campus_of(self, target: Target) -> uuid.UUID | None:
        """The one campus it stays within, if it does."""
        if not target.section_ids:
            return target.campus_id
        found = {self.sections[s][1] for s in target.section_ids if s in self.sections}
        return found.pop() if len(found) == 1 else None

    def check(self, target: Target) -> None:
        if target.campus_id is not None and target.campus_id not in self.campuses:
            raise HTTPException(404, "Choose a campus of this school")
        if any(s not in self.sections for s in target.section_ids):
            raise HTTPException(404, "Choose classes of this school")
        if target.campus_id is not None and target.section_ids:
            raise HTTPException(422, "Choose a campus or some classes, not both")


class Writer:
    """What the signed-in person may publish: for the whole school, or only for their campuses."""

    def __init__(self, everywhere: bool, campuses: set[uuid.UUID]) -> None:
        self.everywhere, self.campuses = everywhere, campuses

    def __bool__(self) -> bool:
        return self.everywhere or bool(self.campuses)

    def may(self, places: Places, target: Target) -> bool:
        if self.everywhere:
            return True
        if target.section_ids:
            return all(s in places.sections and places.sections[s][1] in self.campuses for s in target.section_ids)
        return target.campus_id in self.campuses

    def require(self, places: Places, target: Target) -> None:
        if not self.may(places, target):
            raise HTTPException(403, "You can only do this for your own campus")


async def writer_of(db: AsyncSession, actor: TenantContext) -> Writer:
    allowed = set(WRITER)
    if allowed & await get_actor_permissions_in_scope(db, actor, require_school_wide=True):
        return Writer(True, set())
    if not allowed & await get_actor_permissions_in_scope(db, actor):
        return Writer(False, set())
    campuses = set()
    for campus in await db.scalars(select(Campus.id).where(Campus.school_id == actor.school_id)):
        if allowed & await get_actor_permissions_in_scope(db, actor, campus_id=campus):
            campuses.add(campus)
    return Writer(False, campuses)


async def require_writer(db: AsyncSession, actor: TenantContext) -> Writer:
    writer = await writer_of(db, actor)
    if not writer:
        raise HTTPException(403, "Permission denied")
    await writable(db, actor.school_id)
    return writer


def teaching_now(school_id: uuid.UUID):
    today = school_day(school_id)
    return (
        TeachingAssignment.school_id == school_id,
        TeachingAssignment.revoked_at.is_(None),
        TeachingAssignment.starts_on <= today,
        or_(TeachingAssignment.ends_on.is_(None), TeachingAssignment.ends_on >= today),
    )


def in_class_now(school_id: uuid.UUID):
    return (Enrolment.school_id == school_id, Enrolment.status == "active", Enrolment.ends_on.is_(None))


class Reader(NamedTuple):
    """The signed-in person: which audiences they belong to, and their campuses and classes."""

    audiences: frozenset[str]
    campuses: frozenset[uuid.UUID]
    sections: frozenset[uuid.UUID]
    # Staff without a campus of their own belong to every campus.
    any_campus: bool = False

    def sees(self, target: Target, audience: str = "parents") -> bool:
        if audience not in self.audiences:
            return False
        if target.section_ids:
            return not self.sections.isdisjoint(target.section_ids)
        return target.campus_id is None or self.any_campus or target.campus_id in self.campuses


async def children_of(
    db: AsyncSession, actor: TenantContext, student_id: uuid.UUID | None = None
) -> dict[uuid.UUID, Section | None]:
    """The signed-in parent's verified children and the class each is in now."""
    stmt = (
        select(StudentGuardianLink.student_id)
        .join(Guardian, Guardian.id == StudentGuardianLink.guardian_id)
        .where(
            Guardian.school_id == actor.school_id, Guardian.user_id == actor.user_id, *active_link(actor.school_id)
        )
    )  # fmt: skip
    if student_id is not None:
        stmt = stmt.where(StudentGuardianLink.student_id == student_id)
    children: dict[uuid.UUID, Section | None] = dict.fromkeys(await db.scalars(stmt))
    if student_id is not None and not children:
        raise HTTPException(403, "Verified link required")
    rows = await db.execute(
        select(Enrolment.student_id, Section)
        .join(Section, Section.id == Enrolment.section_id)
        .where(*in_class_now(actor.school_id), Enrolment.student_id.in_(children))
    )
    children.update({student: section for student, section in rows})
    return children


async def reader_of(db: AsyncSession, actor: TenantContext, student_id: uuid.UUID | None = None) -> Reader:
    """With `student_id` they are read as the parent of that child, also when they work here too."""
    sid = actor.school_id
    if actor.context_type != "staff" or student_id is not None:
        sections = [s for s in (await children_of(db, actor, student_id)).values() if s]
        return Reader(
            frozenset({"everyone", "parents"}),
            frozenset(s.campus_id for s in sections),
            frozenset(s.id for s in sections),
        )
    profile = await db.scalar(
        select(StaffProfile).where(StaffProfile.school_id == sid, StaffProfile.membership_id == actor.membership_id)
    )
    taught = set(
        await db.scalars(
            select(TeachingAssignment.section_id)
            .join(StaffProfile, StaffProfile.id == TeachingAssignment.staff_profile_id)
            .where(StaffProfile.membership_id == actor.membership_id, *teaching_now(sid))
        )
    )
    today = date.today()
    is_teacher = taught or await db.scalar(
        select(RoleGrant.id)
        .join(Role, Role.id == RoleGrant.role_id)
        .where(
            RoleGrant.school_id == sid,
            RoleGrant.membership_id == actor.membership_id,
            Role.code == "teacher",
            or_(RoleGrant.starts_on.is_(None), RoleGrant.starts_on <= today),
            or_(RoleGrant.ends_on.is_(None), RoleGrant.ends_on >= today),
        )
        .limit(1)
    )
    campus = profile.campus_id if profile else None
    return Reader(
        frozenset({"everyone", "staff", *(["teachers"] if is_teacher else [])}),
        frozenset({campus} if campus else ()),
        frozenset(taught),
        campus is None,
    )


class Child(NamedTuple):
    id: uuid.UUID
    name: str


class Parent(NamedTuple):
    guardian: Guardian
    children: list[Child]
    # The school may have turned messages off for a parent, who can still read it in the portal.
    wants_messages: bool


async def parents_for(
    db: AsyncSession, school_id: uuid.UUID, target: Target, student_ids: Iterable[uuid.UUID] | None = None
) -> list[Parent]:
    """Each verified parent once, with their children it concerns."""
    stmt = (
        select(Guardian, Student.id, Student.full_name, StudentGuardianLink.can_receive_alerts)
        .join(StudentGuardianLink, StudentGuardianLink.guardian_id == Guardian.id)
        .join(Student, Student.id == StudentGuardianLink.student_id)
        .where(Guardian.school_id == school_id, Student.school_id == school_id, *active_link(school_id))
        .order_by(Guardian.full_name, Guardian.id, Student.full_name)
    )
    if target.section_ids or target.campus_id:
        placed = select(Enrolment.student_id).where(*in_class_now(school_id))
        if target.section_ids:
            placed = placed.where(Enrolment.section_id.in_(target.section_ids))
        else:
            placed = placed.join(Section, Section.id == Enrolment.section_id).where(
                Section.campus_id == target.campus_id
            )
        stmt = stmt.where(Student.id.in_(placed))
    if student_ids is not None:
        stmt = stmt.where(Student.id.in_(list(student_ids)))
    found: dict[uuid.UUID, Parent] = {}
    for guardian, child_id, child_name, alerts in await db.execute(stmt):
        before = found.get(guardian.id)
        children = [*(before.children if before else []), Child(child_id, child_name)]
        found[guardian.id] = Parent(guardian, children, alerts or bool(before and before.wants_messages))
    return list(found.values())


async def staff_for(
    db: AsyncSession, school_id: uuid.UUID, target: Target, audience: str, leave_out: uuid.UUID | None
) -> list[StaffRecipient]:
    if audience == "parents":
        return []
    _, people = await find_staff(
        db, school_id, "teachers" if audience == "teachers" else "staff", leave_out=leave_out,
        campus_id=target.campus_id, section_ids=target.section_ids,
    )  # fmt: skip
    return people
