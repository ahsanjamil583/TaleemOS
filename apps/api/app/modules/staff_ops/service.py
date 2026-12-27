import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.approvals.decisions import present
from app.modules.approvals.models import ApprovalRequest
from app.modules.approvals.service import active_policy, ask_approval, withdraw_request
from app.modules.payroll.service import own_staff_ids
from app.modules.staff.models import StaffProfile
from app.modules.staff_ops import schemas as s
from app.modules.staff_ops.models import (
    StaffAttendanceRecord,
    StaffLeaveBalance,
    StaffLeaveDay,
    StaffLeaveRequest,
)


# Days a year for each type of leave, until the school sets another number.
YEARLY_DAYS = 12
PAID_TYPES = ("casual", "sick", "earned")


def expand_leave_dates(start_date: date, end_date: date) -> list[date]:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="The last day cannot be before the first day")
    if (end_date - start_date).days >= 366:
        raise HTTPException(status_code=422, detail="Leave cannot be longer than one year")
    days = (end_date - start_date).days + 1
    return [start_date + timedelta(days=i) for i in range(days)]


async def record_staff_attendance(
    db: AsyncSession, actor: TenantContext, body: s.StaffAttendanceCreate
) -> StaffAttendanceRecord:
    sid = actor.school_id
    existing = await db.scalar(
        select(StaffAttendanceRecord).where(
            StaffAttendanceRecord.school_id == sid,
            StaffAttendanceRecord.staff_id == body.staff_id,
            StaffAttendanceRecord.attendance_date == body.attendance_date,
        )
    )
    if existing is None:
        existing = StaffAttendanceRecord(
            school_id=sid,
            staff_id=body.staff_id,
            attendance_date=body.attendance_date,
            status=body.status,
            check_in_at=body.check_in_at or (datetime.now(UTC) if body.status in ("present", "late") else None),
            recorded_by_user_id=actor.user_id,
        )
        db.add(existing)
    else:
        existing.status = body.status
        existing.check_in_at = body.check_in_at or existing.check_in_at
    await db.flush()
    if body.status == "absent":
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor.user_id,
            actor_context=actor.context_type,
            action="staff_ops.teacher_absent.notified",
            target_type="staff_profile",
            target_id=str(body.staff_id),
            metadata={"date": body.attendance_date.isoformat()},
        )
    return existing


async def correct_staff_attendance(
    db: AsyncSession, actor: TenantContext, record_id: uuid.UUID, body: s.StaffAttendanceCorrectRequest
) -> StaffAttendanceRecord:
    row = await db.scalar(
        select(StaffAttendanceRecord).where(
            StaffAttendanceRecord.school_id == actor.school_id, StaffAttendanceRecord.id == record_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Staff attendance record not found")
    row.status = body.status
    row.correction_reason = body.reason
    row.corrected_by_user_id = actor.user_id
    row.corrected_at = datetime.now(UTC)
    await db.flush()
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="staff_ops.attendance.corrected",
        target_type="staff_attendance_record",
        target_id=str(row.id),
        reason=body.reason,
    )
    return row


async def list_staff_attendance(
    db: AsyncSession, school_id: uuid.UUID, attendance_date: date | None = None
) -> list[StaffAttendanceRecord]:
    stmt = select(StaffAttendanceRecord).where(StaffAttendanceRecord.school_id == school_id)
    if attendance_date:
        stmt = stmt.where(StaffAttendanceRecord.attendance_date == attendance_date)
    rows = await db.scalars(stmt.order_by(StaffAttendanceRecord.attendance_date.desc()))
    return list(rows)


async def get_or_init_leave_balance(
    db: AsyncSession, school_id: uuid.UUID, staff_id: uuid.UUID, leave_type: str, year: int
) -> StaffLeaveBalance:
    bal = await db.scalar(
        select(StaffLeaveBalance)
        .where(
            StaffLeaveBalance.school_id == school_id,
            StaffLeaveBalance.staff_id == staff_id,
            StaffLeaveBalance.leave_type == leave_type,
            StaffLeaveBalance.year == year,
        )
        .with_for_update()
    )
    if bal is None:
        bal = StaffLeaveBalance(
            school_id=school_id,
            staff_id=staff_id,
            leave_type=leave_type,
            year=year,
            allocated_days=YEARLY_DAYS,
            used_days=0,
        )
        db.add(bal)
        await db.flush()
    return bal


async def leave_balances(
    db: AsyncSession, school_id: uuid.UUID, staff_id: uuid.UUID, year: int
) -> list[s.MyLeaveBalance]:
    """What is left this year. Reading it changes nothing, so a missing row counts as unused."""
    rows = {
        row.leave_type: row
        for row in await db.scalars(
            select(StaffLeaveBalance).where(
                StaffLeaveBalance.school_id == school_id,
                StaffLeaveBalance.staff_id == staff_id,
                StaffLeaveBalance.year == year,
            )
        )
    }
    out = []
    for kind in PAID_TYPES:
        total, used = (rows[kind].allocated_days, rows[kind].used_days) if kind in rows else (YEARLY_DAYS, 0)
        out.append(
            s.MyLeaveBalance(
                leave_type=kind, year=year, allocated_days=total, used_days=used, remaining_days=max(0, total - used)
            )
        )
    return out


async def my_leave(db: AsyncSession, actor: TenantContext, year: int) -> s.MyLeaveOut:
    """The signed-in person's own leave, each with where its approval stands."""
    own = await own_staff_ids(db, actor)
    if not own:
        raise HTTPException(404, "You are not on this school's staff list")
    rows = list(
        await db.scalars(
            select(StaffLeaveRequest)
            .where(StaffLeaveRequest.school_id == actor.school_id, StaffLeaveRequest.staff_id.in_(own))
            .order_by(StaffLeaveRequest.created_at.desc())
        )
    )
    requests = list(
        await db.scalars(
            select(ApprovalRequest)
            .where(
                ApprovalRequest.school_id == actor.school_id,
                ApprovalRequest.target_type == "staff_leave_request",
                ApprovalRequest.target_id.in_([str(row.id) for row in rows]),
            )
            .order_by(ApprovalRequest.created_at)
        )
    )
    shown = await present(db, actor, requests)
    latest = {item.target_id: item for item in shown if item is not None}
    return s.MyLeaveOut(
        approver_chosen=await active_policy(db, actor.school_id, "leave") is not None,
        balances=await leave_balances(db, actor.school_id, own[0], year),
        requests=[
            s.MyLeaveRequestOut(
                **s.StaffLeaveRequestOut.model_validate(row, from_attributes=True).model_dump(),
                approval=latest.get(str(row.id)),
            )
            for row in rows
        ],
    )


async def ask_my_leave(db: AsyncSession, actor: TenantContext, body: s.MyLeaveCreate) -> StaffLeaveRequest:
    own = await own_staff_ids(db, actor)
    if not own:
        raise HTTPException(404, "You are not on this school's staff list")
    return await submit_leave_request(db, actor, s.StaffLeaveRequestCreate(staff_id=own[0], **body.model_dump()))


async def withdraw_my_leave(db: AsyncSession, actor: TenantContext, request_id: uuid.UUID) -> StaffLeaveRequest:
    leave = await get_leave_request(db, actor.school_id, request_id)
    if leave.staff_id not in await own_staff_ids(db, actor):
        raise HTTPException(404, "Leave request not found")
    return await cancel_leave_request(db, actor, request_id, only_waiting=True)


async def submit_leave_request(
    db: AsyncSession, actor: TenantContext, body: s.StaffLeaveRequestCreate
) -> StaffLeaveRequest:
    dates = expand_leave_dates(body.start_date, body.end_date)
    # Locking the staff member makes a double click wait, so the second one finds the first.
    person = await db.scalar(
        select(StaffProfile.id)
        .where(StaffProfile.school_id == actor.school_id, StaffProfile.id == body.staff_id)
        .with_for_update()
    )
    if person is None:
        raise HTTPException(404, "Staff member not found")
    same = await db.scalar(
        select(StaffLeaveRequest.status)
        .where(
            StaffLeaveRequest.school_id == actor.school_id,
            StaffLeaveRequest.staff_id == body.staff_id,
            StaffLeaveRequest.start_date <= body.end_date,
            StaffLeaveRequest.end_date >= body.start_date,
            StaffLeaveRequest.status.in_(("pending", "approved")),
        )
        .limit(1)
    )
    if same is not None:
        said = "already waiting for approval" if same == "pending" else "already approved"
        raise HTTPException(409, f"Leave for some of these dates is {said}")
    if body.leave_type in PAID_TYPES:
        balances = await leave_balances(db, actor.school_id, body.staff_id, body.start_date.year)
        left = next(b.remaining_days for b in balances if b.leave_type == body.leave_type)
        if len(dates) > left:
            raise HTTPException(
                409, f"Only {left} {body.leave_type} leave days are left in {body.start_date.year}. Ask for fewer days or unpaid leave"
            )  # fmt: skip
    req = StaffLeaveRequest(
        school_id=actor.school_id,
        staff_id=body.staff_id,
        leave_type=body.leave_type,
        start_date=body.start_date,
        end_date=body.end_date,
        days_count=len(dates),
        reason=body.reason,
        status="pending",
    )
    db.add(req)
    await db.flush()
    await _audit_leave(db, actor, "requested", req)
    await ask_approval(db, actor, "leave", "staff_leave_request", req.id)
    return req


async def _audit_leave(db: AsyncSession, actor: TenantContext, what: str, req: StaffLeaveRequest) -> None:
    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action=f"staff_ops.leave.{what}",
        target_type="staff_leave_request",
        target_id=str(req.id),
        metadata={"days": req.days_count},
    )


async def reject_leave_request(
    db: AsyncSession, actor: TenantContext, request_id: uuid.UUID
) -> StaffLeaveRequest:
    req = await db.scalar(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == actor.school_id, StaffLeaveRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail="Leave request is not pending")
    req.status = "rejected"
    await db.flush()
    await _audit_leave(db, actor, "rejected", req)
    return req


async def approve_leave_request(
    db: AsyncSession, actor: TenantContext, request_id: uuid.UUID
) -> StaffLeaveRequest:
    sid = actor.school_id
    req = await db.scalar(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == sid, StaffLeaveRequest.id == request_id)
        .with_for_update()
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if req.status != "pending":
        raise HTTPException(status_code=409, detail="Leave request is not pending")

    dates = expand_leave_dates(req.start_date, req.end_date)
    existing_days = list(
        await db.scalars(
            select(StaffLeaveDay).where(
                StaffLeaveDay.school_id == sid,
                StaffLeaveDay.staff_id == req.staff_id,
                StaffLeaveDay.leave_date.in_(dates),
            )
        )
    )
    if existing_days:
        raise HTTPException(
            status_code=409,
            detail="Overlapping approved leave already consumes one or more requested dates",
        )

    bal = await get_or_init_leave_balance(db, sid, req.staff_id, req.leave_type, req.start_date.year)
    if bal.used_days + len(dates) > bal.allocated_days and req.leave_type != "unpaid":
        raise HTTPException(status_code=409, detail="Insufficient staff leave balance")

    bal.used_days += len(dates)
    for d in dates:
        db.add(
            StaffLeaveDay(
                school_id=sid,
                staff_id=req.staff_id,
                leave_request_id=req.id,
                leave_date=d,
            )
        )
        att = await db.scalar(
            select(StaffAttendanceRecord).where(
                StaffAttendanceRecord.school_id == sid,
                StaffAttendanceRecord.staff_id == req.staff_id,
                StaffAttendanceRecord.attendance_date == d,
            )
        )
        if att is None:
            db.add(
                StaffAttendanceRecord(
                    school_id=sid,
                    staff_id=req.staff_id,
                    attendance_date=d,
                    status="on_leave",
                    recorded_by_user_id=actor.user_id,
                )
            )
        else:
            att.status = "on_leave"

    req.status = "approved"
    req.approved_by_user_id = actor.user_id
    await db.flush()
    await _audit_leave(db, actor, "approved", req)
    return req


async def cancel_leave_request(
    db: AsyncSession, actor: TenantContext, request_id: uuid.UUID, *, only_waiting: bool = False
) -> StaffLeaveRequest:
    sid = actor.school_id
    await withdraw_request(db, actor, "staff_leave_request", request_id, "The leave was cancelled")
    req = await db.scalar(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == sid, StaffLeaveRequest.id == request_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    if only_waiting and req.status != "pending":
        raise HTTPException(status_code=409, detail=f"This leave is already {req.status}")
    if req.status == "approved":
        bal = await get_or_init_leave_balance(db, sid, req.staff_id, req.leave_type, req.start_date.year)
        bal.used_days = max(0, bal.used_days - req.days_count)
        await db.execute(
            delete(StaffLeaveDay).where(
                StaffLeaveDay.school_id == sid, StaffLeaveDay.leave_request_id == req.id
            )
        )
    req.status = "cancelled"
    await db.flush()
    await _audit_leave(db, actor, "cancelled", req)
    return req


async def get_leave_request(db: AsyncSession, school_id: uuid.UUID, request_id: uuid.UUID) -> StaffLeaveRequest:
    req = await db.scalar(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == school_id, StaffLeaveRequest.id == request_id)
        .execution_options(populate_existing=True)
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Leave request not found")
    return req


async def list_leave_requests(db: AsyncSession, school_id: uuid.UUID) -> list[StaffLeaveRequest]:
    rows = await db.scalars(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == school_id)
        .order_by(StaffLeaveRequest.created_at.desc())
    )
    return list(rows)
