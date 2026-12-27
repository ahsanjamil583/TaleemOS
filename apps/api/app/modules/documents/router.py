import uuid

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import require_permission
from app.core.tenancy import TenantContext
from app.modules.documents import schemas as s
from app.modules.documents import service

router = APIRouter(prefix="/schools/{school_id}/documents", tags=["documents"])


@router.post("/templates", response_model=s.PrintTemplateOut)
async def create_print_template(
    body: s.PrintTemplateCreate,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    row = await service.create_print_template(db, actor, body)
    await db.commit()
    return row


@router.post(
    "/templates/preview",
    response_class=Response,
    responses={200: {"content": {"image/png": {}}}},
    operation_id="previewPrintTemplate",
)
async def preview_print_template(
    body: s.DocumentDesignPreviewRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
):
    db, actor = tenant_db
    return Response(content=await service.preview_template(db, actor, body), media_type="image/png")


@router.get("/templates", response_model=list[s.PrintTemplateOut])
async def list_print_templates(
    doc_type: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_print_templates(db, actor.school_id, doc_type=doc_type)


@router.post("/id-cards/batch", response_model=list[s.IssuedDocumentOut])
async def issue_id_card_batch(
    body: s.IdCardBatchRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    rows = await service.issue_id_card_batch(db, actor, body)
    await db.commit()
    return rows


@router.post("/certificates", response_model=s.IssuedDocumentOut)
async def issue_certificate(
    body: s.CertificateIssueRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    row = await service.issue_certificate(db, actor, body)
    await db.commit()
    return row


@router.get("/issued", response_model=list[s.IssuedDocumentOut])
async def list_issued_documents(
    doc_type: str | None = None,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    return await service.list_issued_documents(db, actor.school_id, doc_type=doc_type)


@router.get("/issued/{doc_id}/pdf")
async def download_issued_document_pdf(
    doc_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.read")),
):
    db, actor = tenant_db
    doc_num, pdf = await service.get_issued_document_pdf(db, actor.school_id, doc_id)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{doc_num}.pdf"'},
    )


@router.post("/bulk-batches", response_model=s.BulkDocumentBatchOut)
async def run_bulk_document_batch(
    body: s.BulkDocumentBatchRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
):
    db, actor = tenant_db
    out = await service.run_resumable_bulk_batch(db, actor, body)
    await db.commit()
    return out
