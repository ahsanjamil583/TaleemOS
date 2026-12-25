import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.dashboards import schemas as s
from app.modules.dashboards import service
from app.modules.tenancy.models import RoleGrant, RolePermission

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
    return await service.get_owner_overview(db, actor.school_id, period_key, campus_id=campus_id)


@router.get("/reception", response_model=s.ReceptionQueueOut)
async def get_reception_queue(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.get_reception_queue(db, actor.school_id)


@router.get("/accounts", response_model=s.AccountsQueueOut)
async def get_accounts_queue(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("fees.collect")),
):
    db, actor = tenant_db
    return await service.get_accounts_queue(db, actor.school_id, period_key)


@router.get("/campus-compare", response_model=s.OwnerOverviewOut)
async def compare_campuses(
    period_key: str = Query(default_factory=lambda: date.today().strftime("%Y-%m")),
    campus_id: uuid.UUID | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    grants = list(
        await db.scalars(
            select(RoleGrant.campus_id)
            .join(RolePermission, RolePermission.role_id == RoleGrant.role_id)
            .where(
                RoleGrant.school_id == actor.school_id,
                RoleGrant.membership_id == actor.membership_id,
                RolePermission.permission_key == "records.export",
            )
        )
    )
    has_school_wide = any(cid is None for cid in grants)
    allowed_campuses = {cid for cid in grants if cid is not None}
    if not has_school_wide:
        if campus_id is not None and campus_id not in allowed_campuses:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Campus-scoped user cannot view or export another campus",
            )
        if campus_id is None and len(allowed_campuses) == 1:
            campus_id = next(iter(allowed_campuses))
    return await service.get_owner_overview(db, actor.school_id, period_key, campus_id=campus_id)
