import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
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
    return await service.list_staff_attendance(db, actor.school_id, attendance_date=attendance_date)


@router.get("/leave-balances", response_model=s.StaffLeaveBalanceOut)
async def get_leave_balance(
    staff_id: uuid.UUID,
    leave_type: str = "casual",
    year: int = 2026,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    bal = await service.get_or_init_leave_balance(db, actor.school_id, staff_id, leave_type, year)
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


@router.post("/leave-requests", response_model=s.StaffLeaveRequestOut)
async def submit_leave_request(
    body: s.StaffLeaveRequestCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    row = await service.submit_leave_request(db, actor, body)
    await db.commit()
    return row


@router.get("/leave-requests", response_model=list[s.StaffLeaveRequestOut])
async def list_leave_requests(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_leave_requests(db, actor.school_id)


@router.post("/leave-requests/{request_id}/approve", response_model=s.StaffLeaveRequestOut)
async def approve_leave_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    row = await service.approve_leave_request(db, actor, request_id)
    await db.commit()
    return row


@router.post("/leave-requests/{request_id}/cancel", response_model=s.StaffLeaveRequestOut)
async def cancel_leave_request(
    request_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    row = await service.cancel_leave_request(db, actor, request_id)
    await db.commit()
    return row
