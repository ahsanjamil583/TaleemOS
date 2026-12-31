"""Safe, recoverable retention policy preview, execution, and cleanup queue.

Data-loss prevention invariants:
1. Retention policies are DISABLED by default (`is_enabled=False`).
2. Audit events are NEVER deleted by automated cleanup.
3. Financial evidence and any file with active linked-record dependencies are
   ALWAYS skipped and reported in the preview/execution summary.
4. Physical file deletion NEVER happens before the database transaction commits.
   Candidates are first marked `pending_cleanup` and recorded in
   `storage_cleanup_jobs`; only after commit does the cleanup worker safely
   unlink physical files and mark the job `completed` (or retryable `failed`).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import record_audit_event
from app.core.tenancy import set_transaction_school_context
from app.modules.files.authz import (
    find_file_dependencies,
    is_financial_file,
    is_form_attachment,
    is_payroll_file,
)
from app.modules.files.models import (
    ExportJob,
    RetentionExecutionLog,
    RetentionPolicy,
    StorageCleanupJob,
    StoredFile,
)
from app.modules.files.storage import safe_unlink


@dataclass
class RetentionPreviewItem:
    id: str
    label: str
    category: str
    size_bytes: int
    created_at: str
    reason: str


@dataclass
class RetentionPreviewResult:
    category: str
    retention_days: int
    candidates_count: int = 0
    protected_count: int = 0
    recoverable_bytes: int = 0
    skip_reasons: dict[str, int] = field(default_factory=dict)
    sample_candidates: list[RetentionPreviewItem] = field(default_factory=list)


async def preview_retention_cleanup(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    category: str,
    retention_days: int,
    storage_root: Path | None = None,
) -> RetentionPreviewResult:
    """Read-only preview of what a retention policy would clean up vs. protect."""
    result = RetentionPreviewResult(category=category, retention_days=retention_days)
    norm_cat = category.strip().lower()
    if norm_cat == "audit_events":
        result.skip_reasons["Audit history is immutable and never deleted automatically"] = 1
        return result

    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    if norm_cat in ("exports", "export_jobs"):
        jobs = list(
            await session.scalars(
                select(ExportJob).where(
                    ExportJob.school_id == school_id,
                    ExportJob.created_at < cutoff,
                    ExportJob.cleanup_status == "active",
                )
            )
        )
        for job in jobs:
            if job.status not in ("completed", "failed", "revoked"):
                result.protected_count += 1
                result.skip_reasons["Active or in-progress export job"] = (
                    result.skip_reasons.get("Active or in-progress export job", 0) + 1
                )
                continue
            size = 0
            if storage_root is not None:
                p = storage_root / "exports" / job.bundle_storage_key
                if p.is_file():
                    size = p.stat().st_size
            result.candidates_count += 1
            result.recoverable_bytes += size
            if len(result.sample_candidates) < 25:
                result.sample_candidates.append(
                    RetentionPreviewItem(
                        id=str(job.id),
                        label=job.export_name or f"Export {str(job.id)[:8]}",
                        category="export_jobs",
                        size_bytes=size,
                        created_at=job.created_at.isoformat(),
                        reason="Expired or older than retention period",
                    )
                )
        return result

    if norm_cat in ("files", "stored_files", "attachments"):
        files = list(
            await session.scalars(
                select(StoredFile).where(
                    StoredFile.school_id == school_id,
                    StoredFile.created_at < cutoff,
                    StoredFile.cleanup_status == "active",
                )
            )
        )
        for sf in files:
            deps = await find_file_dependencies(session, school_id, sf.id)
            if is_form_attachment(sf):
                result.protected_count += 1
                reason = "Submitted form attachments are protected from automated deletion"
                result.skip_reasons[reason] = result.skip_reasons.get(reason, 0) + 1
                continue
            if is_payroll_file(sf) or is_financial_file(sf, deps):
                result.protected_count += 1
                reason = "Financial or payroll evidence is protected from automated deletion"
                result.skip_reasons[reason] = result.skip_reasons.get(reason, 0) + 1
                continue
            if deps:
                result.protected_count += 1
                reason = "Referenced by active school records"
                result.skip_reasons[reason] = result.skip_reasons.get(reason, 0) + 1
                continue
            if sf.archived_at is None:
                result.protected_count += 1
                reason = "Active unarchived document (archive first before cleanup)"
                result.skip_reasons[reason] = result.skip_reasons.get(reason, 0) + 1
                continue
            result.candidates_count += 1
            result.recoverable_bytes += max(0, int(sf.size_bytes or 0))
            if len(result.sample_candidates) < 25:
                result.sample_candidates.append(
                    RetentionPreviewItem(
                        id=str(sf.id),
                        label=sf.display_name or sf.original_filename,
                        category=sf.category,
                        size_bytes=max(0, int(sf.size_bytes or 0)),
                        created_at=sf.created_at.isoformat(),
                        reason="Unreferenced file older than retention period",
                    )
                )
    return result


async def queue_policy_cleanup(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    policy: RetentionPolicy | None,
    category: str,
    retention_days: int,
    trigger_type: str = "manual",
    actor_user_id: uuid.UUID | None = None,
    storage_root: Path | None = None,
) -> tuple[list[uuid.UUID], RetentionExecutionLog]:
    """Queue eligible expired items inside the current DB transaction (no physical unlink yet)."""
    norm_cat = category.strip().lower()
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    queued_job_ids: list[uuid.UUID] = []
    candidates_count = 0
    skipped_count = 0
    skip_reasons: dict[str, int] = {}

    if norm_cat == "audit_events":
        skip_reasons["Audit history is immutable and never deleted automatically"] = 1
        skipped_count = 1
    elif norm_cat in ("exports", "export_jobs"):
        jobs = list(
            await session.scalars(
                select(ExportJob)
                .where(
                    ExportJob.school_id == school_id,
                    ExportJob.created_at < cutoff,
                    ExportJob.cleanup_status == "active",
                    ExportJob.status.in_(("completed", "failed", "revoked")),
                )
                .with_for_update(skip_locked=True)
            )
        )
        for job in jobs:
            candidates_count += 1
            expected = 0
            if storage_root is not None:
                p = storage_root / "exports" / job.bundle_storage_key
                if p.is_file():
                    expected = p.stat().st_size
            cj = StorageCleanupJob(
                school_id=school_id,
                target_type="export_job",
                target_id=job.id,
                storage_key=job.bundle_storage_key,
                storage_bucket="exports",
                status="pending",
                bytes_expected=expected,
                requested_by_user_id=actor_user_id,
            )
            session.add(cj)
            job.cleanup_status = "pending_cleanup"
            if job.status != "revoked":
                job.status = "expired"
            await session.flush()
            queued_job_ids.append(cj.id)
    elif norm_cat in ("files", "stored_files", "attachments"):
        files = list(
            await session.scalars(
                select(StoredFile)
                .where(
                    StoredFile.school_id == school_id,
                    StoredFile.created_at < cutoff,
                    StoredFile.cleanup_status == "active",
                )
                .with_for_update(skip_locked=True)
            )
        )
        for sf in files:
            deps = await find_file_dependencies(session, school_id, sf.id)
            if is_form_attachment(sf):
                skipped_count += 1
                reason = "Submitted form attachments are protected"
                skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
                continue
            if is_payroll_file(sf) or is_financial_file(sf, deps):
                skipped_count += 1
                reason = "Financial or payroll evidence is protected"
                skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
                continue
            if deps:
                skipped_count += 1
                reason = "Referenced by active records"
                skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
                continue
            if sf.archived_at is None:
                skipped_count += 1
                reason = "Active unarchived document (archive first before cleanup)"
                skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
                continue
            candidates_count += 1
            bucket = "approved" if sf.scan_status == "approved" else "quarantine"
            cj = StorageCleanupJob(
                school_id=school_id,
                target_type="stored_file",
                target_id=sf.id,
                storage_key=sf.storage_key,
                storage_bucket=bucket,
                status="pending",
                bytes_expected=max(0, int(sf.size_bytes or 0)),
                requested_by_user_id=actor_user_id,
            )
            session.add(cj)
            sf.cleanup_status = "pending_cleanup"
            await session.flush()
            queued_job_ids.append(cj.id)

    log = RetentionExecutionLog(
        school_id=school_id,
        policy_id=policy.id if policy else None,
        category=norm_cat,
        retention_days=retention_days,
        trigger_type=trigger_type,
        executed_by_user_id=actor_user_id,
        candidates_count=candidates_count,
        cleaned_count=0,
        skipped_count=skipped_count,
        failed_count=0,
        bytes_recovered=0,
        summary_json={"queued_jobs": len(queued_job_ids), "skip_reasons": skip_reasons},
    )
    session.add(log)
    await session.flush()

    await record_audit_event(
        session,
        school_id=school_id,
        actor_user_id=actor_user_id,
        actor_context="staff" if actor_user_id else "system",
        action="retention.queued",
        target_type="retention_policy",
        target_id=str(policy.id) if policy else norm_cat,
        metadata={
            "category": norm_cat,
            "retention_days": retention_days,
            "queued_jobs": len(queued_job_ids),
            "skipped_count": skipped_count,
            "skip_reasons": skip_reasons,
        },
    )
    return queued_job_ids, log


async def process_cleanup_jobs_for_school(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    storage_root: Path,
    job_ids: list[uuid.UUID] | None = None,
    log: RetentionExecutionLog | None = None,
) -> dict[str, int]:
    """Process committed ``storage_cleanup_jobs`` rows safely with physical unlink."""
    now = datetime.now(timezone.utc)
    stmt = select(StorageCleanupJob).where(
        StorageCleanupJob.school_id == school_id,
        StorageCleanupJob.status.in_(("pending", "failed")),
        StorageCleanupJob.attempts < StorageCleanupJob.max_attempts,
    )
    if job_ids is not None:
        stmt = stmt.where(StorageCleanupJob.id.in_(job_ids))
    else:
        stmt = stmt.where(
            or_(
                StorageCleanupJob.next_attempt_at.is_(None),
                StorageCleanupJob.next_attempt_at <= now,
            )
        )
    jobs = list(await session.scalars(stmt.with_for_update(skip_locked=True)))

    stats = {"cleaned": 0, "failed": 0, "bytes_recovered": 0}
    for cj in jobs:
        if cj.attempts >= cj.max_attempts:
            continue
        cj.attempts += 1
        removed, bytes_freed, err = safe_unlink(storage_root, cj.storage_bucket, cj.storage_key)
        if removed:
            # Also try removing any sibling copy in quarantine if stored_file
            if cj.target_type == "stored_file" and cj.storage_bucket == "approved":
                _, extra_b, _ = safe_unlink(storage_root, "quarantine", cj.storage_key)
                bytes_freed += extra_b
            cj.status = "completed"
            cj.last_error = None
            cj.completed_at = now
            stats["cleaned"] += 1
            stats["bytes_recovered"] += bytes_freed

            if cj.target_type == "stored_file":
                sf = await session.get(StoredFile, cj.target_id)
                if sf is not None and sf.school_id == school_id:
                    sf.cleanup_status = "cleaned"
            elif cj.target_type == "export_job":
                ej = await session.get(ExportJob, cj.target_id)
                if ej is not None and ej.school_id == school_id:
                    ej.cleanup_status = "cleaned"
        else:
            cj.status = "failed"
            cj.last_error = (err or "Failed to unlink file")[:500]
            cj.next_attempt_at = now + timedelta(minutes=min(60, 5 * cj.attempts))
            stats["failed"] += 1
            if cj.target_type == "stored_file":
                sf = await session.get(StoredFile, cj.target_id)
                if sf is not None and sf.school_id == school_id:
                    sf.cleanup_status = "cleanup_failed"
            elif cj.target_type == "export_job":
                ej = await session.get(ExportJob, cj.target_id)
                if ej is not None and ej.school_id == school_id:
                    ej.cleanup_status = "cleanup_failed"

    if log is not None:
        log.cleaned_count = stats["cleaned"]
        log.failed_count = stats["failed"]
        log.bytes_recovered = stats["bytes_recovered"]
    await session.flush()
    return stats


async def retry_pending_cleanup_jobs(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    storage_root: Path,
    enforce_runtime_role: bool = True,
) -> dict[str, int]:
    """Recover and retry previously pending or due failed cleanup jobs across all schools."""
    now = datetime.now(timezone.utc)
    totals = {"schools_checked": 0, "cleaned": 0, "failed": 0, "bytes_recovered": 0}
    async with session_factory() as session:
        school_ids = list(
            await session.scalars(
                select(StorageCleanupJob.school_id)
                .where(
                    StorageCleanupJob.status.in_(("pending", "failed")),
                    StorageCleanupJob.attempts < StorageCleanupJob.max_attempts,
                    or_(
                        StorageCleanupJob.next_attempt_at.is_(None),
                        StorageCleanupJob.next_attempt_at <= now,
                    ),
                )
                .distinct()
            )
        )
    for sid in school_ids:
        totals["schools_checked"] += 1
        async with session_factory() as session:
            async with session.begin():
                await set_transaction_school_context(
                    session, sid, use_runtime_role=enforce_runtime_role
                )
                res = await process_cleanup_jobs_for_school(
                    session,
                    school_id=sid,
                    storage_root=storage_root,
                    job_ids=None,
                )
                totals["cleaned"] += res["cleaned"]
                totals["failed"] += res["failed"]
                totals["bytes_recovered"] += res["bytes_recovered"]
    return totals


async def enforce_retention_policies(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    storage_root: Path | None = None,
    enforce_runtime_role: bool = True,
) -> dict[str, int]:
    """Apply ENABLED school retention_policies using the two-phase recoverable cleanup flow."""
    stats = {
        "policies_checked": 0,
        "export_jobs_deleted": 0,
        "stored_files_deleted": 0,
        "cleanup_failed": 0,
        "bytes_recovered": 0,
    }
    async with session_factory() as session:
        policies = list(
            await session.scalars(
                select(RetentionPolicy).where(RetentionPolicy.is_enabled.is_(True))
            )
        )

    for policy in policies:
        if policy.retention_days <= 0:
            continue
        stats["policies_checked"] += 1
        cat = policy.category.strip().lower()
        queued_ids: list[uuid.UUID] = []
        log_id: uuid.UUID | None = None

        # Phase 1: DB commit to queue cleanup jobs (no physical file deletion yet)
        async with session_factory() as session:
            async with session.begin():
                await set_transaction_school_context(
                    session, policy.school_id, use_runtime_role=enforce_runtime_role
                )
                queued_ids, log = await queue_policy_cleanup(
                    session,
                    school_id=policy.school_id,
                    policy=policy,
                    category=cat,
                    retention_days=policy.retention_days,
                    trigger_type="scheduled",
                    actor_user_id=None,
                    storage_root=storage_root,
                )
                log_id = log.id

        # Phase 2: Physical cleanup after Phase 1 has committed durably
        if storage_root is not None and queued_ids:
            async with session_factory() as session:
                async with session.begin():
                    await set_transaction_school_context(
                        session, policy.school_id, use_runtime_role=enforce_runtime_role
                    )
                    log_row = await session.get(RetentionExecutionLog, log_id) if log_id else None
                    c_stats = await process_cleanup_jobs_for_school(
                        session,
                        school_id=policy.school_id,
                        storage_root=storage_root,
                        job_ids=queued_ids,
                        log=log_row,
                    )
                    if cat in ("exports", "export_jobs"):
                        stats["export_jobs_deleted"] += c_stats["cleaned"]
                    elif cat in ("files", "stored_files", "attachments"):
                        stats["stored_files_deleted"] += c_stats["cleaned"]
                    stats["cleanup_failed"] += c_stats["failed"]
                    stats["bytes_recovered"] += c_stats["bytes_recovered"]

    # Always recover any previously pending or due failed cleanup jobs across schools
    if storage_root is not None:
        retry_stats = await retry_pending_cleanup_jobs(
            session_factory,
            storage_root=storage_root,
            enforce_runtime_role=enforce_runtime_role,
        )
        stats["stored_files_deleted"] += 0  # preserved for schema compat
        stats["retried_cleaned"] = retry_stats["cleaned"]
        stats["cleanup_failed"] += retry_stats["failed"]
        stats["bytes_recovered"] += retry_stats["bytes_recovered"]

    return stats
