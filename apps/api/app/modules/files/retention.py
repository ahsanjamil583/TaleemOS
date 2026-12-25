"""Scheduled retention policy enforcement job (MED-28)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import record_audit_event
from app.core.tenancy import set_transaction_school_context
from app.modules.files.models import ExportJob, RetentionPolicy, StoredFile


async def enforce_retention_policies(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    storage_root: Path | None = None,
    enforce_runtime_role: bool = True,
) -> dict[str, int]:
    """Apply active school retention_policies to expired export_jobs and stored_files."""
    stats = {"policies_checked": 0, "export_jobs_deleted": 0, "stored_files_deleted": 0}
    async with session_factory() as session:
        policies = list((await session.scalars(select(RetentionPolicy))).all())

    now = datetime.now(timezone.utc)
    for policy in policies:
        if policy.retention_days <= 0:
            continue
        stats["policies_checked"] += 1
        cutoff = now - timedelta(days=policy.retention_days)
        category = policy.category.strip().lower()

        async with session_factory() as session:
            async with session.begin():
                await set_transaction_school_context(
                    session, policy.school_id, use_runtime_role=enforce_runtime_role
                )
                deleted_exports = 0
                deleted_files = 0

                if category in ("exports", "export_jobs"):
                    res = await session.execute(
                        delete(ExportJob).where(
                            ExportJob.school_id == policy.school_id,
                            ExportJob.created_at < cutoff,
                            ExportJob.status.in_(("completed", "failed")),
                        )
                    )
                    deleted_exports = int(res.rowcount or 0)
                    stats["export_jobs_deleted"] += deleted_exports
                elif category in ("files", "stored_files", "attachments"):
                    expired_files = list(
                        (
                            await session.scalars(
                                select(StoredFile).where(
                                    StoredFile.school_id == policy.school_id,
                                    StoredFile.created_at < cutoff,
                                )
                            )
                        ).all()
                    )
                    for sf in expired_files:
                        if storage_root is not None:
                            for folder in ("quarantine", "approved"):
                                candidate = storage_root / folder / sf.storage_key
                                if candidate.is_file():
                                    candidate.unlink(missing_ok=True)
                        await session.delete(sf)
                        deleted_files += 1
                    stats["stored_files_deleted"] += deleted_files

                if deleted_exports > 0 or deleted_files > 0:
                    await record_audit_event(
                        session,
                        school_id=policy.school_id,
                        actor_user_id=None,
                        actor_context="system",
                        action="retention.enforced",
                        target_type="retention_policy",
                        target_id=str(policy.id),
                        metadata={
                            "category": policy.category,
                            "retention_days": policy.retention_days,
                            "export_jobs_deleted": deleted_exports,
                            "stored_files_deleted": deleted_files,
                        },
                    )
    return stats
