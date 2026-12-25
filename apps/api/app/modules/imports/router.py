import base64
import binascii
import hashlib
import uuid
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.imports.models import ImportBatch, ImportRow, OcrRegisterBatch, OcrRegisterRow
from app.modules.imports.parser import parse_spreadsheet
from app.modules.imports.schemas import (
    ImportBatchCreateRequest,
    ImportBatchDetailResponse,
    ImportBatchSummary,
    ImportCommitResponse,
    ImportMappingRequest,
    ImportRowPreview,
    OcrBatchCreateRequest,
    OcrBatchOut,
    OcrRowOut,
    OcrRowVerifyRequest,
)
from app.modules.imports.service import (
    build_error_csv,
    build_safe_normalized_preview,
    commit_approved_batch,
    suggest_column_mapping,
    validate_and_map_batch,
)

router = APIRouter(prefix="/schools/{school_id}", tags=["imports"])


async def _require_import_permission(
    session: AsyncSession, tenant: TenantContext, import_type: str | None = None
) -> None:
    if await has_permission(session, tenant, "setup.manage"):
        return
    if import_type == "staff":
        if await has_permission(session, tenant, "staff.manage"):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: staff.manage"
        )
    if import_type == "students":
        if await has_permission(session, tenant, "students.manage"):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: students.manage"
        )
    if await has_permission(session, tenant, "students.manage") or await has_permission(
        session, tenant, "staff.manage"
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: students.manage"
    )


async def _load_batch_and_rows(
    session: AsyncSession, school_id: uuid.UUID, batch_id: uuid.UUID
) -> tuple[ImportBatch, list[ImportRow]]:
    batch = await session.scalar(
        select(ImportBatch).where(
            ImportBatch.school_id == school_id, ImportBatch.id == batch_id
        )
    )
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import batch not found")

    rows = (
        await session.scalars(
            select(ImportRow)
            .where(ImportRow.school_id == school_id, ImportRow.batch_id == batch.id)
            .order_by(ImportRow.row_number.asc())
        )
    ).all()
    return batch, list(rows)


def _to_detail_response(batch: ImportBatch, rows: list[ImportRow]) -> ImportBatchDetailResponse:
    previews: list[ImportRowPreview] = []
    for r in rows:
        safe_norm, masked_phone = build_safe_normalized_preview(r.normalized_data)
        previews.append(
            ImportRowPreview(
                id=r.id,
                row_number=r.row_number,
                row_status=r.row_status,
                is_valid=r.is_valid,
                errors=list(r.errors),
                normalized_data=safe_norm,
                masked_phone=masked_phone,
                target_record_id=r.target_record_id,
            )
        )
    return ImportBatchDetailResponse(batch=ImportBatchSummary.model_validate(batch), rows=previews)


@router.get("/imports", response_model=list[ImportBatchSummary], operation_id="listImportBatches")
async def list_import_batches(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[ImportBatchSummary]:
    session, tenant = tenant_db
    await _require_import_permission(session, tenant)
    batches = (
        await session.scalars(
            select(ImportBatch)
            .where(ImportBatch.school_id == tenant.school_id)
            .order_by(ImportBatch.created_at.desc())
        )
    ).all()
    return [ImportBatchSummary.model_validate(b) for b in batches]


@router.post(
    "/imports",
    response_model=ImportBatchDetailResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createImportBatch",
)
async def create_import_batch(
    body: ImportBatchCreateRequest,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    await _require_import_permission(session, tenant, body.import_type)

    req_hash = compute_request_hash(body)
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="imports.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.status_code, content=replay.body)

    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid base64 file content",
        )

    try:
        file_format, headers, parsed_rows = parse_spreadsheet(body.filename, raw_bytes)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    if not parsed_rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Spreadsheet contains no data rows",
        )

    initial_mapping = suggest_column_mapping(body.import_type, headers)
    batch = ImportBatch(
        school_id=tenant.school_id,
        created_by_user_id=tenant.user_id,
        import_type=body.import_type,
        source_filename=body.filename.strip(),
        file_format=file_format,
        source_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        status="staged",
        headers=headers,
        column_mapping=initial_mapping,
        total_rows=len(parsed_rows),
        valid_rows=0,
        error_rows=0,
        committed_rows=0,
        skipped_rows=0,
    )
    session.add(batch)
    await session.flush()

    row_models: list[ImportRow] = []
    for idx, raw_row in enumerate(parsed_rows, start=1):
        row_model = ImportRow(
            school_id=tenant.school_id,
            batch_id=batch.id,
            row_number=idx,
            raw_data=raw_row,
            normalized_data={},
            row_status="pending",
            is_valid=False,
            errors=[],
        )
        session.add(row_model)
        row_models.append(row_model)
    await session.flush()

    if initial_mapping:
        await validate_and_map_batch(session, tenant.school_id, batch, row_models, initial_mapping)

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="import.staged",
        target_type="import_batch",
        target_id=str(batch.id),
        metadata={
            "import_type": batch.import_type,
            "filename": batch.source_filename,
            "total_rows": batch.total_rows,
        },
    )

    detail = _to_detail_response(batch, row_models)
    payload = detail.model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation="imports.create",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            status_code=status.HTTP_201_CREATED,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=payload)


@router.get(
    "/imports/{batch_id}",
    response_model=ImportBatchDetailResponse,
    operation_id="getImportBatch",
)
async def get_import_batch(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ImportBatchDetailResponse:
    session, tenant = tenant_db
    batch, rows = await _load_batch_and_rows(session, tenant.school_id, batch_id)
    await _require_import_permission(session, tenant, batch.import_type)
    return _to_detail_response(batch, rows)


@router.post(
    "/imports/{batch_id}/map",
    response_model=ImportBatchDetailResponse,
    operation_id="mapImportBatch",
)
async def map_import_batch(
    batch_id: uuid.UUID,
    body: ImportMappingRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ImportBatchDetailResponse:
    session, tenant = tenant_db
    batch, rows = await _load_batch_and_rows(session, tenant.school_id, batch_id)
    await _require_import_permission(session, tenant, batch.import_type)

    if batch.status in ("approved", "committed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Approved or committed batch is immutable",
        )

    await validate_and_map_batch(session, tenant.school_id, batch, rows, body.column_mapping)
    return _to_detail_response(batch, rows)


@router.post(
    "/imports/{batch_id}/approve",
    response_model=ImportBatchSummary,
    operation_id="approveImportBatch",
)
async def approve_import_batch(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> ImportBatchSummary:
    session, tenant = tenant_db
    batch, _ = await _load_batch_and_rows(session, tenant.school_id, batch_id)
    await _require_import_permission(session, tenant, batch.import_type)

    if batch.status == "committed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Committed batch cannot be re-approved",
        )
    if batch.status == "approved":
        return ImportBatchSummary.model_validate(batch)
    if batch.status != "mapped":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Map and validate columns before approving batch",
        )

    batch.status = "approved"
    batch.approved_by_user_id = tenant.user_id
    batch.approved_at = datetime.now(timezone.utc)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="import.approved",
        target_type="import_batch",
        target_id=str(batch.id),
        metadata={"valid_rows": batch.valid_rows, "error_rows": batch.error_rows},
    )
    return ImportBatchSummary.model_validate(batch)


@router.post(
    "/imports/{batch_id}/commit",
    response_model=ImportCommitResponse,
    operation_id="commitImportBatch",
)
async def commit_import_batch(
    batch_id: uuid.UUID,
    idempotency_key: str | None = Header(
        default=None, alias="Idempotency-Key", min_length=1, max_length=128
    ),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    batch, rows = await _load_batch_and_rows(session, tenant.school_id, batch_id)
    await _require_import_permission(session, tenant, batch.import_type)

    req_hash = compute_request_hash({"batch_id": str(batch_id)})
    if idempotency_key is not None:
        replay = await check_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"imports.commit.{batch_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
        )
        if replay is not None:
            return JSONResponse(status_code=replay.status_code, content=replay.body)

    if batch.status not in ("approved", "committed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Batch must be approved before committing",
        )

    committed, skipped, already_committed = await commit_approved_batch(
        session, tenant, batch, rows
    )
    response = ImportCommitResponse(
        batch=ImportBatchSummary.model_validate(batch),
        committed_rows=committed,
        skipped_rows=skipped,
        already_committed=already_committed,
    )
    payload = response.model_dump(mode="json")
    if idempotency_key is not None:
        await store_idempotency_receipt(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            operation=f"imports.commit.{batch_id}",
            idempotency_key=idempotency_key,
            request_hash=req_hash,
            status_code=status.HTTP_200_OK,
            response_body=payload,
        )
    return JSONResponse(status_code=status.HTTP_200_OK, content=payload)


@router.get(
    "/imports/{batch_id}/errors.csv",
    response_class=PlainTextResponse,
    operation_id="downloadImportErrorsCsv",
)
async def download_import_errors_csv(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> PlainTextResponse:
    session, tenant = tenant_db
    batch, rows = await _load_batch_and_rows(session, tenant.school_id, batch_id)
    if not (
        await has_permission(session, tenant, "records.export")
        or await has_permission(session, tenant, "setup.manage")
        or await has_permission(session, tenant, "students.manage")
        or await has_permission(session, tenant, "staff.manage")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: records.export"
        )

    csv_text = build_error_csv(batch, rows)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="import-{batch.id}-errors.csv"'
        },
    )


ALLOWED_OCR_EXTENSIONS = (".png", ".jpg", ".jpeg", ".pdf", ".webp")


@router.post("/imports/ocr", response_model=OcrBatchOut, status_code=status.HTTP_201_CREATED)
async def stage_ocr_register_batch(
    body: OcrBatchCreateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> OcrBatchOut:
    session, tenant = tenant_db
    if not body.source_filename.lower().endswith(ALLOWED_OCR_EXTENSIONS):
        raise HTTPException(
            status_code=422,
            detail="Rejected file type: only PNG, JPG, JPEG, WEBP, or PDF scans are accepted",
        )
    batch = OcrRegisterBatch(
        school_id=tenant.school_id,
        batch_type=body.batch_type,
        source_filename=body.source_filename,
        status="staged",
        expires_at=datetime.now(UTC) + timedelta(days=7),
        created_by_user_id=tenant.user_id,
    )
    session.add(batch)
    await session.flush()

    row_models: list[OcrRegisterRow] = []
    for idx, r in enumerate(body.rows, start=1):
        row = OcrRegisterRow(
            school_id=tenant.school_id,
            batch_id=batch.id,
            row_number=idx,
            raw_text=r.raw_text,
            parsed_json=r.parsed_json,
            confidence_score=Decimal(str(round(r.confidence_score, 3))),
            needs_review=r.confidence_score < 0.85,
            human_verified=False,
            corrected_json=r.parsed_json,
        )
        session.add(row)
        row_models.append(row)
    await session.commit()
    return OcrBatchOut(
        id=batch.id,
        batch_type=batch.batch_type,
        source_filename=batch.source_filename,
        status=batch.status,
        expires_at=batch.expires_at,
        rows=[
            OcrRowOut(
                id=rm.id,
                row_number=rm.row_number,
                raw_text=rm.raw_text,
                parsed_json=rm.parsed_json,
                confidence_score=float(rm.confidence_score),
                needs_review=rm.needs_review,
                human_verified=rm.human_verified,
                corrected_json=rm.corrected_json,
            )
            for rm in row_models
        ],
    )


@router.patch("/imports/ocr/rows/{row_id}", response_model=OcrRowOut)
async def verify_ocr_row(
    row_id: uuid.UUID,
    body: OcrRowVerifyRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> OcrRowOut:
    session, tenant = tenant_db
    row = await session.scalar(
        select(OcrRegisterRow).where(
            OcrRegisterRow.school_id == tenant.school_id, OcrRegisterRow.id == row_id
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="OCR row not found")
    row.corrected_json = body.corrected_json
    row.human_verified = body.human_verified
    row.needs_review = not body.human_verified
    await session.commit()
    return OcrRowOut(
        id=row.id,
        row_number=row.row_number,
        raw_text=row.raw_text,
        parsed_json=row.parsed_json,
        confidence_score=float(row.confidence_score),
        needs_review=row.needs_review,
        human_verified=row.human_verified,
        corrected_json=row.corrected_json,
    )


@router.post("/imports/ocr/{batch_id}/commit", response_model=OcrBatchOut)
async def commit_ocr_batch(
    batch_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("students.manage")),
) -> OcrBatchOut:
    session, tenant = tenant_db
    batch = await session.scalar(
        select(OcrRegisterBatch).where(
            OcrRegisterBatch.school_id == tenant.school_id, OcrRegisterBatch.id == batch_id
        )
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="OCR batch not found")
    if batch.expires_at < datetime.now(UTC):
        batch.status = "expired"
        await session.commit()
        raise HTTPException(status_code=409, detail="Staged OCR batch has expired")

    rows = list(
        await session.scalars(
            select(OcrRegisterRow)
            .where(OcrRegisterRow.school_id == tenant.school_id, OcrRegisterRow.batch_id == batch.id)
            .order_by(OcrRegisterRow.row_number.asc())
        )
    )
    if any(not r.human_verified for r in rows):
        raise HTTPException(
            status_code=409,
            detail="Unverified OCR output cannot create a pupil or fee entry; verify all rows first",
        )
    batch.status = "committed"
    await session.commit()
    return OcrBatchOut(
        id=batch.id,
        batch_type=batch.batch_type,
        source_filename=batch.source_filename,
        status=batch.status,
        expires_at=batch.expires_at,
        rows=[
            OcrRowOut(
                id=rm.id,
                row_number=rm.row_number,
                raw_text=rm.raw_text,
                parsed_json=rm.parsed_json,
                confidence_score=float(rm.confidence_score),
                needs_review=rm.needs_review,
                human_verified=rm.human_verified,
                corrected_json=rm.corrected_json,
            )
            for rm in rows
        ],
    )
