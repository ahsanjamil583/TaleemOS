import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.tenancy import TenantContext
from app.modules.staff_ops import schemas as s
from app.modules.staff_ops.models import (
    StaffAttendanceRecord,
    StaffLeaveBalance,
    StaffLeaveDay,
    StaffLeaveRequest,
)


def expand_leave_dates(start_date: date, end_date: date) -> list[date]:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date must be >= start_date")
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
            allocated_days=12,
            used_days=0,
        )
        db.add(bal)
        await db.flush()
    return bal


async def submit_leave_request(
    db: AsyncSession, actor: TenantContext, body: s.StaffLeaveRequestCreate
) -> StaffLeaveRequest:
    dates = expand_leave_dates(body.start_date, body.end_date)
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
    await record_audit_event(
        db,
        school_id=sid,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="staff_ops.leave.approved",
        target_type="staff_leave_request",
        target_id=str(req.id),
        metadata={"days": len(dates)},
    )
    return req


async def cancel_leave_request(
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
    return req


async def list_leave_requests(db: AsyncSession, school_id: uuid.UUID) -> list[StaffLeaveRequest]:
    rows = await db.scalars(
        select(StaffLeaveRequest)
        .where(StaffLeaveRequest.school_id == school_id)
        .order_by(StaffLeaveRequest.created_at.desc())
    )
    return list(rows)
