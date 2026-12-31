import base64
import binascii
import json
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.idempotency import (
    check_idempotency_receipt,
    compute_request_hash,
    store_idempotency_receipt,
)
from app.core.outbox import enqueue_outbox_event
from app.core.policy import has_permission, require_permission
from app.core.tenancy import TenantContext, get_tenant_db
from app.modules.files.download import file_response
from app.modules.files.models import AuditEvent, ExportJob, RetentionPolicy, StoredFile
from app.modules.platform.schemas import DeadLetterEventSummary
from app.workers.models import OutboxEvent
from app.modules.files.scanner import quarantine_and_scan_file
from app.modules.files.schemas import (
    AuditEventSummary,
    ExportJobSummary,
    FileUploadRequest,
    RetentionCategory,
    RetentionPolicySummary,
    RetentionPolicyUpdateRequest,
    StoredFileSummary,
)
from app.modules.setup.models import (
    ClassLevel,
    SchoolCalendar,
    SchoolSetting,
    Section,
    Subject,
    Term,
)
from app.modules.tenancy.models import Campus, Membership, Role, School, SchoolYear, User


def _export_job_summary(
    job: ExportJob,
    storage_root: str,
    *,
    created_by_name: str | None = None,
) -> ExportJobSummary:
    file_size: int | None = None
    if job.revoked_at is None and job.status != "revoked":
        bundle_path = Path(storage_root) / "exports" / job.bundle_storage_key
        if bundle_path.is_file():
            file_size = bundle_path.stat().st_size
    return ExportJobSummary(
        id=job.id,
        school_id=job.school_id,
        export_type=job.export_type,
        status=job.status,
        row_counts=job.row_counts or {},
        created_by_name=created_by_name,
        file_size_bytes=file_size,
        expires_at=job.expires_at,
        revoked_at=job.revoked_at,
        created_at=job.created_at,
    )

router = APIRouter(prefix="/schools/{school_id}", tags=["files-and-audit"])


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

    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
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
    )

    record = StoredFile(
        school_id=tenant.school_id,
        uploaded_by_user_id=tenant.user_id,
        original_filename=outcome.original_filename,
        storage_key=outcome.storage_key,
        declared_content_type=body.content_type.strip().lower(),
        detected_content_type=outcome.detected_content_type,
        size_bytes=outcome.size_bytes,
        sha256_hex=outcome.sha256_hex,
        scan_status=outcome.scan_status,
        rejection_reason=outcome.rejection_reason,
        reviewed_at=datetime.now(timezone.utc),
    )
    session.add(record)
    await session.flush()

    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="file.uploaded" if outcome.scan_status == "approved" else "file.rejected",
        target_type="stored_file",
        target_id=str(record.id),
        reason=outcome.rejection_reason,
        metadata={
            "filename": outcome.original_filename,
            "detected_content_type": outcome.detected_content_type,
            "size_bytes": outcome.size_bytes,
            "scan_status": outcome.scan_status,
        },
    )

    summary = StoredFileSummary.model_validate(record)
    code = (
        status.HTTP_201_CREATED
        if outcome.scan_status == "approved"
        else status.HTTP_422_UNPROCESSABLE_ENTITY
    )
    return JSONResponse(status_code=code, content=summary.model_dump(mode="json"))


@router.get("/files", response_model=list[StoredFileSummary], operation_id="listSchoolFiles")
async def list_school_files(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[StoredFileSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "files.read")
        or await has_permission(session, tenant, "files.upload")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    rows = (
        await session.scalars(
            select(StoredFile)
            .where(StoredFile.school_id == tenant.school_id)
            .order_by(StoredFile.created_at.desc())
            .limit(100)
        )
    ).all()
    return [StoredFileSummary.model_validate(r) for r in rows]


@router.get("/files/{file_id}", operation_id="downloadSchoolFile")
async def download_school_file(
    file_id: uuid.UUID,
    request: Request,
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> Response:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "files.read")
        or await has_permission(session, tenant, "setup.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: files.read")

    record = await session.scalar(
        select(StoredFile).where(
            StoredFile.school_id == tenant.school_id,
            StoredFile.id == file_id,
        )
    )
    if record is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")

    if record.scan_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="File is quarantined or rejected and cannot be downloaded",
        )

    response = file_response(record, request.app.state.settings)
    await record_audit_event(
        session,
        school_id=tenant.school_id,
        actor_user_id=tenant.user_id,
        actor_context=tenant.context_type,
        action="file.downloaded",
        target_type="stored_file",
        target_id=str(record.id),
        metadata={"filename": record.original_filename},
    )

    return response


@router.get(
    "/audit-events",
    response_model=list[AuditEventSummary],
    operation_id="listAuditEvents",
)
async def list_audit_events(
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(get_tenant_db),
) -> list[AuditEventSummary]:
    session, tenant = tenant_db
    if not (
        await has_permission(session, tenant, "audit.read")
        or await has_permission(session, tenant, "roles.read")
        or await has_permission(session, tenant, "roles.manage")
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Permission denied: audit.read")

    rows = (
        await session.scalars(
            select(AuditEvent)
            .where(AuditEvent.school_id == tenant.school_id)
            .order_by(AuditEvent.occurred_at.desc())
            .limit(100)
        )
    ).all()
    return [AuditEventSummary.model_validate(r) for r in rows]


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
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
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
        "school_id": str(school.id),
        "school_slug": school.slug,
        "school_name": school.name,
        "exported_at": now.isoformat(),
        "row_counts": row_counts,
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
        status="completed",
        row_counts=row_counts,
        bundle_storage_key=bundle_key,
        expires_at=now + timedelta(hours=24),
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
            .limit(50)
        )
    ).all()
    return [_export_job_summary(job, storage_root, created_by_name=name) for job, name in rows]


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
    if job.revoked_at is not None or job.status == "revoked":
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Export link has been revoked")
    if job.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Export link has expired")

    settings = request.app.state.settings
    bundle_path = Path(settings.local_storage_root) / "exports" / job.bundle_storage_key
    if not bundle_path.is_file():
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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(
        require_permission("records.export", require_school_wide=True)
    ),
) -> ExportJobSummary:
    session, tenant = tenant_db
    job = await session.scalar(
        select(ExportJob).where(
            ExportJob.school_id == tenant.school_id,
            ExportJob.id == export_id,
        )
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export not found")
    if job.revoked_at is None:
        job.revoked_at = datetime.now(timezone.utc)
        job.status = "revoked"
        settings = request.app.state.settings
        bundle_path = Path(settings.local_storage_root) / "exports" / job.bundle_storage_key
        bundle_path.unlink(missing_ok=True)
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
        await session.scalar(select(User.full_name).where(User.id == job.requested_by_user_id))
        if job.requested_by_user_id is not None
        else None
    )
    return _export_job_summary(
        job, request.app.state.settings.local_storage_root, created_by_name=requester_name
    )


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
    tenant_db: tuple[AsyncSession, TenantContext] = Depends(require_permission("setup.manage")),
) -> RetentionPolicySummary:
    session, tenant = tenant_db
    if category == "audit_events" and body.retention_days < 30:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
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
            retention_days=body.retention_days,
            updated_by_user_id=tenant.user_id,
        )
        session.add(row)
    else:
        row.retention_days = body.retention_days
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
        metadata={"category": category, "retention_days": body.retention_days},
    )
    return RetentionPolicySummary.model_validate(row)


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
