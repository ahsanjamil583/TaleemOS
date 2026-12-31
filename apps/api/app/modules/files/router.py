import base64
import binascii
import json
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.outbox import enqueue_outbox_event
from app.core.policy import campuses_in_scope, has_permission, require_permission
from app.core.tenancy import (
    TenantContext,
    get_authenticated_user_id,
    get_tenant_db,
    resolve_school_membership,
    set_transaction_school_context,
)
from app.modules.files.authz import (
    can_access_file,
    find_file_dependencies,
    get_actor_file_scope,
    is_financial_file,
    is_payroll_file,
)
from app.modules.files.download import file_response
from app.modules.files.exports_service import (
    assert_can_access_export_datasets,
    can_access_export_datasets,
    create_data_export_bundle,
    list_exportable_datasets,
    require_export_datasets,
)
from app.modules.files.models import (
    AuditEvent,
    ExportJob,
    RetentionExecutionLog,
    RetentionPolicy,
    StorageCleanupJob,
    StoredFile,
)
from app.modules.files.retention import (
    preview_retention_cleanup,
    process_cleanup_jobs_for_school,
    queue_policy_cleanup,
)
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.files.schemas import (
    AuditEventPage,
    AuditEventSummary,
    DataExportCreateRequest,
    ExportDatasetOption,
    ExportJobPage,
    ExportJobSummary,
    FileArchiveRequest,
    FileDependencyOut,
    FileMetadataUpdateRequest,
    FilesOverviewStats,
    FileUploadRequest,
    MonthlyUploadStat,
    RetentionCategory,
    RetentionExecutionLogOut,
    RetentionPolicySummary,
    RetentionPolicyUpdateRequest,
    RetentionPreviewItemOut,
    RetentionPreviewOut,
    StorageBucketStat,
    StorageConsistencyIssueOut,
    StoredFileDetail,
    StoredFilePage,
    StoredFileSummary,
)
from app.modules.files.storage import check_school_storage_consistency, safe_resolve
from app.modules.platform.schemas import DeadLetterEventSummary
from app.modules.setup.models import (
    ClassLevel,
    SchoolCalendar,
    SchoolSetting,
    Section,
    Subject,
    Term,
)
from app.modules.tenancy.models import Campus, Membership, Role, School, SchoolYear, User
from app.workers.models import OutboxEvent


def _export_job_summary(
    job: ExportJob,
    storage_root: str,
    *,
    created_by_name: str | None = None,
) -> ExportJobSummary:
    file_size: int | None = None
    if job.revoked_at is None and job.status != "revoked" and job.cleanup_status == "active":
        bundle_path = safe_resolve(Path(storage_root), "exports", job.bundle_storage_key)
        if bundle_path is not None and bundle_path.is_file():
            file_size = bundle_path.stat().st_size
    return ExportJobSummary(
        id=job.id,
        school_id=job.school_id,
        export_type=job.export_type,
        export_name=job.export_name,
        selected_datasets=list(job.selected_datasets or []),
        export_format=job.export_format or "zip",
        status=job.status,
        cleanup_status=job.cleanup_status or "active",
        row_counts=job.row_counts or {},
        created_by_name=created_by_name,
        file_size_bytes=file_size,
        error_message=job.error_message,
        expires_at=job.expires_at,
        completed_at=job.completed_at,
        revoked_at=job.revoked_at,
        created_at=job.created_at,
    )


def _file_summary(
    record: StoredFile,
    *,
    campus_name: str | None = None,
    uploaded_by_name: str | None = None,
) -> StoredFileSummary:
    return StoredFileSummary(
        id=record.id,
        school_id=record.school_id,
        original_filename=record.original_filename,
        display_name=record.display_name or record.original_filename,
        description=record.description,
        detected_content_type=record.detected_content_type,
        size_bytes=record.size_bytes,
        sha256_hex=record.sha256_hex,
        category=record.category or "general",
        classification=record.classification or "internal",
        source_module=record.source_module or "files",
        campus_id=record.campus_id,
        campus_name=campus_name,
        uploaded_by_name=uploaded_by_name,
        document_date=record.document_date,
        scan_status=record.scan_status,
        rejection_reason=record.rejection_reason,
        malware_scan_status=record.malware_scan_status or "not_configured",
        malware_scan_engine=record.malware_scan_engine,
        malware_scanned_at=record.malware_scanned_at,
        archived_at=record.archived_at,
        archive_reason=record.archive_reason,
        cleanup_status=record.cleanup_status or "active",
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


router = APIRouter(prefix="/schools/{school_id}", tags=["files-and-audit"])


# ---------------------------------------------------------------------------
# Overview & Storage Monitoring
# ---------------------------------------------------------------------------


@router.get(
    "/files/overview",
    response_model=FilesOverviewStats,
    operation_id="getFilesOverviewStats",
)
async def get_files_overview_stats(
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> FilesOverviewStats:
    session, tenant = tenant_db
    scope = await get_actor_file_scope(session, tenant)
    if not (scope["can_read_general"] or scope["can_read_finance"] or scope["can_export_school"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    settings = request.app.state.settings
    all_files = list(
        await session.scalars(
            select(StoredFile)
            .where(StoredFile.school_id == tenant.school_id, StoredFile.cleanup_status == "active")
            .order_by(StoredFile.created_at.desc())
        )
    )
    authorized_files: list[StoredFile] = []
    for f in all_files:
        if await can_access_file(session, tenant, f, scope=scope):
            authorized_files.append(f)

    approved_bytes = 0
    quarantine_bytes = 0
    archive_bytes = 0
    approved_files = quarantined_files = rejected_files = archived_files = 0
    by_cat: dict[str, tuple[int, int]] = {}
    by_type: dict[str, tuple[int, int]] = {}
    by_month: dict[str, tuple[int, int]] = {}

    for f in authorized_files:
        sz = max(0, int(f.size_bytes or 0))
        if f.archived_at is not None:
            archived_files += 1
            archive_bytes += sz
        if f.scan_status == "approved":
            approved_files += 1
            if f.archived_at is None:
                approved_bytes += sz
        elif f.scan_status == "quarantined":
            quarantined_files += 1
            quarantine_bytes += sz
        elif f.scan_status == "rejected":
            rejected_files += 1

        ck = f.category or "general"
        cc, cb = by_cat.get(ck, (0, 0))
        by_cat[ck] = (cc + 1, cb + sz)

        tk = f.detected_content_type or "unknown"
        tc, tb = by_type.get(tk, (0, 0))
        by_type[tk] = (tc + 1, tb + sz)

        mk = f.created_at.strftime("%Y-%m")
        mc, mb = by_month.get(mk, (0, 0))
        by_month[mk] = (mc + 1, mb + sz)

    export_bytes = 0
    active_exports = 0
    recent_exports: list[ExportJobSummary] = []
    if scope["can_export_school"]:
        now = datetime.now(timezone.utc)
        exp_rows = (
            await session.execute(
                select(ExportJob, User.full_name)
                .outerjoin(User, User.id == ExportJob.requested_by_user_id)
                .where(ExportJob.school_id == tenant.school_id)
                .order_by(ExportJob.created_at.desc())
                .limit(50)
            )
        ).all()
        for job, uname in exp_rows:
            sm = _export_job_summary(job, settings.local_storage_root, created_by_name=uname)
            if sm.file_size_bytes:
                export_bytes += sm.file_size_bytes
            if job.revoked_at is None and job.status == "completed" and job.expires_at > now:
                active_exports += 1
            if len(recent_exports) < 5:
                recent_exports.append(sm)

    failed_cleanup = 0
    missing_count = 0
    orphaned_count = 0
    if await has_permission(session, tenant, "setup.manage"):
        failed_cleanup = int(
            await session.scalar(
                select(func.count(StorageCleanupJob.id)).where(
                    StorageCleanupJob.school_id == tenant.school_id,
                    StorageCleanupJob.status == "failed",
                )
            )
            or 0
        )
        issues = await check_school_storage_consistency(
            session, tenant.school_id, settings.local_storage_root
        )
        missing_count = sum(1 for i in issues if i.kind == "missing")
        orphaned_count = sum(1 for i in issues if i.kind == "orphaned")

    campus_map = {
        c.id: c.name
        for c in await session.scalars(select(Campus).where(Campus.school_id == tenant.school_id))
    }
    uploader_ids = {f.uploaded_by_user_id for f in authorized_files[:5] if f.uploaded_by_user_id}
    uploader_map = (
        {
            u.id: u.full_name
            for u in await session.scalars(select(User).where(User.id.in_(uploader_ids)))
        }
        if uploader_ids
        else {}
    )

    return FilesOverviewStats(
        total_files=len(authorized_files),
        approved_files=approved_files,
        quarantined_files=quarantined_files,
        rejected_files=rejected_files,
        archived_files=archived_files,
        approved_bytes=approved_bytes,
        quarantine_bytes=quarantine_bytes,
        archive_bytes=archive_bytes,
        export_bytes=export_bytes,
        total_storage_bytes=approved_bytes + quarantine_bytes + archive_bytes + export_bytes,
        active_exports=active_exports,
        failed_cleanup_jobs=failed_cleanup,
        missing_files_count=missing_count,
        orphaned_files_count=orphaned_count,
        malware_scanner_backend=settings.malware_scanner_backend,
        malware_scan_required=settings.malware_scan_required,
        by_category=[
            StorageBucketStat(key=k, label=k.replace("_", " ").title(), count=v[0], bytes=v[1])
            for k, v in sorted(by_cat.items(), key=lambda x: -x[1][1])
        ],
        by_content_type=[
            StorageBucketStat(key=k, label=k, count=v[0], bytes=v[1])
            for k, v in sorted(by_type.items(), key=lambda x: -x[1][1])
        ],
        monthly_uploads=[
            MonthlyUploadStat(month=k, count=v[0], bytes=v[1])
            for k, v in sorted(by_month.items())[-12:]
        ],
        recent_files=[
            _file_summary(
                f,
                campus_name=campus_map.get(f.campus_id) if f.campus_id else None,
                uploaded_by_name=uploader_map.get(f.uploaded_by_user_id)
                if f.uploaded_by_user_id
                else None,
            )
            for f in authorized_files[:5]
        ],
        recent_exports=recent_exports,
    )


@router.get(
    "/files/consistency",
    response_model=list[StorageConsistencyIssueOut],
    operation_id="checkStorageConsistency",
)
async def check_storage_consistency_endpoint(
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("setup.manage", require_school_wide=True)
    ),
) -> list[StorageConsistencyIssueOut]:
    session, tenant = tenant_db
    issues = await check_school_storage_consistency(
        session, tenant.school_id, request.app.state.settings.local_storage_root
    )
    return [
        StorageConsistencyIssueOut(
            kind=i.kind,
            bucket=i.bucket,
            storage_key=i.storage_key,
            file_id=i.file_id,
            expected_bytes=i.expected_bytes,
            actual_bytes=i.actual_bytes,
        )
        for i in issues
    ]


# ---------------------------------------------------------------------------
# File Upload, List (legacy + paginated), Details, Edit, Archive, Delete
# ---------------------------------------------------------------------------


@router.post(
    "/files",
    response_model=StoredFileSummary,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": StoredFileSummary}},
    operation_id="uploadSchoolFile",
)
async def upload_school_file(
    body: FileUploadRequest,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "files.upload")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.upload")

    # Prevent non-finance users from uploading files directly classified as financial_evidence
    if body.classification == "financial_evidence" and not (
        await has_permission(session, tenant, "fees.collect")
        or await has_permission(session, tenant, "fees.refund")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authorized finance staff can upload financial evidence.",
        )

    if body.campus_id is not None:
        campus = await session.scalar(
            select(Campus).where(Campus.school_id == tenant.school_id, Campus.id == body.campus_id)
        )
        if campus is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected campus was not found.")

    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid base64 file content",
        )

    settings = request.app.state.settings
    outcome = quarantine_and_scan_file(
        storage_root=settings.local_storage_root,
        school_id=tenant.school_id,
        filename=body.filename,
        declared_content_type=body.content_type.strip().lower(),
        raw_bytes=raw_bytes,
        max_bytes=settings.max_upload_bytes,
        malware_scanner_backend=settings.malware_scanner_backend,
        malware_scan_required=settings.malware_scan_required,
        clamd_host=settings.clamd_host,
        clamd_port=settings.clamd_port,
    )

    clean_display = (body.display_name or outcome.original_filename).strip()[:255] or outcome.original_filename
    record = StoredFile(
        school_id=tenant.school_id,
        uploaded_by_user_id=tenant.user_id,
        original_filename=outcome.original_filename,
        display_name=clean_display,
        description=(body.description or "").strip() or None,
        storage_key=outcome.storage_key,
        declared_content_type=body.content_type.strip().lower(),
        detected_content_type=outcome.detected_content_type,
        size_bytes=outcome.size_bytes,
        sha256_hex=outcome.sha256_hex,
        category=(body.category or "general").strip().lower()[:64] or "general",
        classification=body.classification,
        source_module="finance" if body.classification == "financial_evidence" else "files",
        campus_id=body.campus_id,
        document_date=body.document_date,
        scan_status=outcome.scan_status,
        rejection_reason=outcome.rejection_reason,
        malware_scan_status=outcome.malware_scan_status,
        malware_scan_engine=outcome.malware_scan_engine,
        malware_scanned_at=outcome.malware_scanned_at,
        reviewed_at=datetime.now(timezone.utc),
    )
    session.add(record)
    await session.flush()
    await session.refresh(record)

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="file.uploaded" if outcome.scan_status == "approved" else f"file.{outcome.scan_status}",
        target_type="stored_file",
        target_id=str(record.id),
        scope_campus_id=record.campus_id,
        reason=outcome.rejection_reason,
        metadata={
            "filename": outcome.original_filename,
            "display_name": clean_display,
            "category": record.category,
            "classification": record.classification,
            "detected_content_type": outcome.detected_content_type,
            "size_bytes": outcome.size_bytes,
            "scan_status": outcome.scan_status,
            "malware_scan_status": outcome.malware_scan_status,
        },
    )

    summary = _file_summary(record)
    code = (
        status.HTTP_201_CREATED
        if outcome.scan_status in ("approved", "quarantined")
        else status.HTTP_422_UNPROCESSABLE_CONTENT
    )
    return JSONResponse(status_code=code, content=summary.model_dump(mode="json"))


@router.get("/files", response_model=list[StoredFileSummary], operation_id="listSchoolFiles")
async def list_school_files(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[StoredFileSummary]:
    """Legacy list endpoint — now strictly filtered by centralized file authorization."""
    session, tenant = tenant_db
    scope = await get_actor_file_scope(session, tenant)
    if not (scope["can_read_general"] or scope["can_read_finance"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    rows = (
        await session.scalars(
            select(StoredFile)
            .where(StoredFile.school_id == tenant.school_id, StoredFile.cleanup_status == "active")
            .order_by(StoredFile.created_at.desc())
            .limit(100)
        )
    ).all()
    out: list[StoredFileSummary] = []
    for r in rows:
        if await can_access_file(session, tenant, r, scope=scope):
            out.append(_file_summary(r))
    return out


@router.get(
    "/files/browse",
    response_model=StoredFilePage,
    operation_id="browseSchoolFiles",
)
async def browse_school_files(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=64),
    classification: str | None = Query(default=None, max_length=32),
    source_module: str | None = Query(default=None, max_length=64),
    scan_status: str | None = Query(default=None, max_length=32),
    content_type: str | None = Query(default=None, max_length=120),
    campus_id: uuid.UUID | None = Query(default=None),
    include_archived: bool = Query(default=False),
    archived_only: bool = Query(default=False),
    sort: str = Query(default="created_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StoredFilePage:
    """Server-side filtered, searched, sorted, and paginated File Manager listing."""
    session, tenant = tenant_db
    scope = await get_actor_file_scope(session, tenant)
    if not (scope["can_read_general"] or scope["can_read_finance"]):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    stmt = select(StoredFile).where(
        StoredFile.school_id == tenant.school_id,
        StoredFile.cleanup_status == "active",
    )
    if search and search.strip():
        like = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                StoredFile.original_filename.ilike(like),
                StoredFile.display_name.ilike(like),
                StoredFile.description.ilike(like),
            )
        )
    if category and category.strip():
        stmt = stmt.where(StoredFile.category == category.strip().lower())
    if classification and classification.strip():
        stmt = stmt.where(StoredFile.classification == classification.strip().lower())
    if source_module and source_module.strip():
        stmt = stmt.where(StoredFile.source_module == source_module.strip().lower())
    if scan_status and scan_status.strip():
        stmt = stmt.where(StoredFile.scan_status == scan_status.strip().lower())
    if content_type and content_type.strip():
        stmt = stmt.where(StoredFile.detected_content_type == content_type.strip().lower())
    if campus_id is not None:
        stmt = stmt.where(StoredFile.campus_id == campus_id)
    if archived_only:
        stmt = stmt.where(StoredFile.archived_at.is_not(None))
    elif not include_archived:
        stmt = stmt.where(StoredFile.archived_at.is_(None))

    if sort == "created_asc":
        stmt = stmt.order_by(StoredFile.created_at.asc())
    elif sort == "name_asc":
        stmt = stmt.order_by(func.coalesce(StoredFile.display_name, StoredFile.original_filename).asc())
    elif sort == "size_desc":
        stmt = stmt.order_by(StoredFile.size_bytes.desc())
    else:
        stmt = stmt.order_by(StoredFile.created_at.desc())

    all_matching = list(await session.scalars(stmt))
    authorized: list[StoredFile] = []
    for f in all_matching:
        if await can_access_file(session, tenant, f, scope=scope):
            authorized.append(f)

    total = len(authorized)
    start = (page - 1) * page_size
    page_items = authorized[start : start + page_size]

    campus_map = {
        c.id: c.name
        for c in await session.scalars(select(Campus).where(Campus.school_id == tenant.school_id))
    }
    uploader_ids = {f.uploaded_by_user_id for f in page_items if f.uploaded_by_user_id}
    uploader_map = (
        {
            u.id: u.full_name
            for u in await session.scalars(select(User).where(User.id.in_(uploader_ids)))
        }
        if uploader_ids
        else {}
    )

    return StoredFilePage(
        items=[
            _file_summary(
                f,
                campus_name=campus_map.get(f.campus_id) if f.campus_id else None,
                uploaded_by_name=uploader_map.get(f.uploaded_by_user_id)
                if f.uploaded_by_user_id
                else None,
            )
            for f in page_items
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/files/{file_id}/details",
    response_model=StoredFileDetail,
    operation_id="getSchoolFileDetails",
)
async def get_school_file_details(
    file_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StoredFileDetail:
    session, tenant = tenant_db
    record = await session.scalar(
        select(StoredFile).where(
            StoredFile.school_id == tenant.school_id,
            StoredFile.id == file_id,
        )
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    deps = await find_file_dependencies(session, tenant.school_id, record.id)
    scope = await get_actor_file_scope(session, tenant)
    if not await can_access_file(session, tenant, record, scope=scope, deps=deps):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    campus_name = None
    if record.campus_id is not None:
        campus_name = await session.scalar(
            select(Campus.name).where(Campus.id == record.campus_id)
        )
    uploader_name = None
    if record.uploaded_by_user_id is not None:
        uploader_name = await session.scalar(
            select(User.full_name).where(User.id == record.uploaded_by_user_id)
        )

    is_fin = is_financial_file(record, deps)
    is_pay = is_payroll_file(record)
    can_delete = True
    blocked_reason: str | None = None
    if is_pay or is_fin:
        can_delete = False
        blocked_reason = "Financial and payroll evidence is protected and cannot be deleted."
    elif deps:
        can_delete = False
        blocked_reason = f"This file is currently linked to {len(deps)} active school record(s)."
    elif record.cleanup_status != "active":
        can_delete = False
        blocked_reason = f"File cleanup is already {record.cleanup_status}."
    elif not scope["can_manage_files"]:
        can_delete = False
        blocked_reason = "You do not have permission to delete files."

    base = _file_summary(record, campus_name=campus_name, uploaded_by_name=uploader_name)
    return StoredFileDetail(
        **base.model_dump(),
        dependencies=[
            FileDependencyOut(
                module=d.module,
                record_type=d.record_type,
                record_id=d.record_id,
                label=d.label,
                protected=d.protected,
            )
            for d in deps
        ],
        can_delete=can_delete,
        delete_blocked_reason=blocked_reason,
    )


@router.patch(
    "/files/{file_id}",
    response_model=StoredFileSummary,
    operation_id="updateSchoolFileMetadata",
)
async def update_school_file_metadata(
    file_id: uuid.UUID,
    body: FileMetadataUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StoredFileSummary:
    session, tenant = tenant_db
    record = await session.scalar(
        select(StoredFile)
        .where(StoredFile.school_id == tenant.school_id, StoredFile.id == file_id)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    deps = await find_file_dependencies(session, tenant.school_id, record.id)
    scope = await get_actor_file_scope(session, tenant)
    if not scope["can_manage_files"] or not await can_access_file(
        session, tenant, record, scope=scope, deps=deps
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    if record.cleanup_status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file is queued for deletion or has already been removed and cannot be edited.",
        )

    # Never allow downgrading classification of financial evidence
    if body.classification is not None and is_financial_file(record, deps) and body.classification != "financial_evidence":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Financial evidence classification cannot be downgraded.",
        )

    changes: dict[str, object] = {}
    if body.display_name is not None:
        record.display_name = body.display_name.strip()[:255]
        changes["display_name"] = record.display_name
    if body.description is not None:
        record.description = body.description.strip() or None
        changes["description"] = record.description
    if body.category is not None:
        record.category = body.category.strip().lower()[:64]
        changes["category"] = record.category
    if body.classification is not None:
        record.classification = body.classification
        changes["classification"] = record.classification
    if body.campus_id is not None:
        record.campus_id = body.campus_id
        changes["campus_id"] = str(body.campus_id)
    if body.document_date is not None:
        record.document_date = body.document_date
        changes["document_date"] = body.document_date.isoformat()

    record.edit_version = (record.edit_version or 1) + 1
    await session.flush()
    await session.refresh(record)

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="file.updated",
        target_type="stored_file",
        target_id=str(record.id),
        scope_campus_id=record.campus_id,
        metadata={"changes": changes},
    )
    return _file_summary(record)


@router.post(
    "/files/{file_id}/archive",
    response_model=StoredFileSummary,
    operation_id="archiveSchoolFile",
)
async def archive_school_file(
    file_id: uuid.UUID,
    body: FileArchiveRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StoredFileSummary:
    session, tenant = tenant_db
    record = await session.scalar(
        select(StoredFile)
        .where(StoredFile.school_id == tenant.school_id, StoredFile.id == file_id)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    deps = await find_file_dependencies(session, tenant.school_id, record.id)
    scope = await get_actor_file_scope(session, tenant)
    if not scope["can_manage_files"] or not await can_access_file(
        session, tenant, record, scope=scope, deps=deps
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    if record.cleanup_status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file is queued for deletion or has already been removed and cannot be archived.",
        )

    if record.archived_at is None:
        record.archived_at = datetime.now(timezone.utc)
        record.archived_by_user_id = tenant.user_id
        record.archive_reason = (body.reason or "").strip() or None
        await session.flush()
        await session.refresh(record)
        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="file.archived",
            target_type="stored_file",
            target_id=str(record.id),
            reason=record.archive_reason,
            metadata={"filename": record.display_name or record.original_filename},
        )
    return _file_summary(record)


@router.post(
    "/files/{file_id}/restore",
    response_model=StoredFileSummary,
    operation_id="restoreSchoolFile",
)
async def restore_school_file(
    file_id: uuid.UUID,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> StoredFileSummary:
    session, tenant = tenant_db
    record = await session.scalar(
        select(StoredFile)
        .where(StoredFile.school_id == tenant.school_id, StoredFile.id == file_id)
        .with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    deps = await find_file_dependencies(session, tenant.school_id, record.id)
    scope = await get_actor_file_scope(session, tenant)
    if not scope["can_manage_files"] or not await can_access_file(
        session, tenant, record, scope=scope, deps=deps
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

    if record.cleanup_status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This file is queued for deletion or has already been removed and cannot be restored.",
        )

    if record.archived_at is not None:
        record.archived_at = None
        record.archived_by_user_id = None
        record.archive_reason = None
        await session.flush()
        await session.refresh(record)
        await record_audit_event(
            session,
            school_id=tenant.school_id,
            actor_user_id=tenant.user_id,
            actor_context=tenant.context_type,
            action="file.restored",
            target_type="stored_file",
            target_id=str(record.id),
            metadata={"filename": record.display_name or record.original_filename},
        )
    return _file_summary(record)


@router.delete(
    "/files/{file_id}",
    response_model=StoredFileSummary,
    operation_id="deleteSchoolFile",
)
async def delete_school_file(
    file_id: uuid.UUID,
    request: Request,
    school_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> StoredFileSummary:
    """Guarded two-phase delete: blocks financial/payroll/linked files, commits cleanup job before unlink."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    cleanup_job_id: uuid.UUID | None = None

    # Phase 1: Authorize, verify no dependencies, mark pending_cleanup, and enqueue durable job.
    async with session_factory() as session:
        async with session.begin():
            tenant = await resolve_school_membership(
                session,
                user_id=user_id,
                school_id=school_id,
                context_type=(
                    request.state.active_context_type
                    if request.state.active_school_id == school_id
                    else None
                ),
                use_runtime_role=settings.enforce_runtime_role,
            )
            record = await session.scalar(
                select(StoredFile)
                .where(StoredFile.school_id == tenant.school_id, StoredFile.id == file_id)
                .with_for_update()
            )
            if record is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

            deps = await find_file_dependencies(session, tenant.school_id, record.id)
            scope = await get_actor_file_scope(session, tenant)
            if not scope["can_manage_files"] or not await can_access_file(
                session, tenant, record, scope=scope, deps=deps
            ):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")

            if is_payroll_file(record) or is_financial_file(record, deps):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Financial and payroll evidence is protected and cannot be deleted.",
                )
            if deps:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Cannot delete this file because it is linked to {len(deps)} active school record(s). Archive it instead.",
                )

            if record.cleanup_status == "active":
                bucket = "approved" if record.scan_status == "approved" else "quarantine"
                cj = StorageCleanupJob(
                    school_id=tenant.school_id,
                    target_type="stored_file",
                    target_id=record.id,
                    storage_key=record.storage_key,
                    storage_bucket=bucket,
                    status="pending",
                    bytes_expected=max(0, int(record.size_bytes or 0)),
                    requested_by_user_id=tenant.user_id,
                )
                session.add(cj)
                record.cleanup_status = "pending_cleanup"
                await session.flush()
                cleanup_job_id = cj.id
                await record_audit_event(
                    session,
                    school_id=tenant.school_id,
                    actor_user_id=tenant.user_id,
                    actor_context=tenant.context_type,
                    action="file.delete_queued",
                    target_type="stored_file",
                    target_id=str(record.id),
                    metadata={"filename": record.display_name or record.original_filename},
                )

    # Phase 2: Safely unlink physical file in a separate committed transaction.
    if cleanup_job_id is not None:
        async with session_factory() as cleanup_db:
            async with cleanup_db.begin():
                await set_transaction_school_context(
                    cleanup_db,
                    school_id,
                    use_runtime_role=settings.enforce_runtime_role,
                )
                await process_cleanup_jobs_for_school(
                    cleanup_db,
                    school_id=school_id,
                    storage_root=Path(settings.local_storage_root),
                    job_ids=[cleanup_job_id],
                )

    async with session_factory() as read_db:
        async with read_db.begin():
            await set_transaction_school_context(
                read_db,
                school_id,
                use_runtime_role=settings.enforce_runtime_role,
            )
            fresh = await read_db.get(StoredFile, file_id)
            assert fresh is not None
            return _file_summary(fresh)


@router.get("/files/{file_id}", operation_id="downloadSchoolFile")
async def download_school_file(
    file_id: uuid.UUID,
    request: Request,
    inline: bool = Query(default=False),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    record = await session.scalar(
        select(StoredFile).where(
            StoredFile.school_id == tenant.school_id,
            StoredFile.id == file_id,
        )
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    deps = await find_file_dependencies(session, tenant.school_id, record.id)
    scope = await get_actor_file_scope(session, tenant)
    if not await can_access_file(session, tenant, record, scope=scope, deps=deps):
        if is_payroll_file(record):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Payroll documents require payroll.read permission.",
            )
        if is_financial_file(record, deps):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Financial documents require authorized finance permissions (fees.collect or fees.refund).",
            )
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    if record.scan_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="File is quarantined or rejected and cannot be downloaded",
        )
    if record.cleanup_status != "active":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="This file is queued for deletion or has already been removed.",
        )

    response = file_response(record, request.app.state.settings, inline=inline)
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="file.previewed" if inline else "file.downloaded",
        target_type="stored_file",
        target_id=str(record.id),
        scope_campus_id=record.campus_id,
        metadata={"filename": record.display_name or record.original_filename},
    )

    return response


# ---------------------------------------------------------------------------
# Activity History (Audit Events)
# ---------------------------------------------------------------------------


@router.get(
    "/audit-events",
    response_model=list[AuditEventSummary],
    operation_id="listAuditEvents",
)
async def list_audit_events(
    action: str | None = Query(default=None, max_length=100),
    target_type: str | None = Query(default=None, max_length=64),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[AuditEventSummary]:
    session, tenant = tenant_db
    if not await has_permission(session, tenant, "audit.read"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: audit.read")

    allowed_campuses = await campuses_in_scope(session, tenant, "audit.read")
    filters = [AuditEvent.school_id == tenant.school_id]
    if allowed_campuses is not None:
        filters.append(AuditEvent.scope_campus_id.in_(list(allowed_campuses)))
    if action and action.strip():
        filters.append(AuditEvent.action.ilike(f"%{action.strip()}%"))
    if target_type and target_type.strip():
        filters.append(AuditEvent.target_type == target_type.strip())
    if from_date is not None:
        filters.append(
            AuditEvent.occurred_at >= datetime(from_date.year, from_date.month, from_date.day, tzinfo=timezone.utc)
        )
    if to_date is not None:
        filters.append(
            AuditEvent.occurred_at < datetime(to_date.year, to_date.month, to_date.day, tzinfo=timezone.utc) + timedelta(days=1)
        )

    rows = (
        await session.execute(
            select(AuditEvent, User.full_name)
            .outerjoin(User, User.id == AuditEvent.actor_user_id)
            .where(*filters)
            .order_by(AuditEvent.occurred_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()
    items: list[AuditEventSummary] = []
    for ev, actor_name in rows:
        item = AuditEventSummary.model_validate(ev)
        item.actor_name = actor_name
        items.append(item)
    return items


@router.get(
    "/audit-events/browse",
    response_model=AuditEventPage,
    operation_id="browseAuditEvents",
)
async def browse_audit_events(
    search: str | None = Query(default=None, max_length=120),
    action: str | None = Query(default=None, max_length=100),
    target_type: str | None = Query(default=None, max_length=64),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> AuditEventPage:
    session, tenant = tenant_db
    if not await has_permission(session, tenant, "audit.read"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: audit.read")

    allowed_campuses = await campuses_in_scope(session, tenant, "audit.read")
    filters = [AuditEvent.school_id == tenant.school_id]
    if allowed_campuses is not None:
        filters.append(AuditEvent.scope_campus_id.in_(list(allowed_campuses)))
    if action and action.strip():
        filters.append(AuditEvent.action.ilike(f"%{action.strip()}%"))
    if search and search.strip():
        like = f"%{search.strip()}%"
        filters.append(
            or_(
                AuditEvent.action.ilike(like),
                AuditEvent.target_type.ilike(like),
                AuditEvent.reason.ilike(like),
            )
        )
    if target_type and target_type.strip():
        filters.append(AuditEvent.target_type == target_type.strip())
    if from_date is not None:
        filters.append(
            AuditEvent.occurred_at >= datetime(from_date.year, from_date.month, from_date.day, tzinfo=timezone.utc)
        )
    if to_date is not None:
        filters.append(
            AuditEvent.occurred_at < datetime(to_date.year, to_date.month, to_date.day, tzinfo=timezone.utc) + timedelta(days=1)
        )

    total = int(await session.scalar(select(func.count(AuditEvent.id)).where(*filters)) or 0)
    rows = (
        await session.execute(
            select(AuditEvent, User.full_name)
            .outerjoin(User, User.id == AuditEvent.actor_user_id)
            .where(*filters)
            .order_by(AuditEvent.occurred_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items: list[AuditEventSummary] = []
    for ev, actor_name in rows:
        item = AuditEventSummary.model_validate(ev)
        item.actor_name = actor_name
        items.append(item)
    return AuditEventPage(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/files-activity",
    response_model=AuditEventPage,
    operation_id="listFilesActivityHistory",
)
async def list_files_activity_history(
    action: str | None = Query(default=None, max_length=100),
    target_type: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> AuditEventPage:
    """Paginated activity history filtered to file, export, and retention events."""
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "audit.read")
        or await has_permission(session, tenant, "roles.read")
        or await has_permission(session, tenant, "roles.manage")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: audit.read")

    base_filter = [
        AuditEvent.school_id == tenant.school_id,
        AuditEvent.target_type.in_(("stored_file", "export_job", "retention_policy")),
    ]
    if action and action.strip():
        base_filter.append(AuditEvent.action == action.strip())
    if target_type and target_type.strip():
        base_filter.append(AuditEvent.target_type == target_type.strip())
    if search and search.strip():
        like = f"%{search.strip()}%"
        base_filter.append(or_(AuditEvent.action.ilike(like), AuditEvent.reason.ilike(like)))

    total = int(await session.scalar(select(func.count(AuditEvent.id)).where(*base_filter)) or 0)
    rows = (
        await session.execute(
            select(AuditEvent, User.full_name)
            .outerjoin(User, User.id == AuditEvent.actor_user_id)
            .where(*base_filter)
            .order_by(AuditEvent.occurred_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    items: list[AuditEventSummary] = []
    for ev, actor_name in rows:
        data = AuditEventSummary.model_validate(ev)
        data.actor_name = actor_name
        items.append(data)

    return AuditEventPage(items=items, total=total, page=page, page_size=page_size)


# ---------------------------------------------------------------------------
# Exports (School Configuration Portability + Custom Data Export Wizard)
# ---------------------------------------------------------------------------


@router.get(
    "/exports/datasets",
    response_model=list[ExportDatasetOption],
    operation_id="listExportableDatasets",
)
async def list_exportable_datasets_endpoint(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> list[ExportDatasetOption]:
    session, tenant = tenant_db
    rows = await list_exportable_datasets(session, tenant)
    return [ExportDatasetOption(**r) for r in rows]


@router.post(
    "/exports/data",
    response_model=ExportJobSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createDataExportBundle",
)
async def create_data_export_bundle_endpoint(
    body: DataExportCreateRequest,
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> Response:
    session, tenant = tenant_db
    clean_key = idempotency_key.strip()
    if not clean_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A valid Idempotency-Key header is required to create an export.",
        )
    req_hash = compute_request_hash(
        {
            "export_type": "custom_data_export",
            "export_name": body.export_name.strip(),
            "datasets": sorted(body.datasets),
            "export_format": body.export_format,
        }
    )
    prior = await check_idempotency_receipt(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        operation="createDataExportBundle",
        idempotency_key=clean_key,
        request_hash=req_hash,
    )
    if prior is not None:
        # Recheck access before returning a cached job after a role or plan change.
        await require_export_datasets(session, tenant, body.datasets)
        return JSONResponse(status_code=prior.response_status, content=prior.response_body)

    settings = request.app.state.settings
    job = await create_data_export_bundle(
        session,
        tenant,
        storage_root=settings.local_storage_root,
        export_name=body.export_name,
        dataset_keys=body.datasets,
        export_format=body.export_format,
    )
    requester_name = await session.scalar(select(User.full_name).where(User.id == tenant.user_id))
    summary_payload = _export_job_summary(
        job, settings.local_storage_root, created_by_name=requester_name
    ).model_dump(mode="json")

    await store_idempotency_receipt(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        operation="createDataExportBundle",
        idempotency_key=clean_key,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=summary_payload,
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=summary_payload)


@router.post(
    "/exports",
    response_model=ExportJobSummary,
    status_code=status.HTTP_201_CREATED,
    operation_id="createSchoolExport",
)
async def create_school_export(
    request: Request,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=128),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> Response:
    session, tenant = tenant_db
    clean_key = idempotency_key.strip()
    if not clean_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A valid Idempotency-Key header is required to create an export.",
        )
    req_hash = compute_request_hash({"export_type": "school_portability"})
    prior = await check_idempotency_receipt(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        operation="createSchoolExport",
        idempotency_key=clean_key,
        request_hash=req_hash,
    )
    if prior is not None:
        return JSONResponse(status_code=prior.response_status, content=prior.response_body)

    school = await session.scalar(select(School).where(School.id == tenant.school_id))
    assert school is not None

    campuses = (
        await session.scalars(select(Campus).where(Campus.school_id == tenant.school_id))
    ).all()
    roles = (await session.scalars(select(Role).where(Role.school_id == tenant.school_id))).all()
    memberships = (
        await session.scalars(select(Membership).where(Membership.school_id == tenant.school_id))
    ).all()
    years = (
        await session.scalars(select(SchoolYear).where(SchoolYear.school_id == tenant.school_id))
    ).all()
    terms = (await session.scalars(select(Term).where(Term.school_id == tenant.school_id))).all()
    classes = (
        await session.scalars(select(ClassLevel).where(ClassLevel.school_id == tenant.school_id))
    ).all()
    sections = (
        await session.scalars(select(Section).where(Section.school_id == tenant.school_id))
    ).all()
    subjects = (
        await session.scalars(select(Subject).where(Subject.school_id == tenant.school_id))
    ).all()
    calendars = (
        await session.scalars(
            select(SchoolCalendar).where(SchoolCalendar.school_id == tenant.school_id)
        )
    ).all()
    school_settings = (
        await session.scalars(select(SchoolSetting).where(SchoolSetting.school_id == tenant.school_id))
    ).all()
    files = (
        await session.scalars(
            select(StoredFile).where(
                StoredFile.school_id == tenant.school_id, StoredFile.scan_status == "approved"
            )
        )
    ).all()
    audits = (
        await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.school_id == tenant.school_id)
            .order_by(AuditEvent.occurred_at.asc())
        )
    ).all()

    row_counts = {
        "campuses": len(campuses),
        "roles": len(roles),
        "memberships": len(memberships),
        "school_years": len(years),
        "terms": len(terms),
        "class_levels": len(classes),
        "sections": len(sections),
        "subjects": len(subjects),
        "school_calendars": len(calendars),
        "school_settings": len(school_settings),
        "stored_files": len(files),
        "audit_events": len(audits),
    }

    now = datetime.now(timezone.utc)
    export_uuid = uuid.uuid4()
    bundle_key = f"{tenant.school_id}/{export_uuid}.zip"
    settings = request.app.state.settings
    export_dir = Path(settings.local_storage_root) / "exports" / str(tenant.school_id)
    export_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = export_dir / f"{export_uuid}.zip"

    manifest = {
        "export_id": str(export_uuid),
        "export_type": "school_portability",
        "school_id": str(school.id),
        "school_slug": school.slug,
        "school_name": school.name,
        "exported_at": now.isoformat(),
        "row_counts": row_counts,
        "notes": "School configuration snapshot and summary counts. Use Data Export Wizard for full student/finance/staff datasets.",
    }
    payload = {
        "campuses": [{"id": str(c.id), "code": c.code, "name": c.name} for c in campuses],
        "roles": [{"id": str(r.id), "code": r.code, "name": r.name} for r in roles],
        "school_years": [
            {"id": str(y.id), "code": y.code, "starts_on": y.starts_on.isoformat(), "ends_on": y.ends_on.isoformat()}
            for y in years
        ],
        "sections": [{"id": str(s.id), "code": s.code, "name": s.name} for s in sections],
        "settings": [{"key": st.key, "version": st.version, "value": st.value} for st in school_settings],
    }

    with zipfile.ZipFile(bundle_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        zf.writestr("data/school_export.json", json.dumps(payload, indent=2))

    job = ExportJob(
        id=export_uuid,
        school_id=tenant.school_id,
        requested_by_user_id=tenant.user_id,
        export_type="school_portability",
        export_name="School Configuration Snapshot",
        export_format="zip",
        status="completed",
        row_counts=row_counts,
        bundle_storage_key=bundle_key,
        expires_at=now + timedelta(hours=24),
        completed_at=now,
    )
    session.add(job)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="export.created",
        target_type="export_job",
        target_id=str(job.id),
        metadata={"row_counts": row_counts},
    )
    await enqueue_outbox_event(
        session,
        school_id=tenant.school_id,
        event_type="export.completed",
        aggregate_type="export_job",
        aggregate_id=str(job.id),
        payload={"export_id": str(job.id), "row_counts": row_counts},
    )
    requester_name = await session.scalar(select(User.full_name).where(User.id == tenant.user_id))
    summary_payload = _export_job_summary(
        job, settings.local_storage_root, created_by_name=requester_name
    ).model_dump(mode="json")
    await store_idempotency_receipt(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        operation="createSchoolExport",
        idempotency_key=clean_key,
        request_hash=req_hash,
        response_status=status.HTTP_201_CREATED,
        response_body=summary_payload,
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=summary_payload)


@router.get("/exports", response_model=list[ExportJobSummary], operation_id="listSchoolExports")
async def list_school_exports(
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> list[ExportJobSummary]:
    session, tenant = tenant_db
    storage_root = request.app.state.settings.local_storage_root
    rows = (
        await session.execute(
            select(ExportJob, User.full_name)
            .outerjoin(User, User.id == ExportJob.requested_by_user_id)
            .where(ExportJob.school_id == tenant.school_id)
            .order_by(ExportJob.created_at.desc())
            .limit(100)
        )
    ).all()
    visible: list[ExportJobSummary] = []
    for job, name in rows:
        if await can_access_export_datasets(session, tenant, job):
            visible.append(_export_job_summary(job, storage_root, created_by_name=name))
    return visible


@router.get("/exports/browse", response_model=ExportJobPage, operation_id="browseSchoolExports")
async def browse_school_exports(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    export_type: str | None = Query(default=None, max_length=64),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> ExportJobPage:
    session, tenant = tenant_db
    storage_root = request.app.state.settings.local_storage_root
    filters = [ExportJob.school_id == tenant.school_id]
    if status_filter and status_filter.strip():
        filters.append(ExportJob.status == status_filter.strip().lower())
    if export_type and export_type.strip():
        filters.append(ExportJob.export_type == export_type.strip().lower())
    if search and search.strip():
        filters.append(ExportJob.export_name.ilike(f"%{search.strip()}%"))

    all_rows = (
        await session.execute(
            select(ExportJob, User.full_name)
            .outerjoin(User, User.id == ExportJob.requested_by_user_id)
            .where(*filters)
            .order_by(desc(ExportJob.created_at))
        )
    ).all()
    authorized_rows: list[tuple[ExportJob, str | None]] = []
    for job, name in all_rows:
        if await can_access_export_datasets(session, tenant, job):
            authorized_rows.append((job, name))
    total = len(authorized_rows)
    start = (page - 1) * page_size
    page_rows = authorized_rows[start : start + page_size]
    return ExportJobPage(
        items=[_export_job_summary(job, storage_root, created_by_name=name) for job, name in page_rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/exports/{export_id}/download", operation_id="downloadSchoolExport")
async def download_school_export(
    export_id: uuid.UUID,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> Response:
    session, tenant = tenant_db
    job = await session.scalar(
        select(ExportJob).where(
            ExportJob.school_id == tenant.school_id,
            ExportJob.id == export_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")
    # Revalidate every underlying dataset permission & entitlement before serving bytes
    await assert_can_access_export_datasets(session, tenant, job)
    if job.revoked_at is not None or job.status == "revoked":
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Export link has been revoked")
    if job.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Export link has expired")

    settings = request.app.state.settings
    bundle_path = safe_resolve(Path(settings.local_storage_root), "exports", job.bundle_storage_key)
    if bundle_path is None or not bundle_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export archive missing")

    content = bundle_path.read_bytes()
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="export.downloaded",
        target_type="export_job",
        target_id=str(job.id),
    )
    return Response(
        content=content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="taleemos-export-{job.id}.zip"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post(
    "/exports/{export_id}/revoke",
    response_model=ExportJobSummary,
    operation_id="revokeSchoolExport",
)
async def revoke_school_export(
    export_id: uuid.UUID,
    request: Request,
    school_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> ExportJobSummary:
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    cleanup_job_id: uuid.UUID | None = None
    requester_name: str | None = None

    # Phase 1: Authorize, mark revoked, and enqueue durable cleanup job (NO physical unlink yet).
    async with session_factory() as session:
        async with session.begin():
            tenant = await resolve_school_membership(
                session,
                user_id=user_id,
                school_id=school_id,
                context_type=(
                    request.state.active_context_type
                    if request.state.active_school_id == school_id
                    else None
                ),
                use_runtime_role=settings.enforce_runtime_role,
            )
            if not await has_permission(
                session, tenant, "records.export", require_school_wide=True
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Permission denied: records.export",
                )
            job = await session.scalar(
                select(ExportJob).where(
                    ExportJob.school_id == tenant.school_id,
                    ExportJob.id == export_id,
                )
            )
            if job is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND, detail="Export not found"
                )
            if job.revoked_at is None:
                job.revoked_at = datetime.now(timezone.utc)
                job.status = "revoked"
                job.cleanup_status = "pending_cleanup"
                cj = StorageCleanupJob(
                    school_id=tenant.school_id,
                    target_type="export_job",
                    target_id=job.id,
                    storage_key=job.bundle_storage_key,
                    storage_bucket="exports",
                    status="pending",
                    requested_by_user_id=tenant.user_id,
                )
                session.add(cj)
                await session.flush()
                cleanup_job_id = cj.id
                await record_audit_event(
                    session,
                    school_id=tenant.school_id,
                    actor_user_id=tenant.user_id,
                    actor_context=tenant.context_type,
                    action="export.revoked",
                    target_type="export_job",
                    target_id=str(job.id),
                )
            requester_name = (
                await session.scalar(
                    select(User.full_name).where(User.id == job.requested_by_user_id)
                )
                if job.requested_by_user_id is not None
                else None
            )

    # Phase 2: Physical archive removal runs in a separate transaction AFTER Phase 1 commits.
    if cleanup_job_id is not None:
        async with session_factory() as cleanup_db:
            async with cleanup_db.begin():
                await set_transaction_school_context(
                    cleanup_db,
                    school_id,
                    use_runtime_role=settings.enforce_runtime_role,
                )
                await process_cleanup_jobs_for_school(
                    cleanup_db,
                    school_id=school_id,
                    storage_root=Path(settings.local_storage_root),
                    job_ids=[cleanup_job_id],
                )

    async with session_factory() as read_db:
        async with read_db.begin():
            await set_transaction_school_context(
                read_db,
                school_id,
                use_runtime_role=settings.enforce_runtime_role,
            )
            fresh_job = await read_db.get(ExportJob, export_id)
            assert fresh_job is not None
            return _export_job_summary(
                fresh_job,
                settings.local_storage_root,
                created_by_name=requester_name,
            )


# ---------------------------------------------------------------------------
# Retention Policies, Read-Only Preview, Manual Run, Execution History
# ---------------------------------------------------------------------------


@router.get(
    "/retention",
    response_model=list[RetentionPolicySummary],
    operation_id="listRetentionPolicies",
)
async def list_retention_policies(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[RetentionPolicySummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "records.export")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    rows = (
        await session.scalars(
            select(RetentionPolicy)
            .where(RetentionPolicy.school_id == tenant.school_id)
            .order_by(RetentionPolicy.category.asc())
        )
    ).all()
    return [RetentionPolicySummary.model_validate(r) for r in rows]


@router.put(
    "/retention/{category}",
    response_model=RetentionPolicySummary,
    operation_id="upsertRetentionPolicy",
)
async def upsert_retention_policy(
    category: RetentionCategory,
    body: RetentionPolicyUpdateRequest,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("setup.manage", require_school_wide=True)
    ),
) -> RetentionPolicySummary:
    session, tenant = tenant_db
    if category == "audit_events" and body.retention_days < 30:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Audit event retention must be at least 30 days",
        )
    row = await session.scalar(
        select(RetentionPolicy).where(
            RetentionPolicy.school_id == tenant.school_id,
            RetentionPolicy.category == category,
        )
    )
    if row is None:
        row = RetentionPolicy(
            school_id=tenant.school_id,
            category=category,
            name=(body.name or category.replace("_", " ").title()).strip()[:120],
            description=(body.description or "").strip() or None,
            retention_days=body.retention_days,
            is_enabled=False if category == "audit_events" else body.is_enabled,
            updated_by_user_id=tenant.user_id,
        )
        session.add(row)
    else:
        if body.name is not None:
            row.name = body.name.strip()[:120]
        if body.description is not None:
            row.description = body.description.strip() or None
        row.retention_days = body.retention_days
        row.is_enabled = False if category == "audit_events" else body.is_enabled
        row.updated_by_user_id = tenant.user_id
    await session.flush()
    await session.refresh(row)

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="retention.updated",
        target_type="retention_policy",
        target_id=category,
        metadata={
            "category": category,
            "retention_days": body.retention_days,
            "is_enabled": row.is_enabled,
        },
    )
    return RetentionPolicySummary.model_validate(row)


@router.get(
    "/retention/{category}/preview",
    response_model=RetentionPreviewOut,
    operation_id="previewRetentionCleanup",
)
async def preview_retention_cleanup_endpoint(
    category: RetentionCategory,
    request: Request,
    retention_days: int | None = Query(default=None, ge=1, le=3650),
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("setup.manage", require_school_wide=True)
    ),
) -> RetentionPreviewOut:
    session, tenant = tenant_db
    days = retention_days
    if days is None:
        pol = await session.scalar(
            select(RetentionPolicy).where(
                RetentionPolicy.school_id == tenant.school_id,
                RetentionPolicy.category == category,
            )
        )
        days = pol.retention_days if pol else 365
    res = await preview_retention_cleanup(
        session,
        school_id=tenant.school_id,
        category=category,
        retention_days=days,
        storage_root=Path(request.app.state.settings.local_storage_root),
    )
    return RetentionPreviewOut(
        category=res.category,
        retention_days=res.retention_days,
        candidates_count=res.candidates_count,
        protected_count=res.protected_count,
        recoverable_bytes=res.recoverable_bytes,
        skip_reasons=res.skip_reasons,
        sample_candidates=[
            RetentionPreviewItemOut(**item.__dict__) for item in res.sample_candidates
        ],
    )


@router.post(
    "/retention/{category}/run",
    response_model=RetentionExecutionLogOut,
    operation_id="runRetentionCleanup",
)
async def run_retention_cleanup_endpoint(
    category: RetentionCategory,
    request: Request,
    school_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_authenticated_user_id),
) -> RetentionExecutionLogOut:
    """Queue and execute safe two-phase retention cleanup across separate DB transactions."""
    settings = request.app.state.settings
    session_factory = request.app.state.db_session_factory
    storage_root = Path(settings.local_storage_root)
    queued_ids: list[uuid.UUID] = []
    log_id: uuid.UUID
    actor_name: str | None = None

    # Phase 1: Durably commit cleanup jobs & execution log BEFORE any physical unlink.
    async with session_factory() as session:
        async with session.begin():
            tenant = await resolve_school_membership(
                session,
                user_id=user_id,
                school_id=school_id,
                context_type=(
                    request.state.active_context_type
                    if request.state.active_school_id == school_id
                    else None
                ),
                use_runtime_role=settings.enforce_runtime_role,
            )
            if not await has_permission(
                session, tenant, "setup.manage", require_school_wide=True
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Permission denied: setup.manage",
                )
            pol = await session.scalar(
                select(RetentionPolicy).where(
                    RetentionPolicy.school_id == tenant.school_id,
                    RetentionPolicy.category == category,
                )
            )
            if pol is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Save a retention policy for this category before running cleanup.",
                )
            queued_ids, log = await queue_policy_cleanup(
                session,
                school_id=tenant.school_id,
                policy=pol,
                category=category,
                retention_days=pol.retention_days,
                trigger_type="manual",
                actor_user_id=tenant.user_id,
                storage_root=storage_root,
            )
            log_id = log.id
            actor_name = await session.scalar(
                select(User.full_name).where(User.id == tenant.user_id)
            )

    # Phase 2: Perform physical unlink in a separate committed transaction.
    if queued_ids:
        async with session_factory() as cleanup_db:
            async with cleanup_db.begin():
                await set_transaction_school_context(
                    cleanup_db,
                    school_id,
                    use_runtime_role=settings.enforce_runtime_role,
                )
                log_row = await cleanup_db.get(RetentionExecutionLog, log_id)
                await process_cleanup_jobs_for_school(
                    cleanup_db,
                    school_id=school_id,
                    storage_root=storage_root,
                    job_ids=queued_ids,
                    log=log_row,
                )

    async with session_factory() as read_db:
        async with read_db.begin():
            await set_transaction_school_context(
                read_db,
                school_id,
                use_runtime_role=settings.enforce_runtime_role,
            )
            refreshed_log = await read_db.get(RetentionExecutionLog, log_id)
            assert refreshed_log is not None
            out = RetentionExecutionLogOut.model_validate(refreshed_log)
            out.executed_by_name = actor_name
            return out


@router.get(
    "/retention/executions",
    response_model=list[RetentionExecutionLogOut],
    operation_id="listRetentionExecutions",
)
async def list_retention_executions(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("setup.manage", require_school_wide=True)
    ),
) -> list[RetentionExecutionLogOut]:
    session, tenant = tenant_db
    rows = (
        await session.execute(
            select(RetentionExecutionLog, User.full_name)
            .outerjoin(User, User.id == RetentionExecutionLog.executed_by_user_id)
            .where(RetentionExecutionLog.school_id == tenant.school_id)
            .order_by(RetentionExecutionLog.executed_at.desc())
            .limit(50)
        )
    ).all()
    items: list[RetentionExecutionLogOut] = []
    for log, uname in rows:
        out = RetentionExecutionLogOut.model_validate(log)
        out.executed_by_name = uname
        items.append(out)
    return items


@router.get(
    "/outbox/dead-letter",
    response_model=list[DeadLetterEventSummary],
    operation_id="listSchoolDeadLetterEvents",
)
async def list_school_dead_letter_events(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[DeadLetterEventSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "audit.read")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied")
    rows = (
        await session.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.school_id == tenant.school_id,
                OutboxEvent.status == "dead_letter",
            )
            .order_by(OutboxEvent.created_at.desc())
            .limit(100)
        )
    ).all()
    return [DeadLetterEventSummary.model_validate(r) for r in rows]
