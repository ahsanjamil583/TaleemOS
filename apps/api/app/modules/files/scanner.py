import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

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
    scan_status: str
    rejection_reason: str | None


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


def quarantine_and_scan_file(
    *,
    storage_root: str,
    school_id: uuid.UUID,
    filename: str,
    declared_content_type: str,
    raw_bytes: bytes,
    max_bytes: int,
) -> ScanOutcome:
    safe_name = Path(filename).name[:255] or "upload.bin"
    ext = Path(safe_name).suffix.lower()
    size_bytes = len(raw_bytes)
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    object_uuid = uuid.uuid4()
    storage_key = f"{school_id}/{object_uuid}.bin"

    root = Path(storage_root)
    quarantine_dir = root / "quarantine" / str(school_id)
    approved_dir = root / "approved" / str(school_id)
    quarantine_dir.mkdir(parents=True, exist_ok=True)
    quarantine_path = quarantine_dir / f"{object_uuid}.part"
    quarantine_path.write_bytes(raw_bytes)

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
        )

    approved_dir.mkdir(parents=True, exist_ok=True)
    approved_path = approved_dir / f"{object_uuid}.bin"
    quarantine_path.replace(approved_path)

    return ScanOutcome(
        original_filename=safe_name,
        storage_key=storage_key,
        detected_content_type=detected or declared_content_type,
        size_bytes=size_bytes,
        sha256_hex=sha256_hex,
        scan_status="approved",
        rejection_reason=None,
    )
