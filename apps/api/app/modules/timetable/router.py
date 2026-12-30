import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.timetable import schemas as s
from app.modules.timetable import service
from app.modules.timetable.models import CoverAssignment

router = APIRouter(prefix="/schools/{school_id}/timetable", tags=["timetable"])


@router.post("/rooms", response_model=s.RoomOut)
async def create_room(
    body: s.RoomCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_room(db, actor, body)
    await db.commit()
    return row


@router.delete("/rooms/{room_id}", status_code=204)
async def delete_room(
    room_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.delete_room(db, actor, room_id)
    await db.commit()


@router.get("/rooms", response_model=list[s.RoomOut])
async def list_rooms(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    from app.core.policy import campuses_in_scope

    allowed = await campuses_in_scope(db, actor, "staff.read")
    return [r for r in await service.list_rooms(db, actor.school_id)
            if allowed is None or r.campus_id is None or r.campus_id in allowed]


@router.post("/periods", response_model=s.PeriodOut)
async def create_period(
    body: s.PeriodCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_period(db, actor, body)
    await db.commit()
    return row


@router.put("/periods/{period_id}", response_model=s.PeriodOut)
async def update_period(
    period_id: uuid.UUID,
    body: s.PeriodCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.update_period(db, actor, period_id, body)
    await db.commit()
    return row


@router.delete("/periods/{period_id}", status_code=204)
async def delete_period(
    period_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.delete_period(db, actor, period_id)
    await db.commit()


@router.get("/periods", response_model=list[s.PeriodOut])
async def list_periods(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_periods(db, actor.school_id)


@router.post("/slots", response_model=s.TimetableSlotOut)
async def publish_timetable_slot(
    body: s.TimetableSlotCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.publish_timetable_slot(db, actor, body)
    await db.commit()
    return row


@router.post("/slots/weekly", response_model=list[s.TimetableSlotOut], status_code=201)
async def publish_weekly_slots(
    body: s.WeeklySlotCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    rows = await service.publish_weekly_slots(db, actor, body)
    await db.commit()
    return rows


@router.put("/slots/{slot_id}", response_model=s.TimetableSlotOut)
async def update_timetable_slot(
    slot_id: uuid.UUID,
    body: s.TimetableSlotUpdate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.update_timetable_slot(db, actor, slot_id, body)
    await db.commit()
    return row


@router.delete("/slots/{slot_id}", status_code=204)
async def remove_timetable_slot(
    slot_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    await service.remove_timetable_slot(db, actor, slot_id)
    await db.commit()


@router.get("/mine", response_model=s.TeacherTimetableOut)
async def get_own_timetable(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    """A teacher's own timetable. The whole-school list needs staff.read."""
    db, actor = tenant_db
    if actor.context_type != "staff":
        raise HTTPException(status_code=403, detail="Staff context required")
    return await service.get_own_timetable(db, actor)


@router.get("/slots", response_model=list[s.TimetableSlotOut])
async def list_timetable_slots(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_timetable_slots(db, actor.school_id)


@router.post("/covers", response_model=s.CoverAssignmentOut)
async def assign_cover(
    body: s.CoverAssignRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    row = await service.assign_cover(db, actor, body)
    await db.commit()
    return row


@router.get("/covers/day", response_model=s.CoverDayOut)
async def get_cover_day(
    cover_date: date | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.cover_day(db, actor, cover_date)


@router.get("/covers", response_model=list[s.CoverRow])
async def list_covers(
    from_date: date | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    return await service.list_covers(db, actor, from_date)


@router.post("/covers/{cover_id}/cancel", response_model=s.CoverAssignmentOut)
async def cancel_cover(
    cover_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.manage")),
):
    db, actor = tenant_db
    row = await service.cancel_cover(db, actor, cover_id)
    await db.commit()
    return row


@router.get("/covers/{cover_id}/access")
async def check_cover_access(
    cover_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("staff.read")),
):
    db, actor = tenant_db
    cover = await db.scalar(
        select(CoverAssignment).where(
            CoverAssignment.school_id == actor.school_id, CoverAssignment.id == cover_id
        )
    )
    if cover is None:
        raise HTTPException(status_code=404, detail="Cover assignment not found")
    if not service.has_active_cover_access(cover):
        raise HTTPException(status_code=403, detail="Substitute cover access has ended or been revoked")
    return {"active": True, "cover_id": str(cover.id)}


@router.post("/drafts/generate", response_model=s.ScheduleDraftOut)
async def generate_schedule_draft(
    body: s.ScheduleGenerateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.generate_schedule_draft(db, actor, body)
    await db.commit()
    return out


@router.post("/drafts/{draft_run_id}/publish", response_model=s.ScheduleDraftOut)
async def publish_schedule_draft(
    draft_run_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.publish_schedule_draft(db, actor, draft_run_id)
    await db.commit()
    return out
