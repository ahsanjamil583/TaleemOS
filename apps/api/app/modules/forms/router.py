import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
from app.modules.forms import schemas as s
from app.modules.forms import service

router = APIRouter(prefix="/schools/{school_id}/forms", tags=["forms-and-reports"])


@router.post("/definitions", response_model=s.CustomFormOut)
async def create_form_version(
    body: s.CustomFormCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_form_version(db, actor, body)
    await db.commit()
    return row


@router.get("/definitions", response_model=list[s.CustomFormOut])
async def list_forms(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_forms(db, actor.school_id)


@router.post("/definitions/{form_id}/submit", response_model=s.FormSubmissionOut)
async def submit_form(
    form_id: uuid.UUID,
    body: s.FormSubmitRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    row = await service.submit_form(db, actor, form_id, body)
    await db.commit()
    return row


@router.get("/submissions", response_model=list[s.FormSubmissionOut])
async def list_submissions(
    form_key: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_submissions(db, actor.school_id, form_key=form_key)


@router.post("/reports/run", response_model=s.SafeReportOut)
async def run_safe_report(
    body: s.SafeReportRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("records.export")),
):
    db, actor = tenant_db
    return await service.run_safe_custom_report(db, actor, body)
