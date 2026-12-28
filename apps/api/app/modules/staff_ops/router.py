import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission, writable
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.approvals.decisions import decide_record
from app.modules.payroll.service import own_staff_ids
from app.modules.staff_ops import schemas as s
from app.modules.staff_ops import service

router = APIRouter(prefix="/schools/{school_id}/staff-ops", tags=["staff-ops"])


@router.post("/attendance", response_model=s.StaffAttendanceOut)
async def record_staff_attendance(
    body: s.StaffAttendanceCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    row = await service.record_staff_attendance(db, actor, body)
    await db.commit()
    return row


@router.get("/attendance/day", response_model=s.StaffDayOut)
async def get_staff_day(
    attendance_date: date | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.staff_day(db, actor, attendance_date)


@router.post("/attendance/bulk", response_model=list[s.StaffAttendanceOut])
async def mark_staff_attendance(
    body: s.StaffAttendanceBulk,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    return await service.mark_staff_attendance(db, actor, body.attendance_date, body.entries)


@router.post("/attendance/{record_id}/correct", response_model=s.StaffAttendanceOut)
async def correct_staff_attendance(
    record_id: uuid.UUID,
    body: s.StaffAttendanceCorrectRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("attendance.correct")),
):
    db, actor = tenant_db
    row = await service.correct_staff_attendance(db, actor, record_id, body)
    await db.commit()
    return row


@router.get("/attendance", response_model=list[s.StaffAttendanceOut])
async def list_staff_attendance(
    attendance_date: date | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_staff_attendance(db, actor, attendance_date=attendance_date)


@router.get("/leave-balances", response_model=s.StaffLeaveBalanceOut)
async def get_leave_balance(
    staff_id: uuid.UUID,
    leave_type: str = "casual",
    year: int | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    await service.require_staff(db, actor, staff_id, "staff.read")
    bal = await service.get_or_init_leave_balance(
        db, actor.school_id, staff_id, leave_type, year or date.today().year
    )
    await db.commit()
    return s.StaffLeaveBalanceOut(
        id=bal.id,
        staff_id=bal.staff_id,
        leave_type=bal.leave_type,
        year=bal.year,
        allocated_days=bal.allocated_days,
        used_days=bal.used_days,
        remaining_days=max(0, bal.allocated_days - bal.used_days),
    )


@router.get("/leave-balances/all", response_model=list[s.StaffBalancesRow])
async def list_leave_balances(
    year: int | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.staff_balances(db, actor, year or date.today().year)


@router.get("/my-leave", response_model=s.MyLeaveOut, operation_id="getMyLeave")
async def get_my_leave(year: int | None = None, tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db)):
    db, actor = tenant_db
    return await service.my_leave(db, actor, year or date.today().year)


@router.post("/my-leave", response_model=s.StaffLeaveRequestOut, status_code=201, operation_id="requestMyLeave")
async def request_my_leave(
    body: s.MyLeaveCreate, tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db)
):
    db, actor = tenant_db
    await writable(db, actor.school_id)
    return await service.ask_my_leave(db, actor, body)


@router.post("/my-leave/{request_id}/withdraw", response_model=s.StaffLeaveRequestOut, operation_id="withdrawMyLeave")
async def withdraw_my_leave(
    request_id: uuid.UUID, tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db)
):
    db, actor = tenant_db
    await writable(db, actor.school_id)
    return await service.withdraw_my_leave(db, actor, request_id)


@router.post("/leave-requests", response_model=s.StaffLeaveRequestOut)
async def submit_leave_request(
    body: s.StaffLeaveRequestCreate,
    # For someone else. Everyone asks for their own through /my-leave.
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    await service.require_staff(db, actor, body.staff_id, "staff.manage")
    row = await service.submit_leave_request(db, actor, body)
    await db.commit()
    return row


@router.get("/leave-requests", response_model=list[s.StaffLeaveRow])
async def list_leave_requests(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_leave_requests(db, actor)


@router.post("/leave-requests/{request_id}/approve", response_model=s.StaffLeaveRequestOut)
async def approve_leave_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    leave = await service.get_leave_request(db, actor.school_id, request_id)
    await service.require_staff(db, actor, leave.staff_id, "staff.manage")
    if not await decide_record(db, actor, "staff_leave_request", request_id, True):
        # No approval rule: the school's managers decide, but never on their own leave.
        if leave.staff_id in await own_staff_ids(db, actor):
            raise HTTPException(403, "This is your own leave, so someone else must approve it")
        await service.approve_leave_request(db, actor, request_id)
    row = await service.get_leave_request(db, actor.school_id, request_id)
    await db.commit()
    return row


@router.post("/leave-requests/{request_id}/cancel", response_model=s.StaffLeaveRequestOut)
async def cancel_leave_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    leave = await service.get_leave_request(db, actor.school_id, request_id)
    await service.require_staff(db, actor, leave.staff_id, "staff.manage")
    row = await service.cancel_leave_request(db, actor, request_id)
    await db.commit()
    return row
