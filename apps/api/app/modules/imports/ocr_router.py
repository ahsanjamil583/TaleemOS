"""Scanned paper registers: upload, read, check by a person, approve, commit.

A verified scan becomes an ordinary roster import, so validation, approval records
and the once-only commit are the same as for a CSV file.
"""

import base64
import binascii
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.audit import record_audit_event
from app.core.policy import require_permission
from app.core.tenancy import TenantContext, set_transaction_school_context
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.imports import ocr_engine
from app.modules.imports.models import (
    ImportBatch,
    ImportRow,
    OcrRegisterBatch,
    OcrRegisterPage,
    OcrRegisterRow,
)
from app.modules.imports.roster_lookup import load_roster_lookup
from app.modules.imports.schemas import (
    OcrBatchCreateRequest,
    OcrBatchOut,
    OcrBatchSummary,
    OcrOverview,
    OcrPageOut,
    OcrRecord,
    OcrRowOut,
    OcrRowVerifyRequest,
)
from app.modules.imports.service import (
    STUDENT_TARGET_FIELDS,
    _validate_student_rows,
    commit_approved_batch,
    validate_and_map_batch,
)

router = APIRouter(prefix="/schools/{school_id}/imports/ocr", tags=["imports"])

KEEP_DAYS = 7
# Longer than a reading can take, so an interrupted page can be tried again.
STALE_READING = timedelta(seconds=ocr_engine.READ_TIMEOUT_SECONDS + 60)
SAME_FIELDS = {name: name for name in STUDENT_TARGET_FIELDS}

TenantDb = tuple[AsyncSession, TenantContext]
manage_students = require_permission("students.manage")


async def _audit(
    session: AsyncSession,
    tenant: TenantContext,
    action: str,
    batch_id: uuid.UUID,
    metadata: dict | None = None,
) -> None:
    """Record who did what. Never put pupils' details in the metadata."""
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action=action,
        target_type="ocr_register_batch",
        target_id=str(batch_id),
        metadata=metadata or {},
    )


async def _load_batch(
    session: AsyncSession, tenant: TenantContext, batch_id: uuid.UUID, *, editable: bool = False
) -> OcrRegisterBatch:
    query = select(OcrRegisterBatch).where(
        OcrRegisterBatch.school_id == tenant.school_id, OcrRegisterBatch.id == batch_id
    )
    batch = await session.scalar(query.with_for_update() if editable else query)
    if batch is None:
        raise HTTPException(status_code=404, detail="Scanned register not found")
    if batch.status == "expired" or batch.expires_at < datetime.now(UTC):
        raise HTTPException(status_code=409, detail="This scan has expired. Upload it again")
    if editable and batch.status != "staged":
        raise HTTPException(status_code=409, detail="This scan is approved and can't be changed")
    return batch


async def _load_page(
    session: AsyncSession, batch: OcrRegisterBatch, page_number: int
) -> OcrRegisterPage:
    page = await session.scalar(
        select(OcrRegisterPage).where(
            OcrRegisterPage.school_id == batch.school_id,
            OcrRegisterPage.batch_id == batch.id,
            OcrRegisterPage.page_number == page_number,
        )
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Page not found")
    return page


async def _pages(session: AsyncSession, batch: OcrRegisterBatch) -> list[OcrRegisterPage]:
    return list(
        await session.scalars(
            select(OcrRegisterPage)
            .where(
                OcrRegisterPage.school_id == batch.school_id, OcrRegisterPage.batch_id == batch.id
            )
            .order_by(OcrRegisterPage.page_number)
        )
    )


async def _rows(session: AsyncSession, batch: OcrRegisterBatch) -> list[OcrRegisterRow]:
    return list(
        await session.scalars(
            select(OcrRegisterRow)
            .where(OcrRegisterRow.school_id == batch.school_id, OcrRegisterRow.batch_id == batch.id)
            .order_by(OcrRegisterRow.page_number, OcrRegisterRow.row_number)
        )
    )


async def _check_rows(
    session: AsyncSession, school_id: uuid.UUID, rows: list[OcrRegisterRow]
) -> list[list[str]]:
    """Errors for each row, from the same checks a CSV roster goes through."""
    drafts = [ImportRow(row_number=i, raw_data=r.corrected_json) for i, r in enumerate(rows, 1)]
    await _validate_student_rows(session, school_id, drafts, SAME_FIELDS)
    return [list(d.errors) for d in drafts]


async def _detail(
    session: AsyncSession, tenant: TenantContext, batch: OcrRegisterBatch
) -> OcrBatchOut:
    pages = await _pages(session, batch)
    rows = await _rows(session, batch)
    errors = [[] for _ in rows]
    if batch.status == "staged":
        errors = await _check_rows(session, tenant.school_id, rows)
    lookup = await load_roster_lookup(session, tenant.school_id)
    years, sections = lookup.choices()
    imported = None
    if batch.import_batch_id:
        imported = await session.scalar(
            select(ImportBatch).where(
                ImportBatch.school_id == tenant.school_id, ImportBatch.id == batch.import_batch_id
            )
        )
    return OcrBatchOut(
        id=batch.id,
        source_filename=batch.source_filename,
        status=batch.status,
        created_at=batch.created_at,
        expires_at=batch.expires_at,
        page_count=len(pages),
        pages=[OcrPageOut.model_validate(p, from_attributes=True) for p in pages],
        rows=[
            OcrRowOut(
                id=r.id,
                row_number=r.row_number,
                page_number=r.page_number or 1,
                read_json=OcrRecord(**r.parsed_json),
                corrected_json=OcrRecord(**r.corrected_json),
                unsure_fields=r.unsure_fields,
                errors=found,
                human_verified=r.human_verified,
            )
            for r, found in zip(rows, errors)
        ],
        year_options=years,
        section_options=sections,
        committed_rows=imported.committed_rows if imported else 0,
        skipped_rows=imported.skipped_rows if imported else 0,
    )


def _delete_files(request: Request, pages: list[OcrRegisterPage]) -> None:
    root = Path(request.app.state.settings.local_storage_root) / "approved"
    for page in pages:
        (root / page.storage_key).unlink(missing_ok=True)


async def _erase_scan(request: Request, session: AsyncSession, batch: OcrRegisterBatch) -> None:
    """Remove the page images and everything read from them; students are not touched."""
    _delete_files(request, await _pages(session, batch))
    for model in (OcrRegisterPage, OcrRegisterRow):
        await session.execute(
            delete(model).where(model.school_id == batch.school_id, model.batch_id == batch.id)
        )


async def _erase_expired(request: Request, session: AsyncSession, tenant: TenantContext) -> None:
    has_pages = select(OcrRegisterPage.batch_id).where(
        OcrRegisterPage.school_id == tenant.school_id
    )
    expired = await session.scalars(
        select(OcrRegisterBatch).where(
            OcrRegisterBatch.school_id == tenant.school_id,
            OcrRegisterBatch.expires_at < datetime.now(UTC),
            OcrRegisterBatch.id.in_(has_pages),
        )
    )
    for batch in expired.all():
        await _erase_scan(request, session, batch)
        if batch.status != "committed":
            batch.status = "expired"
    await session.flush()


@router.get("", response_model=OcrOverview, operation_id="getOcrOverview")
async def get_overview(
    request: Request, tenant_db: TenantDb = Depends(manage_students)
) -> OcrOverview:
    session, tenant = tenant_db
    await _erase_expired(request, session, tenant)
    settings = request.app.state.settings
    found = await session.execute(
        select(OcrRegisterBatch, func.count(OcrRegisterPage.id))
        .join(
            OcrRegisterPage,
            (OcrRegisterPage.batch_id == OcrRegisterBatch.id)
            & (OcrRegisterPage.school_id == OcrRegisterBatch.school_id),
        )
        .where(OcrRegisterBatch.school_id == tenant.school_id)
        .group_by(OcrRegisterBatch.id)
        .order_by(OcrRegisterBatch.created_at.desc())
        .limit(50)
    )
    return OcrOverview(
        engine_ready=ocr_engine.chosen_provider(settings) is not None,
        engine_notice=ocr_engine.setup_notice(settings),
        max_upload_bytes=settings.ocr_max_upload_bytes,
        max_pages=ocr_engine.MAX_PAGES,
        batches=[
            OcrBatchSummary(
                id=b.id,
                source_filename=b.source_filename,
                status=b.status,
                created_at=b.created_at,
                expires_at=b.expires_at,
                page_count=count,
            )
            for b, count in found.all()
        ],
    )


@router.post(
    "",
    response_model=OcrBatchOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="uploadOcrRegister",
)
async def upload_register(
    body: OcrBatchCreateRequest,
    request: Request,
    tenant_db: TenantDb = Depends(manage_students),
) -> OcrBatchOut:
    session, tenant = tenant_db
    settings = request.app.state.settings
    if ocr_engine.chosen_provider(settings) is None:
        raise HTTPException(status_code=503, detail="Reading scans is not set up on this server yet")

    limit = settings.ocr_max_upload_bytes
    too_large = HTTPException(
        status_code=413, detail=f"The files are larger than {limit // 1_048_576} MB together"
    )
    if sum(len(f.content_base64) for f in body.files) * 3 // 4 > limit + 100:
        raise too_large
    prepared: list[tuple[str, ocr_engine.PreparedPage]] = []
    for upload in body.files:
        name = Path(upload.filename.replace("\\", "/")).name
        try:
            raw = base64.b64decode(upload.content_base64, validate=True)
            pages = await run_in_threadpool(ocr_engine.prepare_pages, name, raw)
        except (binascii.Error, ocr_engine.PageError) as exc:
            reason = str(exc) if isinstance(exc, ocr_engine.PageError) else "Invalid file content"
            raise HTTPException(status_code=422, detail=f"{name}: {reason}") from exc
        prepared += [(name, page) for page in pages]
        if len(prepared) > ocr_engine.MAX_PAGES:
            raise HTTPException(
                status_code=422, detail=f"Upload at most {ocr_engine.MAX_PAGES} pages at a time"
            )

    first, extra = body.files[0].filename, len(body.files) - 1
    batch = OcrRegisterBatch(
        school_id=tenant.school_id,
        batch_type="students",
        source_filename=(f"{first[:220]} and {extra} more" if extra else first),
        status="staged",
        expires_at=datetime.now(UTC) + timedelta(days=KEEP_DAYS),
        created_by_user_id=tenant.user_id,
    )
    session.add(batch)
    await session.flush()
    for number, (name, page) in enumerate(prepared, start=1):
        stored = await run_in_threadpool(
            quarantine_and_scan_file,
            storage_root=settings.local_storage_root,
            school_id=tenant.school_id,
            filename=name,
            declared_content_type=page.content_type,
            raw_bytes=page.content,
            max_bytes=2 * limit,
        )
        if stored.scan_status != "approved":
            raise HTTPException(status_code=422, detail=f"{name}: {stored.rejection_reason}")
        session.add(
            OcrRegisterPage(
                school_id=tenant.school_id,
                batch_id=batch.id,
                page_number=number,
                source_filename=name,
                storage_key=stored.storage_key,
                content_type=page.content_type,
                status="pending",
            )
        )
    await session.flush()
    await _audit(session, tenant, "ocr.uploaded", batch.id, {"pages": len(prepared)})
    return await _detail(session, tenant, batch)


@router.get("/{batch_id}", response_model=OcrBatchOut, operation_id="getOcrRegister")
async def get_register(
    batch_id: uuid.UUID, tenant_db: TenantDb = Depends(manage_students)
) -> OcrBatchOut:
    session, tenant = tenant_db
    return await _detail(session, tenant, await _load_batch(session, tenant, batch_id))


@router.delete("/{batch_id}", status_code=204, operation_id="discardOcrRegister")
async def discard_register(
    batch_id: uuid.UUID, request: Request, tenant_db: TenantDb = Depends(manage_students)
) -> Response:
    """Delete an uncommitted scan, its images and what was read from it."""
    session, tenant = tenant_db
    batch = await _load_batch(session, tenant, batch_id)
    imported = await _locked_import(session, batch)
    if batch.status == "committed" or (imported and imported.status == "committed"):
        raise HTTPException(status_code=409, detail="This scan is already in the student records")
    await _drop_import(session, batch, imported)
    await _erase_scan(request, session, batch)
    batch.status = "expired"
    await _audit(session, tenant, "ocr.discarded", batch.id)
    return Response(status_code=204)


@router.get(
    "/{batch_id}/pages/{page_number}", response_class=Response, operation_id="getOcrRegisterPage"
)
async def get_page(
    batch_id: uuid.UUID,
    page_number: int,
    request: Request,
    tenant_db: TenantDb = Depends(manage_students),
) -> Response:
    session, tenant = tenant_db
    batch = await _load_batch(session, tenant, batch_id)
    page = await _load_page(session, batch, page_number)
    content = await run_in_threadpool(_read_file, request, page)
    return Response(
        content=content, media_type=page.content_type, headers={"Cache-Control": "private, no-store"}
    )


def _read_file(request: Request, page: OcrRegisterPage) -> bytes:
    path = Path(request.app.state.settings.local_storage_root) / "approved" / page.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The page image is missing. Upload it again")
    return path.read_bytes()


@router.post(
    "/{batch_id}/pages/{page_number}/read", response_model=OcrBatchOut, operation_id="readOcrPage"
)
async def read_page(
    batch_id: uuid.UUID,
    page_number: int,
    request: Request,
    tenant_db: TenantDb = Depends(manage_students),
) -> OcrBatchOut:
    session, tenant = tenant_db
    settings = request.app.state.settings
    if ocr_engine.chosen_provider(settings) is None:
        raise HTTPException(status_code=503, detail="Reading scans is not set up on this server yet")
    batch = await _load_batch(session, tenant, batch_id, editable=True)
    page = await _load_page(session, batch, page_number)
    content = await run_in_threadpool(_read_file, request, page)
    page_id, content_type = page.id, page.content_type
    has_rows = (
        select(OcrRegisterRow.id)
        .where(
            OcrRegisterRow.school_id == tenant.school_id,
            OcrRegisterRow.batch_id == batch.id,
            OcrRegisterRow.page_number == page_number,
        )
        .exists()
    )
    # Claimed in one statement, so two clicks cannot pay for the same page twice.
    started_at = datetime.now(UTC)
    claimed = await session.execute(
        update(OcrRegisterPage)
        .where(
            OcrRegisterPage.id == page_id,
            or_(
                OcrRegisterPage.status != "reading",
                OcrRegisterPage.started_at < started_at - STALE_READING,
            ),
            ~has_rows,
        )
        .values(status="reading", started_at=started_at, error=None)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise HTTPException(
            status_code=409, detail="This page is being read, or its students are already listed"
        )
    # Reading can take a minute; do not hold a database connection meanwhile.
    await session.commit()

    result, model, error = None, None, None
    try:
        result, model = await ocr_engine.read_page(settings, content, content_type)
    except ocr_engine.PageError as exc:
        error = str(exc)
    except Exception:
        error = "Something went wrong while reading this page. Try again"
        raise
    finally:
        if result is None:
            await _finish(request, tenant, page_id, started_at, error=error or "Reading was interrupted")

    if result is not None:
        await _finish(request, tenant, page_id, started_at, result=result, model=model)
    async with request.app.state.db_session_factory() as fresh, fresh.begin():
        await _enter_school(request, fresh, tenant)
        return await _detail(fresh, tenant, await _load_batch(fresh, tenant, batch_id))


async def _enter_school(request: Request, session: AsyncSession, tenant: TenantContext) -> None:
    await set_transaction_school_context(
        session,
        tenant.school_id,
        use_runtime_role=request.app.state.settings.enforce_runtime_role,
    )


async def _finish(
    request: Request,
    tenant: TenantContext,
    page_id: uuid.UUID,
    started_at: datetime,
    *,
    result: ocr_engine.RegisterPage | None = None,
    model: str | None = None,
    error: str | None = None,
) -> None:
    """Save a reading, unless the scan was discarded or read again meanwhile."""
    async with request.app.state.db_session_factory() as session, session.begin():
        await _enter_school(request, session, tenant)
        page = await session.scalar(
            select(OcrRegisterPage)
            .where(
                OcrRegisterPage.school_id == tenant.school_id,
                OcrRegisterPage.id == page_id,
                OcrRegisterPage.status == "reading",
                OcrRegisterPage.started_at == started_at,
            )
            .with_for_update()
        )
        if page is None:
            return
        page.status, page.error, page.model = ("failed" if error else "done"), error, model
        records = result.records if result else []
        for number, record in enumerate(records, start=1):
            values, unsure = ocr_engine.record_values(result, record)
            filled = [k for k, v in values.items() if v]
            clear = len([k for k in filled if k not in unsure])
            session.add(
                OcrRegisterRow(
                    school_id=tenant.school_id,
                    batch_id=page.batch_id,
                    page_number=page.page_number,
                    row_number=number,
                    raw_text=" | ".join(values[k] for k in filled),
                    parsed_json=values,
                    corrected_json=values,
                    unsure_fields=unsure,
                    # Share of the values found that the reader was sure of.
                    confidence_score=Decimal(clear) / Decimal(len(filled) or 1),
                    needs_review=True,
                    human_verified=False,
                )
            )
        await _audit(
            session,
            tenant,
            "ocr.page_failed" if error else "ocr.page_read",
            page.batch_id,
            {"page": page.page_number, "rows": len(records), "model": model},
        )


@router.post(
    "/{batch_id}/pages/{page_number}/rows",
    response_model=OcrBatchOut,
    status_code=status.HTTP_201_CREATED,
    operation_id="addOcrRow",
)
async def add_row(
    batch_id: uuid.UUID,
    page_number: int,
    body: OcrRecord,
    tenant_db: TenantDb = Depends(manage_students),
) -> OcrBatchOut:
    """Add a student the reader missed, or one from a page that could not be read."""
    session, tenant = tenant_db
    batch = await _load_batch(session, tenant, batch_id, editable=True)
    page = await _load_page(session, batch, page_number)
    if page.status == "reading":
        raise HTTPException(status_code=409, detail="Wait until this page has been read")
    page.status, page.error = "done", None
    last = await session.scalar(
        select(func.max(OcrRegisterRow.row_number)).where(
            OcrRegisterRow.school_id == tenant.school_id,
            OcrRegisterRow.batch_id == batch.id,
            OcrRegisterRow.page_number == page_number,
        )
    )
    session.add(
        OcrRegisterRow(
            school_id=tenant.school_id,
            batch_id=batch.id,
            page_number=page_number,
            row_number=(last or 0) + 1,
            raw_text="",
            parsed_json={},
            corrected_json=body.model_dump(),
            unsure_fields=[],
            confidence_score=Decimal(1),
            needs_review=True,
            human_verified=False,
        )
    )
    await session.flush()
    await _audit(session, tenant, "ocr.row_added", batch.id, {"page": page_number})
    return await _detail(session, tenant, batch)


async def _load_row(
    session: AsyncSession, tenant: TenantContext, row_id: uuid.UUID
) -> tuple[OcrRegisterBatch, OcrRegisterRow]:
    query = select(OcrRegisterRow).where(
        OcrRegisterRow.school_id == tenant.school_id, OcrRegisterRow.id == row_id
    )
    row = await session.scalar(query)
    if row is None:
        raise HTTPException(status_code=404, detail="Row not found")
    batch = await _load_batch(session, tenant, row.batch_id, editable=True)
    return batch, row


@router.patch("/rows/{row_id}", response_model=OcrBatchOut, operation_id="saveOcrRow")
async def save_row(
    row_id: uuid.UUID,
    body: OcrRowVerifyRequest,
    tenant_db: TenantDb = Depends(manage_students),
) -> OcrBatchOut:
    """Save corrections. A row is marked verified only when it has no errors left."""
    session, tenant = tenant_db
    batch, row = await _load_row(session, tenant, row_id)
    values = body.corrected_json.model_dump()
    changed = [k for k, v in values.items() if v != row.corrected_json.get(k, "")]
    row.corrected_json = values
    rows = await _rows(session, batch)
    errors = await _check_rows(session, tenant.school_id, rows)
    row_errors = next(found for r, found in zip(rows, errors) if r.id == row.id)
    row.human_verified = body.human_verified and not row_errors
    row.needs_review = not row.human_verified
    await session.flush()
    await _audit(
        session,
        tenant,
        "ocr.row_verified" if row.human_verified else "ocr.row_saved",
        batch.id,
        {"row_id": str(row.id), "changed_fields": changed},
    )
    return await _detail(session, tenant, batch)


@router.delete("/rows/{row_id}", response_model=OcrBatchOut, operation_id="deleteOcrRow")
async def delete_row(
    row_id: uuid.UUID, tenant_db: TenantDb = Depends(manage_students)
) -> OcrBatchOut:
    session, tenant = tenant_db
    batch, row = await _load_row(session, tenant, row_id)
    await _audit(session, tenant, "ocr.row_removed", batch.id, {"page": row.page_number})
    await session.delete(row)
    await session.flush()
    return await _detail(session, tenant, batch)


@router.post("/{batch_id}/approve", response_model=OcrBatchOut, operation_id="approveOcrRegister")
async def approve_register(
    batch_id: uuid.UUID, tenant_db: TenantDb = Depends(manage_students)
) -> OcrBatchOut:
    """Lock the verified rows into an approved roster import. No student is created yet."""
    session, tenant = tenant_db
    batch = await _load_batch(session, tenant, batch_id, editable=True)
    waiting = [str(p.page_number) for p in await _pages(session, batch) if p.status != "done"]
    if waiting:
        raise HTTPException(
            status_code=409, detail=f"These pages have not been read yet: {', '.join(waiting)}"
        )
    rows = await _rows(session, batch)
    if not rows:
        raise HTTPException(status_code=409, detail="There are no students to approve")
    unverified = sum(not r.human_verified for r in rows)
    if unverified:
        raise HTTPException(
            status_code=409, detail=f"Check and verify every student first; {unverified} left"
        )
    if any(await _check_rows(session, tenant.school_id, rows)):
        raise HTTPException(
            status_code=409, detail="Some students have errors now. Correct them, then approve"
        )

    imported = ImportBatch(
        school_id=tenant.school_id,
        created_by_user_id=batch.created_by_user_id,
        import_type="students",
        source_filename=batch.source_filename,
        file_format="ocr",
        source_sha256=hashlib.sha256(str(batch.id).encode()).hexdigest(),
        status="staged",
        headers=list(STUDENT_TARGET_FIELDS),
        column_mapping=SAME_FIELDS,
        total_rows=len(rows),
    )
    session.add(imported)
    await session.flush()
    import_rows = [
        ImportRow(
            school_id=tenant.school_id,
            batch_id=imported.id,
            row_number=number,
            raw_data=row.corrected_json,
            normalized_data={},
            row_status="pending",
            is_valid=False,
            errors=[],
        )
        for number, row in enumerate(rows, start=1)
    ]
    session.add_all(import_rows)
    await session.flush()
    await validate_and_map_batch(session, tenant.school_id, imported, import_rows, SAME_FIELDS)
    imported.status = "approved"
    imported.approved_by_user_id = tenant.user_id
    imported.approved_at = datetime.now(UTC)
    batch.import_batch_id = imported.id
    batch.status = "reviewed"
    await session.flush()
    await _audit(session, tenant, "ocr.approved", batch.id, {"rows": len(rows)})
    return await _detail(session, tenant, batch)


async def _locked_import(session: AsyncSession, batch: OcrRegisterBatch) -> ImportBatch | None:
    if batch.import_batch_id is None:
        return None
    return await session.scalar(
        select(ImportBatch)
        .where(ImportBatch.school_id == batch.school_id, ImportBatch.id == batch.import_batch_id)
        .with_for_update()
    )


async def _drop_import(
    session: AsyncSession, batch: OcrRegisterBatch, imported: ImportBatch | None
) -> None:
    """Remove the uncommitted import that approval made; its rows go with it."""
    if imported is None:
        return
    batch.import_batch_id = None
    await session.flush()
    await session.execute(
        delete(ImportBatch).where(
            ImportBatch.school_id == batch.school_id, ImportBatch.id == imported.id
        )
    )


@router.post("/{batch_id}/commit", response_model=OcrBatchOut, operation_id="commitOcrRegister")
async def commit_register(
    batch_id: uuid.UUID, tenant_db: TenantDb = Depends(manage_students)
) -> OcrBatchOut:
    session, tenant = tenant_db
    batch = await _load_batch(session, tenant, batch_id)
    imported = await _locked_import(session, batch)
    if imported is None:
        raise HTTPException(status_code=409, detail="Approve this scan before saving its students")
    await session.refresh(batch)
    if imported.status != "committed":
        rows = await _rows(session, batch)
        if any(await _check_rows(session, tenant.school_id, rows)):
            # A student or roll number was added elsewhere after approval.
            await _drop_import(session, batch, imported)
            batch.status = "staged"
            await _audit(session, tenant, "ocr.reopened", batch.id)
            await session.commit()
            raise HTTPException(
                status_code=409,
                detail="Student records changed after approval. "
                "Correct the marked students, then approve again",
            )
        import_rows = list(
            await session.scalars(
                select(ImportRow)
                .where(
                    ImportRow.school_id == tenant.school_id, ImportRow.batch_id == imported.id
                )
                .order_by(ImportRow.row_number)
            )
        )
        await commit_approved_batch(session, tenant, imported, import_rows)
    if batch.status != "committed":
        batch.status = "committed"
        await session.flush()
        await _audit(session, tenant, "ocr.committed", batch.id)
    return await _detail(session, tenant, batch)
