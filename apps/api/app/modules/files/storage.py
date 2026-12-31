"""Safe atomic file storage helpers and read-only consistency checker."""

from __future__ import annotations

import os
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.files.models import ExportJob, StoredFile


def safe_resolve(root: Path, bucket: str, storage_key: str) -> Path | None:
    """Resolve a storage path strictly within ``root / bucket`` to prevent path traversal."""
    base = (root / bucket).resolve()
    try:
        target = (base / storage_key).resolve()
        target.relative_to(base)
    except (ValueError, OSError):
        return None
    return target


def atomic_write_bytes(target: Path, data: bytes) -> None:
    """Write bytes atomically using a sibling temporary file + os.replace."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        tmp_path.replace(target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def safe_unlink(root: Path, bucket: str, storage_key: str) -> tuple[bool, int, str | None]:
    """Safely remove a physical file if it exists inside ``root / bucket``.

    Returns (removed_or_already_absent, bytes_recovered, error_message).
    """
    target = safe_resolve(root, bucket, storage_key)
    if target is None:
        return False, 0, "Invalid storage key path"
    try:
        if not target.exists():
            return True, 0, None
        if not target.is_file():
            return False, 0, "Storage target is not a regular file"
        size = target.stat().st_size
        target.unlink(missing_ok=True)
        return True, size, None
    except OSError as exc:
        return False, 0, str(exc)[:300]


@dataclass(frozen=True)
class ConsistencyIssue:
    kind: str  # missing | orphaned | size_mismatch
    bucket: str
    storage_key: str
    file_id: str | None
    expected_bytes: int | None
    actual_bytes: int | None


async def check_school_storage_consistency(
    db: AsyncSession,
    school_id: uuid.UUID,
    storage_root: str,
) -> list[ConsistencyIssue]:
    """Read-only check comparing DB records against local storage files for a school."""
    root = Path(storage_root)
    issues: list[ConsistencyIssue] = []

    files = list(
        await db.scalars(
            select(StoredFile).where(
                StoredFile.school_id == school_id,
                StoredFile.scan_status == "approved",
                StoredFile.cleanup_status == "active",
            )
        )
    )
    known_approved: set[str] = set()
    for sf in files:
        known_approved.add(sf.storage_key)
        p = safe_resolve(root, "approved", sf.storage_key)
        if p is None or not p.is_file():
            issues.append(
                ConsistencyIssue(
                    kind="missing",
                    bucket="approved",
                    storage_key=sf.storage_key,
                    file_id=str(sf.id),
                    expected_bytes=sf.size_bytes,
                    actual_bytes=None,
                )
            )
        else:
            actual = p.stat().st_size
            if actual != sf.size_bytes:
                issues.append(
                    ConsistencyIssue(
                        kind="size_mismatch",
                        bucket="approved",
                        storage_key=sf.storage_key,
                        file_id=str(sf.id),
                        expected_bytes=sf.size_bytes,
                        actual_bytes=actual,
                    )
                )

    approved_dir = root / "approved" / str(school_id)
    if approved_dir.is_dir():
        for entry in approved_dir.iterdir():
            if not entry.is_file() or entry.name.startswith(".tmp-"):
                continue
            rel_key = f"{school_id}/{entry.name}"
            if rel_key not in known_approved:
                issues.append(
                    ConsistencyIssue(
                        kind="orphaned",
                        bucket="approved",
                        storage_key=rel_key,
                        file_id=None,
                        expected_bytes=None,
                        actual_bytes=entry.stat().st_size,
                    )
                )

    exports = list(
        await db.scalars(
            select(ExportJob).where(
                ExportJob.school_id == school_id,
                ExportJob.status == "completed",
                ExportJob.revoked_at.is_(None),
                ExportJob.cleanup_status == "active",
            )
        )
    )
    known_exports: set[str] = set()
    for job in exports:
        known_exports.add(job.bundle_storage_key)
        p = safe_resolve(root, "exports", job.bundle_storage_key)
        if p is None or not p.is_file():
            issues.append(
                ConsistencyIssue(
                    kind="missing",
                    bucket="exports",
                    storage_key=job.bundle_storage_key,
                    file_id=str(job.id),
                    expected_bytes=None,
                    actual_bytes=None,
                )
            )

    export_dir = root / "exports" / str(school_id)
    if export_dir.is_dir():
        for entry in export_dir.iterdir():
            if not entry.is_file() or entry.name.startswith(".tmp-"):
                continue
            rel_key = f"{school_id}/{entry.name}"
            if rel_key not in known_exports:
                issues.append(
                    ConsistencyIssue(
                        kind="orphaned",
                        bucket="exports",
                        storage_key=rel_key,
                        file_id=None,
                        expected_bytes=None,
                        actual_bytes=entry.stat().st_size,
                    )
                )

    return issues
