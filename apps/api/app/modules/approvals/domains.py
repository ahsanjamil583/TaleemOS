"""What each kind of approval request is about, and what a decision does to the original record."""

import uuid
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.admissions.models import Application
from app.modules.attendance.models import AttendanceRegister, AttendanceRevision, StudentLeaveRequest
from app.modules.communications import circulars
from app.modules.communications.audience import Places
from app.modules.communications.models import Circular
from app.modules.exams.models import ExamSession, ResultSnapshot
from app.modules.files.models import AuditEvent
from app.modules.finance.models import CashbookEntry, FeeConcession, FeeRule
from app.modules.operations.models import StockAdjustment, StockItem, SupplyRequest, SupplyRequestItem
from app.modules.setup.models import ClassLevel, Section
from app.modules.staff.models import StaffProfile
from app.modules.staff_ops.models import StaffLeaveRequest
from app.modules.students.models import Enrolment, Student
from app.modules.tenancy.models import Campus, Membership, School
from app.modules.timetable.models import SchoolRoom

from .models import ApprovalRequest
from .service import request_changes

MARKS = {"P": "Present", "A": "Absent", "L": "Late", "LV": "On leave", "H": "Holiday"}
GONE = "The record behind this request no longer exists"


class Details(NamedTuple):
    title: str
    facts: list[tuple[str, str]]
    campus_id: uuid.UUID | None = None
    # The person it is for. Asking through a colleague does not make it someone else's.
    for_user_id: uuid.UUID | None = None


class Decision(NamedTuple):
    approved: bool
    comment: str
    # The school's rule lets the person who asked also decide.
    self_allowed: bool


class Waiting(NamedTuple):
    id: uuid.UUID
    requester_user_id: uuid.UUID | None


def _day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def _days(first: date, last: date) -> str:
    return _day(first) if first == last else f"{_day(first)} to {_day(last)}"


async def _school_time(db: AsyncSession, school_id: uuid.UUID, at: datetime) -> str:
    zone = await db.scalar(select(School.timezone).where(School.id == school_id))
    local = at.astimezone(ZoneInfo(zone))
    return f"{_day(local.date())}, {local:%I:%M %p}"


def _money(paisa: int) -> str:
    return f"PKR {paisa / 100:,.2f}".removesuffix(".00")


def _ids(requests: list[ApprovalRequest]) -> list[uuid.UUID]:
    out = []
    for req in requests:
        try:
            out.append(uuid.UUID(req.target_id))
        except ValueError:  # typed by hand on the old test screen
            continue
    return out


class Pupil(NamedTuple):
    name: str
    class_name: str
    campus_id: uuid.UUID | None


async def _pupils(db: AsyncSession, sid: uuid.UUID, ids: set[uuid.UUID]) -> dict[uuid.UUID, Pupil]:
    rows = await db.execute(
        select(Student, ClassLevel.name, Section.name, Section.campus_id)
        .outerjoin(
            Enrolment,
            and_(Enrolment.school_id == sid, Enrolment.student_id == Student.id, Enrolment.status == "active"),
        )
        .outerjoin(Section, and_(Section.school_id == sid, Section.id == Enrolment.section_id))
        .outerjoin(ClassLevel, and_(ClassLevel.school_id == sid, ClassLevel.id == Section.class_level_id))
        .where(Student.school_id == sid, Student.id.in_(ids))
    )
    return {
        student.id: Pupil(
            f"{student.full_name} ({student.admission_no})", f"{level} - {section}" if section else "Not in a class", campus
        )
        for student, level, section, campus in rows
    }  # fmt: skip


async def _who_asked(db: AsyncSession, sid: uuid.UUID, action: str, ids: list[uuid.UUID]) -> dict[str, uuid.UUID]:
    rows = await db.execute(
        select(AuditEvent.target_id, AuditEvent.actor_user_id).where(
            AuditEvent.school_id == sid,
            AuditEvent.action == action,
            AuditEvent.target_id.in_([str(i) for i in ids]),
            AuditEvent.actor_user_id.is_not(None),
        )
    )
    return {target: actor for target, actor in rows}


async def _audit(db: AsyncSession, actor: TenantContext, action: str, kind: str, uid: uuid.UUID) -> None:
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=action,
        target_type=kind,
        target_id=str(uid),
    )


class Source:
    """One kind of record that can need approval."""

    domain: str
    target_type: str
    # Only a person with the role for the whole school may decide, not for one campus.
    school_wide = False
    can_return = False

    async def waiting(self, db: AsyncSession, sid: uuid.UUID) -> list[Waiting]:
        """Records waiting for a decision, whether or not a request was ever opened for them."""
        return []

    async def describe(
        self, db: AsyncSession, sid: uuid.UUID, requests: list[ApprovalRequest]
    ) -> dict[str, Details]:
        """Details by target id."""
        raise NotImplementedError

    async def apply(self, db: AsyncSession, actor: TenantContext, req: ApprovalRequest, decision: Decision):
        """Carry the final decision into the original record. Raising here undoes the decision."""
        raise NotImplementedError


class Results(Source):
    domain, target_type = "results", "result_snapshot"

    async def waiting(self, db, sid):
        newer = aliased(ResultSnapshot)
        rows = await db.execute(
            select(ResultSnapshot.id, ResultSnapshot.submitted_by_user_id)
            .join(ExamSession, and_(ExamSession.school_id == sid, ExamSession.id == ResultSnapshot.exam_session_id))
            .where(
                ResultSnapshot.school_id == sid,
                ResultSnapshot.status == "submitted",
                ExamSession.require_approval.is_(True),
                # A result that was submitted again is replaced by the newer one.
                ~select(newer.id)
                .where(
                    newer.school_id == sid,
                    newer.exam_session_id == ResultSnapshot.exam_session_id,
                    newer.student_id == ResultSnapshot.student_id,
                    newer.snapshot_version > ResultSnapshot.snapshot_version,
                )
                .exists(),
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = (
            await db.execute(
                select(ResultSnapshot, ExamSession)
                .join(ExamSession, and_(ExamSession.school_id == sid, ExamSession.id == ResultSnapshot.exam_session_id))
                .where(ResultSnapshot.school_id == sid, ResultSnapshot.id.in_(_ids(requests)))
            )
        ).all()
        pupils = await _pupils(db, sid, {snap.student_id for snap, _ in rows})
        out = {}
        for snap, session in rows:
            pupil = pupils[snap.student_id]
            facts = [
                ("Student", pupil.name),
                ("Class", pupil.class_name),
                ("Exam", f"{session.name} ({session.term})"),
                ("Result", f"{snap.percentage_text}% ({snap.grade_label})"),
            ]
            for part in snap.payload_json.get("components", []):
                scored = part.get("status") == "scored"
                marks = f"{part.get('obtained')} / {part.get('max_marks')}" if scored else str(part.get("status"))
                facts.append((str(part.get("title")), marks))
            if snap.teacher_comment:
                facts.append(("Teacher comment", snap.teacher_comment))
            if snap.snapshot_version > 1:
                facts.append(("Times submitted", str(snap.snapshot_version)))
            title = f"Result of {pupil.name.rsplit(' (', 1)[0]}, {session.name}"
            out[str(snap.id)] = Details(title, facts, pupil.campus_id)
        return out

    async def apply(self, db, actor, req, decision):
        from app.modules.exams import schemas, service

        body = schemas.ResultReviewDecisionRequest(comment=decision.comment)
        uid = uuid.UUID(req.target_id)
        if decision.approved:
            return await service.approve_result_snapshot(db, actor, uid, body, self_allowed=decision.self_allowed)
        return await service.reject_result_snapshot(db, actor, uid, body)


class StudentLeave(Source):
    domain, target_type = "leave", "student_leave_request"

    async def waiting(self, db, sid):
        ids = list(
            await db.scalars(
                select(StudentLeaveRequest.id).where(
                    StudentLeaveRequest.school_id == sid, StudentLeaveRequest.status == "pending"
                )
            )
        )
        asked = await _who_asked(db, sid, "student_leave.requested", ids)
        return [Waiting(i, asked.get(str(i))) for i in ids]

    async def describe(self, db, sid, requests):
        rows = list(
            await db.scalars(
                select(StudentLeaveRequest).where(
                    StudentLeaveRequest.school_id == sid, StudentLeaveRequest.id.in_(_ids(requests))
                )
            )
        )
        pupils = await _pupils(db, sid, {row.student_id for row in rows})
        return {
            str(row.id): Details(
                f"Leave for {pupils[row.student_id].name.rsplit(' (', 1)[0]}",
                [
                    ("Student", pupils[row.student_id].name),
                    ("Class", pupils[row.student_id].class_name),
                    ("Dates", _days(row.starts_on, row.ends_on)),
                    ("Reason", row.reason),
                ],
                pupils[row.student_id].campus_id,
            )
            for row in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.attendance.leave import decide_student_leave

        return await decide_student_leave(db, actor, uuid.UUID(req.target_id), decision.approved)


class StaffLeave(Source):
    domain, target_type = "leave", "staff_leave_request"

    async def waiting(self, db, sid):
        rows = (
            await db.execute(
                select(StaffLeaveRequest.id, Membership.user_id)
                .join(StaffProfile, and_(StaffProfile.school_id == sid, StaffProfile.id == StaffLeaveRequest.staff_id))
                .join(Membership, and_(Membership.school_id == sid, Membership.id == StaffProfile.membership_id))
                .where(StaffLeaveRequest.school_id == sid, StaffLeaveRequest.status == "pending")
            )
        ).all()
        asked = await _who_asked(db, sid, "staff_ops.leave.requested", [uid for uid, _ in rows])
        return [Waiting(uid, asked.get(str(uid), own_user)) for uid, own_user in rows]

    async def describe(self, db, sid, requests):
        rows = await db.execute(
            select(StaffLeaveRequest, StaffProfile, Membership.user_id)
            .join(StaffProfile, and_(StaffProfile.school_id == sid, StaffProfile.id == StaffLeaveRequest.staff_id))
            .join(Membership, and_(Membership.school_id == sid, Membership.id == StaffProfile.membership_id))
            .where(StaffLeaveRequest.school_id == sid, StaffLeaveRequest.id.in_(_ids(requests)))
        )
        return {
            str(row.id): Details(
                f"{row.leave_type.capitalize()} leave for {person.full_name}",
                [
                    ("Staff member", f"{person.full_name} ({person.designation})"),
                    ("Type of leave", row.leave_type.capitalize()),
                    ("Dates", _days(row.start_date, row.end_date)),
                    ("Days", str(row.days_count)),
                    ("Reason", row.reason),
                ],
                person.campus_id,
                own_user,
            )
            for row, person, own_user in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.staff_ops import service

        action = service.approve_leave_request if decision.approved else service.reject_leave_request
        return await action(db, actor, uuid.UUID(req.target_id))


class Discounts(Source):
    domain, target_type = "discount", "fee_concession"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(FeeConcession.id, FeeConcession.created_by_user_id).where(
                FeeConcession.school_id == sid, FeeConcession.status == "pending"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = (
            await db.execute(
                select(FeeConcession, FeeRule.name)
                .outerjoin(FeeRule, and_(FeeRule.school_id == sid, FeeRule.id == FeeConcession.fee_rule_id))
                .where(FeeConcession.school_id == sid, FeeConcession.id.in_(_ids(requests)))
            )
        ).all()
        pupils = await _pupils(db, sid, {row.student_id for row, _ in rows})
        return {
            str(row.id): Details(
                f"{_money(row.amount_paisa)} fee discount for {pupils[row.student_id].name.rsplit(' (', 1)[0]}",
                [
                    ("Student", pupils[row.student_id].name),
                    ("Class", pupils[row.student_id].class_name),
                    ("Discount", _money(row.amount_paisa)),
                    ("Type", row.concession_type.capitalize()),
                    ("Applies to", fee or "Any one fee on each challan"),
                    ("Reason", row.reason),
                ],
                pupils[row.student_id].campus_id,
            )
            for row, fee in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.finance import service

        return await service.decide_concession(db, actor, uuid.UUID(req.target_id), decision.approved)


class Expenses(Source):
    domain, target_type = "expense", "cashbook_entry"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(CashbookEntry.id, CashbookEntry.created_by_user_id).where(
                CashbookEntry.school_id == sid, CashbookEntry.status == "pending_approval"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = await db.execute(
            select(CashbookEntry, Campus.name)
            .outerjoin(Campus, and_(Campus.school_id == sid, Campus.id == CashbookEntry.campus_id))
            .where(CashbookEntry.school_id == sid, CashbookEntry.id.in_(_ids(requests)))
        )
        return {
            str(row.id): Details(
                f"{_money(row.amount_paisa)} expense: {row.description}",
                [
                    ("Amount", _money(row.amount_paisa)),
                    ("Category", row.category.capitalize()),
                    ("Date", _day(row.entry_date)),
                    ("Description", row.description),
                    *([("Campus", campus)] if campus else []),
                ],
                row.campus_id,
            )
            for row, campus in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.finance import service

        action = service.approve_cashbook_expense if decision.approved else service.reject_cashbook_expense
        return await action(db, actor, uuid.UUID(req.target_id))


class AttendanceChanges(Source):
    domain, target_type = "attendance_change", "attendance_revision"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(AttendanceRevision.id, AttendanceRevision.actor_user_id).where(
                AttendanceRevision.school_id == sid, AttendanceRevision.action == "pending_approval"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = (
            await db.execute(
                select(AttendanceRevision, AttendanceRegister, Section, ClassLevel.name)
                .join(
                    AttendanceRegister,
                    and_(AttendanceRegister.school_id == sid, AttendanceRegister.id == AttendanceRevision.register_id),
                )
                .join(Section, and_(Section.school_id == sid, Section.id == AttendanceRegister.section_id))
                .join(ClassLevel, and_(ClassLevel.school_id == sid, ClassLevel.id == Section.class_level_id))
                .where(AttendanceRevision.school_id == sid, AttendanceRevision.id.in_(_ids(requests)))
            )
        ).all()
        pupils = await _pupils(
            db, sid, {uuid.UUID(change["student_id"]) for rev, *_ in rows for change in rev.changes}
        )
        out = {}
        for rev, register, section, level in rows:
            where = f"{level} - {section.name}"
            facts = [("Class", where), ("Register date", _day(register.register_date)), ("Reason", rev.reason or "")]
            for change in rev.changes:
                pupil = pupils.get(uuid.UUID(change["student_id"]))
                old, new = (MARKS.get(change[k], change[k]) for k in ("old_status", "new_status"))
                facts.append((pupil.name if pupil else "Former student", f"{old} → {new}"))
            title = f"Attendance change for {where}, {_day(register.register_date)}"
            out[str(rev.id)] = Details(title, facts, section.campus_id)
        return out

    async def apply(self, db, actor, req, decision):
        from app.modules.attendance import router

        action = router.apply_correction if decision.approved else router.reject_correction
        return await action(db, actor, uuid.UUID(req.target_id))


class Announcements(Source):
    """A new circular, or changed wording for one that parents can already see."""

    domain, target_type = "announcement", "circular"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(Circular.id, Circular.created_by_user_id).where(
                Circular.school_id == sid, Circular.status == "pending_approval"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = await db.scalars(
            select(Circular).where(Circular.school_id == sid, Circular.id.in_(_ids(requests)))
        )
        places = await Places.load(db, sid)
        edits = {req.target_id: request_changes(req) for req in requests}
        out = {}
        for row in rows:
            new = edits.get(str(row.id)) or {}
            then = Circular(**{name: getattr(row, name) for name in circulars.CONTENT})
            circulars.fill(then, new)
            facts = [
                ("Goes to", places.label(then, then.audience)),
                ("Title", then.title),
                ("Message", then.body),
                ("Priority", then.priority.capitalize()),
                ("Attached files", str(len(then.attachment_ids))),
                ("Must be confirmed", "Yes" if then.requires_acknowledgement else "No"),
            ]
            if then.publish_at and then.publish_at > datetime.now(timezone.utc):
                facts.append(("To be shown from", await _school_time(db, sid, then.publish_at)))
            if {"title", "body"} & new.keys():
                facts += [("Title now", row.title), ("Message now", row.body)]
            if {"audience", "campus_id", "section_ids"} & new.keys():
                facts.append(("Goes to now", places.label(row, row.audience)))
            out[str(row.id)] = Details(
                f"{'Change to announcement' if new else 'Announcement'}: {then.title}", facts, places.campus_of(then)
            )
        return out

    async def apply(self, db, actor, req, decision):
        circ = await db.scalar(
            select(Circular)
            .where(Circular.school_id == actor.school_id, Circular.id == uuid.UUID(req.target_id))
            .with_for_update()
        )
        if circ is None:
            raise HTTPException(409, GONE)
        if request_changes(req):  # the wording parents see stays as it is unless the change is approved
            if decision.approved:
                shown = circulars.is_shown(circ)
                circulars.fill(circ, request_changes(req))
                circ.version += 1
                await circulars.publish(db, actor, circ, changed=shown)
        elif circ.status != "pending_approval":
            raise HTTPException(409, f"This announcement is already {circ.status}")
        elif decision.approved:
            await circulars.publish(db, actor, circ)
        else:
            circ.status = "rejected"
        await db.flush()
        await _audit(
            db, actor, f"circular.{'approved' if decision.approved else 'rejected'}", "circular", circ.id
        )
        return circ


class Admissions(Source):
    """The application reads its state from its request, so there is nothing to carry over."""

    domain, target_type = "admissions", "application"
    school_wide = can_return = True

    async def describe(self, db, sid, requests):
        rows = await db.scalars(
            select(Application).where(Application.school_id == sid, Application.id.in_(_ids(requests)))
        )
        out = {}
        for row in rows:
            facts = [("Applicant", row.name), ("Phone", row.phone)]
            facts += [(str(k), "Yes" if v is True else "No" if v is False else str(v)) for k, v in row.answers.items()]
            if row.assessment_note:
                facts.append(("Assessment", row.assessment_note))
            out[str(row.id)] = Details(f"Admission of {row.name}", facts)
        return out

    async def apply(self, db, actor, req, decision):
        return None


class StockAdjustments(Source):
    domain, target_type = "inventory", "stock_adjustment"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(StockAdjustment.id, StockAdjustment.requested_by_user_id).where(
                StockAdjustment.school_id == sid, StockAdjustment.status == "pending"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = (
            await db.execute(
                select(StockAdjustment, StockItem.name, StockItem.unit, StockItem.campus_id, SchoolRoom.name)
                .join(StockItem, and_(StockItem.school_id == sid, StockItem.id == StockAdjustment.item_id))
                .join(SchoolRoom, and_(SchoolRoom.school_id == sid, SchoolRoom.id == StockAdjustment.room_id))
                .where(StockAdjustment.school_id == sid, StockAdjustment.id.in_(_ids(requests)))
            )
        ).all()
        return {
            str(adj.id): Details(
                f"Stock adjustment: {item_name} ({room_name})",
                [
                    ("Item", item_name),
                    ("Room", room_name),
                    ("Recorded", f"{adj.recorded_qty} {unit}"),
                    ("Counted", f"{adj.counted_qty} {unit}"),
                    ("Difference", f"{adj.difference_qty:+} {unit}"),
                    ("Reason", adj.reason),
                ],
                campus_id,
                adj.requested_by_user_id,
            )
            for adj, item_name, unit, campus_id, room_name in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.operations import inventory_service, schemas as op_s

        return await inventory_service.decide_stock_adjustment(
            db,
            actor,
            uuid.UUID(req.target_id),
            op_s.StockAdjustmentDecide(
                decision="approved" if decision.approved else "rejected",
                decision_note=decision.comment or ("Approved" if decision.approved else "Rejected"),
            ),
            _from_central_approval=True,
        )


class SupplyRequests(Source):
    domain, target_type = "inventory", "supply_request"

    async def waiting(self, db, sid):
        rows = await db.execute(
            select(SupplyRequest.id, SupplyRequest.requester_user_id).where(
                SupplyRequest.school_id == sid, SupplyRequest.status == "submitted"
            )
        )
        return [Waiting(*row) for row in rows]

    async def describe(self, db, sid, requests):
        rows = list(
            await db.scalars(
                select(SupplyRequest).where(
                    SupplyRequest.school_id == sid, SupplyRequest.id.in_(_ids(requests))
                )
            )
        )
        if not rows:
            return {}
        req_ids = [r.id for r in rows]
        item_rows = (
            await db.execute(
                select(SupplyRequestItem.request_id, StockItem.name, SupplyRequestItem.requested_qty, StockItem.unit)
                .join(StockItem, and_(StockItem.school_id == sid, StockItem.id == SupplyRequestItem.item_id))
                .where(SupplyRequestItem.school_id == sid, SupplyRequestItem.request_id.in_(req_ids))
            )
        ).all()
        by_req: dict[uuid.UUID, list[str]] = defaultdict(list)
        for rid, iname, rqty, unit in item_rows:
            by_req[rid].append(f"{iname}: {rqty} {unit}")
        return {
            str(r.id): Details(
                f"Supply request for {r.department_or_class}",
                [
                    ("Class / Dept", r.department_or_class),
                    ("Purpose", r.purpose),
                    ("Items", "; ".join(by_req.get(r.id, []))),
                    *(
                        [("Required by", _day(r.required_date))]
                        if r.required_date is not None
                        else []
                    ),
                ],
                r.campus_id,
                r.requester_user_id,
            )
            for r in rows
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.operations import inventory_service, schemas as op_s

        return await inventory_service.review_supply_request(
            db,
            actor,
            uuid.UUID(req.target_id),
            op_s.SupplyRequestReviewIn(
                decision="approved" if decision.approved else "rejected",
                review_note=decision.comment or ("Approved" if decision.approved else "Rejected"),
            ),
            _from_central_approval=True,
        )


class WriteOffs(Source):
    """A proposal has no effect on the source record until its final approval."""

    def __init__(self, domain):
        self.domain = self.target_type = domain

    async def describe(self, db, sid, requests):
        return {
            req.target_id: Details(
                req.payload["title"],
                [(label, value) for label, value in req.payload["facts"]],
                uuid.UUID(req.payload["campus"]) if req.payload.get("campus") else None,
            )
            for req in requests
        }

    async def apply(self, db, actor, req, decision):
        from app.modules.operations import assets_service, inventory_service, schemas
        from app.modules.operations.models import SchoolAsset

        if not decision.approved:
            return
        data = req.payload["body"]
        if self.domain == "stock_writeoff":
            return await inventory_service.issue_stock_out(
                db, actor, schemas.StockOutRequest.model_validate(data), reviewed=True
            )
        asset_id = uuid.UUID(req.target_id)
        asset = await db.scalar(select(SchoolAsset).where(
            SchoolAsset.school_id == req.school_id, SchoolAsset.id == asset_id).with_for_update())
        if not asset or asset.status != req.payload["previous_status"]:
            raise HTTPException(409, "Asset status changed. Reject and submit a fresh request")
        return await assets_service.update_asset_lifecycle(
            db, actor, asset_id, schemas.AssetLifecycleRequest.model_validate(data), reviewed=True
        )


SOURCES: dict[str, Source] = {
    source.target_type: source
    for source in (
        Discounts(), AttendanceChanges(), StudentLeave(), StaffLeave(), Results(), Admissions(), Expenses(),
        Announcements(), StockAdjustments(), SupplyRequests(), WriteOffs("stock_writeoff"), WriteOffs("asset_writeoff"),
    )
}  # fmt: skip


async def describe_all(
    db: AsyncSession, sid: uuid.UUID, requests: list[ApprovalRequest]
) -> dict[uuid.UUID, Details]:
    """Details by request id. A request whose record is gone still gets a readable line."""
    groups: dict[str, list[ApprovalRequest]] = defaultdict(list)
    for req in requests:
        groups[req.target_type].append(req)
    out = {req.id: Details("Record no longer available", []) for req in requests}
    for target_type, group in groups.items():
        source = SOURCES.get(target_type)
        if source is None:
            continue
        # A circular can have several requests, each with its own wording.
        repeated = len({req.target_id for req in group}) < len(group)
        for batch in [[req] for req in group] if repeated and target_type in {"circular", "stock_writeoff", "asset_writeoff"} else [group]:
            found = await source.describe(db, sid, batch)
            out |= {req.id: found[req.target_id] for req in batch if req.target_id in found}
    return out
