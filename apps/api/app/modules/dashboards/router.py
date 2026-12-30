import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import campuses_in_scope, has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.dashboards import schemas as s
from app.modules.dashboards import service

router = APIRouter(prefix="/schools/{school_id}/dashboards", tags=["dashboards"])


@router.get("/owner", response_model=s.OwnerOverviewOut)
async def get_owner_overview(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    campus_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "records.export")
        or await has_permission(db, actor, "setup.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner overview requires records.export or setup.manage permission",
        )
    if not (await has_permission(db, actor, "records.export", require_school_wide=True)
            or await has_permission(db, actor, "setup.manage", require_school_wide=True)):
        allowed = (await campuses_in_scope(db, actor, "records.export") or set()) | (
            await campuses_in_scope(db, actor, "setup.manage") or set())
        if campus_id is None and len(allowed) == 1:
            campus_id = next(iter(allowed))
        if campus_id not in allowed:
            raise HTTPException(403, "Select an authorized campus")
    return await service.get_owner_overview(db, actor.school_id, period_key, campus_id=campus_id)


@router.get("/reception", response_model=s.ReceptionQueueOut)
async def get_reception_queue(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    if not (
        await has_permission(db, actor, "students.manage")
        or await has_permission(db, actor, "guardians.verify")
        or await has_permission(db, actor, "setup.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reception queue requires students.manage, guardians.verify, or setup.manage permission",
        )
    return await service.get_reception_queue(db, actor.school_id)


@router.get("/teacher", response_model=s.TeacherDashboardOut)
async def get_teacher_dashboard(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.get_teacher_dashboard(db, actor)


@router.get("/accounts", response_model=s.AccountsQueueOut)
async def get_accounts_queue(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.get_accounts_queue(db, actor.school_id, period_key, allowed=await campuses_in_scope(db, actor, "fees.collect"))


@router.get("/campus-compare", response_model=s.OwnerOverviewOut)
async def compare_campuses(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    campus_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    allowed = await campuses_in_scope(db, actor, "records.export")
    if allowed is not None:
        if campus_id is None and len(allowed) == 1:
            campus_id = next(iter(allowed))
        if campus_id not in allowed:
            raise HTTPException(403, "Select an authorized campus")
    return await service.get_owner_overview(db, actor.school_id, period_key, campus_id=campus_id)
