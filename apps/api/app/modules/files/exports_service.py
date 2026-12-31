"""Data Export Wizard service reusing the existing Forms & Reports registry/writers.

Security invariants:
- Reuses ``REPORT_REGISTRY`` and ``run_report_query`` from ``forms/reports_service.py``
  plus ``build_csv_bytes`` / ``build_xlsx_bytes`` / ``build_pdf_bytes`` from
  ``forms/exports.py`` (no duplicate export engines).
- Every selected dataset enforces its own module permission & school entitlement.
- Strict allowlist serialization: never dumps passwords, tokens, OTPs, or secrets.
- Every ZIP archive includes ``manifest.json`` with SHA-256 checksums for each file.
- Atomic writes prevent partial/corrupted ZIP bundles.
"""

from __future__ import annotations

import hashlib
import uuid
import zipfile
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.entitlements import get_school_entitlements
from app.core.outbox import enqueue_outbox_event
from app.core.policy import has_permission
from app.core.tenancy import TenantContext
from app.modules.files.models import ExportJob
from app.modules.files.storage import atomic_write_bytes
from app.modules.forms import schemas as form_schemas
from app.modules.forms.exports import build_csv_bytes, build_pdf_bytes, build_xlsx_bytes
from app.modules.forms.reports_service import REPORT_REGISTRY, run_safe_custom_report
from app.modules.tenancy.models import School


async def _dataset_allowed(db, actor, spec, ent) -> bool:
    # All custom ZIPs are school-wide, including those built from campus-aware reports.
    if spec.get("module") and spec["module"] not in ent.enabled_modules:
        return False
    return await has_permission(db, actor, spec["permission"], require_school_wide=True)


async def list_exportable_datasets(
    db: AsyncSession,
    actor: TenantContext,
) -> list[dict[str, Any]]:
    """Return authorized datasets from the shared REPORT_REGISTRY."""
    ent = await get_school_entitlements(db, actor.school_id)
    out: list[dict[str, Any]] = []
    for key, spec in REPORT_REGISTRY.items():
        if not await _dataset_allowed(db, actor, spec, ent):
            continue
        out.append(
            {
                "key": key,
                "category": spec["category"],
                "label": spec["label"],
                "description": spec["description"],
                "permission": spec["permission"],
                "columns": [
                    {"key": col.key, "label": col.label, "col_type": col.col_type}
                    for col in spec["columns"].values()
                ],
            }
        )
    return out


async def assert_can_access_export_datasets(
    db: AsyncSession,
    actor: TenantContext,
    job: ExportJob,
) -> None:
    """Revalidate dataset-level permissions & entitlements for custom data exports."""
    if job.export_type == "custom_data_export":
        await require_export_datasets(db, actor, job.selected_datasets)


async def require_export_datasets(db: AsyncSession, actor: TenantContext, keys: list[str]) -> None:
    if not keys:
        raise HTTPException(403, "Export dataset permissions cannot be verified.")
    ent = await get_school_entitlements(db, actor.school_id)
    for key in keys:
        spec = REPORT_REGISTRY.get(key)
        if spec is None or not await _dataset_allowed(db, actor, spec, ent):
            raise HTTPException(403, "School-wide access is required for every selected export dataset.")


async def can_access_export_datasets(
    db: AsyncSession,
    actor: TenantContext,
    job: ExportJob,
) -> bool:
    try:
        await assert_can_access_export_datasets(db, actor, job)
        return True
    except HTTPException:
        return False


async def create_data_export_bundle(
    db: AsyncSession,
    actor: TenantContext,
    *,
    storage_root: str,
    export_name: str,
    dataset_keys: list[str],
    export_format: str = "csv",  # csv | xlsx | pdf
    filters: dict[str, Any] | None = None,
) -> ExportJob:
    """Generate a multi-dataset ZIP archive with manifest checksums using existing writers."""
    if not dataset_keys:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Select at least one dataset to export.",
        )
    unique_keys = list(dict.fromkeys(dataset_keys))
    await require_export_datasets(db, actor, unique_keys)
    if export_format not in ("csv", "xlsx", "pdf"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Unsupported export format. Choose csv, xlsx, or pdf.",
        )

    school = await db.scalar(select(School).where(School.id == actor.school_id))
    school_name = school.name if school else "TaleemOS School"
    school_slug = school.slug if school else "school"

    now = datetime.now(timezone.utc)
    export_uuid = uuid.uuid4()
    bundle_key = f"{actor.school_id}/{export_uuid}.zip"
    bundle_path = Path(storage_root) / "exports" / str(actor.school_id) / f"{export_uuid}.zip"

    row_counts: dict[str, int] = {}
    file_checksums: dict[str, str] = {}
    archive_entries: list[tuple[str, bytes]] = []

    for dkey in unique_keys:
        spec = REPORT_REGISTRY.get(dkey)
        if spec is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Unknown dataset: {dkey}",
            )
        req = form_schemas.SafeReportRequest(
            dataset=dkey,
            columns=list(spec["default_columns"]),
            filters=[],
            page=1,
            page_size=100,
        )
        res = await run_safe_custom_report(db, actor, req, export_all=True)
        col_keys = list(res.columns)
        headers = [res.column_labels.get(k, k) for k in col_keys]
        col_types = [res.column_types.get(k, "text") for k in col_keys]
        matrix = [[row.get(k) for k in col_keys] for row in res.rows]

        if export_format == "csv":
            data_bytes = build_csv_bytes(headers, col_types, matrix)
            entry_name = f"data/{dkey}.csv"
        elif export_format == "xlsx":
            data_bytes = build_xlsx_bytes(spec["label"], headers, col_types, matrix)
            entry_name = f"data/{dkey}.xlsx"
        else:
            data_bytes = build_pdf_bytes(
                school_name=school_name,
                title=spec["label"],
                headers=headers,
                col_types=col_types,
                rows=matrix,
            )
            entry_name = f"data/{dkey}.pdf"

        row_counts[dkey] = len(res.rows)
        file_checksums[entry_name] = hashlib.sha256(data_bytes).hexdigest()
        archive_entries.append((entry_name, data_bytes))

    manifest = {
        "export_id": str(export_uuid),
        "export_type": "custom_data_export",
        "export_name": export_name.strip() or "Data Export Bundle",
        "export_format": export_format,
        "school_id": str(actor.school_id),
        "school_slug": school_slug,
        "school_name": school_name,
        "exported_at": now.isoformat(),
        "datasets": unique_keys,
        "row_counts": row_counts,
        "checksums_sha256": file_checksums,
        "notes": "Contains only authorized allowlisted fields. Secrets, passwords, and tokens are excluded.",
    }

    # Build ZIP in memory then write atomically to storage
    import io

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        for entry_name, entry_bytes in archive_entries:
            zf.writestr(entry_name, entry_bytes)

    atomic_write_bytes(bundle_path, buf.getvalue())

    job = ExportJob(
        id=export_uuid,
        school_id=actor.school_id,
        requested_by_user_id=actor.user_id,
        export_type="custom_data_export",
        export_name=export_name.strip() or "Data Export Bundle",
        selected_datasets=unique_keys,
        filters_json=filters or {},
        export_format=export_format,
        status="completed",
        row_counts=row_counts,
        bundle_storage_key=bundle_key,
        expires_at=now + timedelta(hours=24),
        completed_at=now,
    )
    db.add(job)
    await db.flush()

    await record_audit_event(
        db,
        school_id=actor.school_id,
        actor_user_id=actor.user_id,
        actor_context=actor.context_type,
        action="export.data_bundle_created",
        target_type="export_job",
        target_id=str(job.id),
        metadata={
            "export_name": job.export_name,
            "datasets": unique_keys,
            "format": export_format,
            "row_counts": row_counts,
        },
    )
    await enqueue_outbox_event(
        db,
        school_id=actor.school_id,
        event_type="export.completed",
        aggregate_type="export_job",
        aggregate_id=str(job.id),
        payload={"export_id": str(job.id), "export_type": "custom_data_export", "row_counts": row_counts},
    )
    return job
