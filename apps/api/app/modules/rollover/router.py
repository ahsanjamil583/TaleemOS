import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
from app.modules.rollover import schemas as s
from app.modules.rollover import service

router = APIRouter(prefix="/schools/{school_id}/rollovers", tags=["rollover"])


@router.post("/preview", response_model=s.RolloverBatchOut)
async def preview_rollover_batch(
    body: s.RolloverPreviewRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.preview_rollover_batch(db, actor, body)
    await db.commit()
    return out


@router.get("", response_model=list[s.RolloverBatchOut])
async def list_rollover_batches(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    return await service.list_rollover_batches(db, actor.school_id)


@router.post("/{batch_id}/commit", response_model=s.RolloverBatchOut)
async def commit_rollover_batch(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.commit_rollover_batch(db, actor, batch_id)
    await db.commit()
    return out


@router.post("/{batch_id}/reverse", response_model=s.RolloverBatchOut)
async def reverse_rollover_batch(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    out = await service.reverse_rollover_batch(db, actor, batch_id)
    await db.commit()
    return out
