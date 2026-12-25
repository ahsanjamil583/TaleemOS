from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
from app.modules.tenancy.models import Campus
from app.modules.tenancy.schemas import CampusSummary

router = APIRouter(prefix="/schools/{school_id}", tags=["tenancy"])


@router.get(
    "/campuses",
    response_model=list[CampusSummary],
    operation_id="listSchoolCampuses",
)
async def list_school_campuses(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("campuses.read")),
) -> list[CampusSummary]:
    session, tenant = tenant_db
    rows = await session.scalars(
        select(Campus)
        .where(Campus.school_id == tenant.school_id)
        .order_by(Campus.code.asc(), Campus.id.asc())
    )
    return [CampusSummary.model_validate(row) for row in rows]
