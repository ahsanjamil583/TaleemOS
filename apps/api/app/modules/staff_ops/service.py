import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.policy import campuses_in_scope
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
from app.modules.students.models import school_day


# Days a year for each type of leave, until the school sets another number.
YEARLY_DAYS = 12
PAID_TYPES = ("casual", "sick", "earned")
# Marks an absence that became leave on approval, so cancelling the leave can turn it back.
LEAVE_APPROVED = "Leave was approved for this day"


async def staff_in_scope(db: AsyncSession, actor: TenantContext, permission: str):
    """Limits a StaffProfile query to the people this person may see or manage."""
    campuses = await campuses_in_scope(db, actor, permission)
    mine = StaffProfile.school_id == actor.school_id
    # Staff without a campus of their own belong to every campus.
    return mine if campuses is None else mine & or_(
        StaffProfile.campus_id.is_(None), StaffProfile.campus_id.in_(campuses)
    )


async def require_staff(db: AsyncSession, actor: TenantContext, staff_id: uuid.UUID, permission: str) -> None:
    person = await db.scalar(
        select(StaffProfile.id).where(StaffProfile.id == staff_id, await staff_in_scope(db, actor, permission))
    )
    if person is None:
        raise HTTPException(404, "Staff member not found")


async def away_on(db: AsyncSession, school_id: uuid.UUID, day: date) -> dict[uuid.UUID, str]:
    """Who is not at school that day: approved leave, unless the attendance taken says otherwise."""
    away = {
        staff_id: "on_leave"
        for staff_id in await db.scalars(
            select(StaffLeaveDay.staff_id).where(StaffLeaveDay.school_id == school_id, StaffLeaveDay.leave_date == day)
        )
    }
    for staff_id, status in await db.execute(
        select(StaffAttendanceRecord.staff_id, StaffAttendanceRecord.status).where(
            StaffAttendanceRecord.school_id == school_id,
            StaffAttendanceRecord.attendance_date == day,
            StaffAttendanceRecord.attendance_date <= school_day(school_id),
        )
    ):
        if status in ("absent", "on_leave"):
            away[staff_id] = status
        else:
            away.pop(staff_id, None)
    return away


def expand_leave_dates(start_date: date, end_date: date) -> list[date]:
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="The last day cannot be before the first day")
    if (end_date - start_date).days >= 366:
        raise HTTPException(status_code=422, detail="Leave cannot be longer than one year")
    days = (end_date - start_date).days + 1
    return [start_date + timedelta(days=i) for i in range(days)]


async def _leave_types_on(db: AsyncSession, school_id: uuid.UUID, day: date) -> dict[uuid.UUID, str]:
    rows = await db.execute(
        select(StaffLeaveDay.staff_id, StaffLeaveRequest.leave_type)
        .join(StaffLeaveRequest, StaffLeaveRequest.id == StaffLeaveDay.leave_request_id)
        .where(StaffLeaveDay.school_id == school_id, StaffLeaveDay.leave_date == day)
    )
    return {staff_id: kind for staff_id, kind in rows}


async def staff_day(db: AsyncSession, actor: TenantContext, day: date | None) -> s.StaffDayOut:
    """Everyone on the staff list with what was marked that day, and approved leave beside it."""
    sid = actor.school_id
    today = await db.scalar(select(school_day(sid)))
    day = day or today
    records = {}
    # Approving leave used to write attendance ahead of time. Those days have not happened yet.
    if day <= today:
        records = {
            row.staff_id: row
            for row in await db.scalars(
                select(StaffAttendanceRecord).where(
                    StaffAttendanceRecord.school_id == sid, StaffAttendanceRecord.attendance_date == day
                )
            )
        }
    leave = await _leave_types_on(db, sid, day)
    people = await db.scalars(
        select(StaffProfile)
        .where(
            await staff_in_scope(db, actor, "staff.read"),
            or_(StaffProfile.status == "active", StaffProfile.id.in_(list(records))),
        )
        .order_by(StaffProfile.full_name, StaffProfile.id)
    )
    return s.StaffDayOut(
        today=today,
        attendance_date=day,
        rows=[
            s.StaffDayRow(
                staff_id=person.id,
                full_name=person.full_name,
                designation=person.designation,
                record=s.StaffAttendanceOut.model_validate(records[person.id], from_attributes=True)
                if person.id in records
                else None,
                leave_type=leave.get(person.id),
            )
            for person in people
        ],
    )


async def record_staff_attendance(
    db: AsyncSession, actor: TenantContext, body: s.StaffAttendanceCreate
) -> StaffAttendanceRecord:
    entry = s.StaffAttendanceMark(staff_id=body.staff_id, status=body.status)
    rows = await mark_staff_attendance(db, actor, body.attendance_date, [entry], check_in_at=body.check_in_at)
    return rows[0]


async def mark_staff_attendance(
    db: AsyncSession,
    actor: TenantContext,
    day: date,
    entries: list[s.StaffAttendanceMark],
    *,
    check_in_at: datetime | None = None,
) -> list[StaffAttendanceRecord]:
    """Mark people for one day, all or nobody. A different mark already saved needs a correction instead."""
    sid = actor.school_id
    today = await db.scalar(select(school_day(sid)))
    if day > today:
        raise HTTPException(422, "Attendance cannot be marked for a day that has not come yet")
    wanted = {entry.staff_id: entry.status for entry in entries}
    if len(wanted) != len(entries):
        raise HTTPException(422, "The same person is listed twice")
    # Two people saving the same day wait for each other, so nobody is marked twice.
    await db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"staff-attendance:{sid}:{day}", 0))))
    names = {
        staff_id: name
        for staff_id, name in await db.execute(
            select(StaffProfile.id, StaffProfile.full_name).where(
                await staff_in_scope(db, actor, "staff.manage"),
                StaffProfile.id.in_(list(wanted)),
                StaffProfile.status == "active",
            )
        )
    }
    if len(names) != len(wanted):
        raise HTTPException(404, "Someone on this list is not on your active staff list")
    leave = await _leave_types_on(db, sid, day)
    unapproved = sorted(names[i] for i, status in wanted.items() if status == "on_leave" and i not in leave)
    if unapproved:
        raise HTTPException(422, f"No approved leave on this day for {', '.join(unapproved)}")
    saved = {
        row.staff_id: row
        for row in await db.scalars(
            select(StaffAttendanceRecord).where(
                StaffAttendanceRecord.school_id == sid,
                StaffAttendanceRecord.attendance_date == day,
                StaffAttendanceRecord.staff_id.in_(list(wanted)),
            )
        )
    }
    different = sorted(names[i] for i, row in saved.items() if row.status != wanted[i])
    if different:
        raise HTTPException(409, f"Already marked differently: {', '.join(different)}. Correct the saved mark instead")
    new = {i: status for i, status in wanted.items() if i not in saved}
    for staff_id, status in new.items():
        came = status in ("present", "late")
        saved[staff_id] = StaffAttendanceRecord(
            school_id=sid,
            staff_id=staff_id,
            attendance_date=day,
            status=status,
            # For an earlier day nobody knows the time any more.
            check_in_at=(check_in_at or (datetime.now(UTC) if day == today else None)) if came else None,
            recorded_by_user_id=actor.user_id,
        )
        db.add(saved[staff_id])
    await db.flush()
    if new:
        await record_audit_event(
            db,
            school_id=sid,
            actor_user_id=actor.user_id,
            actor_context=actor.context_type,
            action="staff_ops.attendance.recorded",
            target_type="staff_attendance_day",
            target_id=day.isoformat(),
            metadata={"marks": {str(i): status for i, status in new.items()}},
        )
    return [saved[entry.staff_id] for entry in entries]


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
    await require_staff(db, actor, row.staff_id, "attendance.correct")
    if row.attendance_date > await db.scalar(select(school_day(actor.school_id))):
        raise HTTPException(422, "This day has not come yet")
    if body.status == "on_leave" and row.staff_id not in await _leave_types_on(
        db, actor.school_id, row.attendance_date
    ):
        raise HTTPException(422, "There is no approved leave for this person on this day")
    before = row.status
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
        metadata={"from": before, "to": row.status, "date": row.attendance_date.isoformat()},
    )
    return row


async def list_staff_attendance(
    db: AsyncSession, actor: TenantContext, attendance_date: date | None = None
) -> list[StaffAttendanceRecord]:
    stmt = select(StaffAttendanceRecord).where(
        StaffAttendanceRecord.school_id == actor.school_id,
        StaffAttendanceRecord.attendance_date <= school_day(actor.school_id),
        StaffAttendanceRecord.staff_id.in_(
            select(StaffProfile.id).where(await staff_in_scope(db, actor, "staff.read"))
        ),
    )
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


async def balances_of(
    db: AsyncSession, school_id: uuid.UUID, staff_ids: list[uuid.UUID], year: int
) -> dict[uuid.UUID, list[s.MyLeaveBalance]]:
    """What is left this year. Reading it changes nothing, so a missing row counts as unused."""
    rows = {
        (row.staff_id, row.leave_type): (row.allocated_days, row.used_days)
        for row in await db.scalars(
            select(StaffLeaveBalance).where(
                StaffLeaveBalance.school_id == school_id,
                StaffLeaveBalance.staff_id.in_(staff_ids),
                StaffLeaveBalance.year == year,
            )
        )
    }
    out: dict[uuid.UUID, list[s.MyLeaveBalance]] = {}
    for staff_id in staff_ids:
        out[staff_id] = []
        for kind in PAID_TYPES:
            total, used = rows.get((staff_id, kind), (YEARLY_DAYS, 0))
            out[staff_id].append(
                s.MyLeaveBalance(
                    leave_type=kind, year=year, allocated_days=total, used_days=used, remaining_days=max(0, total - used)
                )
            )
    return out


async def leave_balances(
    db: AsyncSession, school_id: uuid.UUID, staff_id: uuid.UUID, year: int
) -> list[s.MyLeaveBalance]:
    return (await balances_of(db, school_id, [staff_id], year))[staff_id]


async def staff_balances(db: AsyncSession, actor: TenantContext, year: int) -> list[s.StaffBalancesRow]:
    people = list(
        await db.scalars(
            select(StaffProfile)
            .where(await staff_in_scope(db, actor, "staff.read"), StaffProfile.status == "active")
            .order_by(StaffProfile.full_name, StaffProfile.id)
        )
    )
    balances = await balances_of(db, actor.school_id, [p.id for p in people], year)
    return [
        s.StaffBalancesRow(
            staff_id=p.id, full_name=p.full_name, designation=p.designation, balances=balances[p.id]
        )
        for p in people
    ]


async def _approvals_of(
    db: AsyncSession, actor: TenantContext, leaves: list[StaffLeaveRequest]
) -> dict[str, s.ApprovalRequestSummary]:
    """Where the approval of each leave stands, by leave id."""
    requests = list(
        await db.scalars(
            select(ApprovalRequest)
            .where(
                ApprovalRequest.school_id == actor.school_id,
                ApprovalRequest.target_type == "staff_leave_request",
                ApprovalRequest.target_id.in_([str(row.id) for row in leaves]),
            )
            .order_by(ApprovalRequest.created_at)
        )
    )
    return {item.target_id: item for item in await present(db, actor, requests) if item is not None}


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
    latest = await _approvals_of(db, actor, rows)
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
    db.add_all(
        StaffLeaveDay(school_id=sid, staff_id=req.staff_id, leave_request_id=req.id, leave_date=d) for d in dates
    )
    # Leave is a plan, so it writes no attendance. Only a day already marked absent becomes leave.
    await db.execute(
        update(StaffAttendanceRecord)
        .where(
            StaffAttendanceRecord.school_id == sid,
            StaffAttendanceRecord.staff_id == req.staff_id,
            StaffAttendanceRecord.attendance_date.in_(dates),
            StaffAttendanceRecord.status == "absent",
        )
        .values(
            status="on_leave",
            correction_reason=LEAVE_APPROVED,
            corrected_by_user_id=actor.user_id,
            corrected_at=datetime.now(UTC),
        )
    )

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
    if req.status in ("cancelled", "rejected"):
        raise HTTPException(status_code=409, detail=f"This leave is already {req.status}")
    if req.status == "approved":
        bal = await get_or_init_leave_balance(db, sid, req.staff_id, req.leave_type, req.start_date.year)
        bal.used_days = max(0, bal.used_days - req.days_count)
        await db.execute(
            delete(StaffLeaveDay).where(
                StaffLeaveDay.school_id == sid, StaffLeaveDay.leave_request_id == req.id
            )
        )
        marked = (
            StaffAttendanceRecord.school_id == sid,
            StaffAttendanceRecord.staff_id == req.staff_id,
            StaffAttendanceRecord.attendance_date.between(req.start_date, req.end_date),
            StaffAttendanceRecord.status == "on_leave",
        )
        await db.execute(
            update(StaffAttendanceRecord)
            .where(*marked, StaffAttendanceRecord.correction_reason == LEAVE_APPROVED)
            .values(status="absent", correction_reason="The leave was cancelled", corrected_by_user_id=actor.user_id)
        )
        # From today on, "on leave" no longer holds and the day is marked again when it comes.
        await db.execute(
            delete(StaffAttendanceRecord).where(
                *marked, StaffAttendanceRecord.attendance_date >= school_day(sid)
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


async def list_leave_requests(db: AsyncSession, actor: TenantContext) -> list[s.StaffLeaveRow]:
    rows = (
        await db.execute(
            select(StaffLeaveRequest, StaffProfile.full_name)
            .join(StaffProfile, StaffProfile.id == StaffLeaveRequest.staff_id)
            .where(StaffLeaveRequest.school_id == actor.school_id, await staff_in_scope(db, actor, "staff.read"))
            .order_by(StaffLeaveRequest.created_at.desc())
        )
    ).all()
    approvals = await _approvals_of(db, actor, [row for row, _ in rows if row.status == "pending"])
    return [
        s.StaffLeaveRow(
            **s.StaffLeaveRequestOut.model_validate(row, from_attributes=True).model_dump(),
            staff_name=name,
            approval=approvals.get(str(row.id)),
        )
        for row, name in rows
    ]
