"""File format validation and optional local malware-scanner boundary.

Important honesty note:
- Magic-byte and extension checks validate *file format and safety signatures*.
- They are NOT antivirus/malware scanning.
- When ``malware_scanner_backend="clamd"``, files are streamed to the local ClamAV daemon.
  No school file is ever uploaded to an external service.
"""

from __future__ import annotations

import hashlib
import socket
import struct
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.modules.files.storage import atomic_write_bytes

BLOCKED_EXTENSIONS = frozenset(
    {".exe", ".dll", ".bat", ".cmd", ".sh", ".ps1", ".js", ".mjs", ".html", ".htm", ".svg"}
)

ALLOWED_TYPES = frozenset({"application/pdf", "image/png", "image/jpeg", "text/csv", "text/plain"})


@dataclass(frozen=True)
class ScanOutcome:
    original_filename: str
    storage_key: str
    detected_content_type: str
    size_bytes: int
    sha256_hex: str
    scan_status: str  # approved | quarantined | rejected
    rejection_reason: str | None
    malware_scan_status: str = "not_configured"  # not_configured | clean | infected | unavailable
    malware_scan_engine: str | None = None
    malware_scanned_at: datetime | None = None


def detect_magic_content_type(raw_bytes: bytes, declared_content_type: str) -> str | None:
    if raw_bytes.startswith(b"%PDF-"):
        return "application/pdf"
    if raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if raw_bytes.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw_bytes.startswith((b"MZ", b"\x7fELF", b"#!")):
        return None
    if declared_content_type in {"text/csv", "text/plain"}:
        if b"\x00" in raw_bytes:
            return None
        lowered = raw_bytes[:2048].lower()
        if b"<script" in lowered or b"<html" in lowered:
            return None
        try:
            raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return declared_content_type
    return None


def _scan_with_clamd(raw_bytes: bytes, *, host: str, port: int, timeout: float = 5.0) -> tuple[str, str | None]:
    """Stream bytes to a local ClamAV daemon using INSTREAM protocol.

    Returns (status, detail) where status is 'clean', 'infected', or 'unavailable'.
    """
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(b"zINSTREAM\0")
            chunk_size = 64 * 1024
            for offset in range(0, len(raw_bytes), chunk_size):
                chunk = raw_bytes[offset : offset + chunk_size]
                sock.sendall(struct.pack("!I", len(chunk)))
                sock.sendall(chunk)
            sock.sendall(struct.pack("!I", 0))
            response = sock.recv(4096).decode("utf-8", errors="ignore").strip().rstrip("\0")
        if response.endswith("OK"):
            return "clean", None
        if "FOUND" in response:
            return "infected", response
        return "unavailable", f"Unexpected scanner response: {response[:120]}"
    except OSError:
        return "unavailable", "Local malware scanner (clamd) is unreachable"


def quarantine_and_scan_file(
    *,
    storage_root: str,
    school_id: uuid.UUID,
    filename: str,
    declared_content_type: str,
    raw_bytes: bytes,
    max_bytes: int,
    malware_scanner_backend: str = "none",
    malware_scan_required: bool = False,
    clamd_host: str = "127.0.0.1",
    clamd_port: int = 3310,
) -> ScanOutcome:
    safe_name = Path(filename).name[:255] or "upload.bin"
    ext = Path(safe_name).suffix.lower()
    size_bytes = len(raw_bytes)
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    object_uuid = uuid.uuid4()
    storage_key = f"{school_id}/{object_uuid}.bin"

    root = Path(storage_root)
    quarantine_path = root / "quarantine" / str(school_id) / f"{object_uuid}.part"
    approved_path = root / "approved" / str(school_id) / f"{object_uuid}.bin"
    atomic_write_bytes(quarantine_path, raw_bytes)

    rejection_reason: str | None = None
    detected: str | None = None

    if size_bytes == 0:
        rejection_reason = "Empty file is not permitted"
    elif size_bytes > max_bytes:
        rejection_reason = f"File exceeds maximum size of {max_bytes} bytes"
    elif ext in BLOCKED_EXTENSIONS:
        rejection_reason = f"Blocked file extension: {ext}"
    elif declared_content_type not in ALLOWED_TYPES:
        rejection_reason = f"Unsupported declared content type: {declared_content_type}"
    else:
        detected = detect_magic_content_type(raw_bytes, declared_content_type)
        if detected is None:
            rejection_reason = "File signature did not match an allowed safe format"
        elif detected != declared_content_type and not (
            detected == "text/csv" and declared_content_type == "text/plain"
        ):
            rejection_reason = (
                f"Content signature ({detected}) does not match declared type ({declared_content_type})"
            )

    if rejection_reason is not None:
        quarantine_path.unlink(missing_ok=True)
        return ScanOutcome(
            original_filename=safe_name,
            storage_key=storage_key,
            detected_content_type=detected or "application/octet-stream",
            size_bytes=size_bytes,
            sha256_hex=sha256_hex,
            scan_status="rejected",
            rejection_reason=rejection_reason,
            malware_scan_status="not_configured" if malware_scanner_backend == "none" else "skipped",
            malware_scan_engine=malware_scanner_backend if malware_scanner_backend != "none" else None,
        )

    # Optional local antivirus boundary (never sends files to external services)
    av_status = "not_configured"
    av_engine: str | None = None
    av_scanned_at: datetime | None = None

    if malware_scanner_backend == "clamd":
        av_engine = "clamd"
        av_scanned_at = datetime.now(timezone.utc)
        av_status, av_detail = _scan_with_clamd(raw_bytes, host=clamd_host, port=clamd_port)
        if av_status == "infected":
            quarantine_path.unlink(missing_ok=True)
            return ScanOutcome(
                original_filename=safe_name,
                storage_key=storage_key,
                detected_content_type=detected or declared_content_type,
                size_bytes=size_bytes,
                sha256_hex=sha256_hex,
                scan_status="rejected",
                rejection_reason=av_detail or "Malware detected by antivirus scanner",
                malware_scan_status="infected",
                malware_scan_engine=av_engine,
                malware_scanned_at=av_scanned_at,
            )
        if av_status == "unavailable" and malware_scan_required:
            # Keep safely in quarantine when AV scanning is mandatory and unavailable
            return ScanOutcome(
                original_filename=safe_name,
                storage_key=storage_key,
                detected_content_type=detected or declared_content_type,
                size_bytes=size_bytes,
                sha256_hex=sha256_hex,
                scan_status="quarantined",
                rejection_reason="Held in quarantine because mandatory antivirus scanner is unavailable",
                malware_scan_status="unavailable",
                malware_scan_engine=av_engine,
                malware_scanned_at=av_scanned_at,
            )
    elif malware_scan_required:
        return ScanOutcome(
            original_filename=safe_name,
            storage_key=storage_key,
            detected_content_type=detected or declared_content_type,
            size_bytes=size_bytes,
            sha256_hex=sha256_hex,
            scan_status="quarantined",
            rejection_reason="Held in quarantine because antivirus scanning is required but not configured",
            malware_scan_status="not_configured",
            malware_scan_engine=None,
        )

    approved_path.parent.mkdir(parents=True, exist_ok=True)
    quarantine_path.replace(approved_path)

    return ScanOutcome(
        original_filename=safe_name,
        storage_key=storage_key,
        detected_content_type=detected or declared_content_type,
        size_bytes=size_bytes,
        sha256_hex=sha256_hex,
        scan_status="approved",
        rejection_reason=None,
        malware_scan_status=av_status,
        malware_scan_engine=av_engine,
        malware_scanned_at=av_scanned_at,
    )
