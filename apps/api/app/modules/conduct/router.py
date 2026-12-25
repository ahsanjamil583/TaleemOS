import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.conduct import schemas as s
from app.modules.conduct import service

router = APIRouter(prefix="/schools/{school_id}", tags=["conduct"])


@router.post("/conduct/cases", response_model=s.ConductCaseRestrictedOut)
async def create_conduct_case(
    body: s.ConductCaseCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await service.create_conduct_case(db, actor, body)
    await db.commit()
    return s.ConductCaseRestrictedOut(
        id=row.id,
        student_id=row.student_id,
        incident_date=row.incident_date,
        category=row.category,
        private_narrative=row.private_narrative,
        guardian_summary=row.guardian_summary,
        share_with_guardian=row.share_with_guardian,
        status=row.status,
        created_at=row.created_at,
        actions=[],
    )


@router.get("/conduct/cases", response_model=list[s.ConductCaseRestrictedOut])
async def list_conduct_cases(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.list_restricted_cases(db, actor)


@router.post("/conduct/cases/{case_id}/actions", response_model=s.ConductActionOut)
async def add_conduct_action(
    case_id: uuid.UUID,
    body: s.ConductActionCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    row = await service.add_conduct_action(db, actor, case_id, body)
    await db.commit()
    return row


@router.get(
    "/family/children/{student_id}/conduct",
    response_model=list[s.ConductCaseGuardianOut],
)
async def list_guardian_conduct(
    student_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
):
    db, actor = tenant_db
    return await service.list_guardian_conduct_summaries(db, actor, student_id)
