"""Send a stored file as a download. The caller has already checked who may open it."""

from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, Response

from app.core.config import Settings
from app.modules.files.models import StoredFile


def file_response(record: StoredFile, settings: Settings) -> Response:
    path = Path(settings.local_storage_root) / "approved" / record.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Stored object missing")
    ascii_name = (
        record.original_filename.encode("ascii", errors="ignore").decode("ascii").replace('"', "_") or "download"
    )
    utf8_name = quote(record.original_filename, safe="")
    return Response(
        content=path.read_bytes(),
        media_type=record.detected_content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
            "X-Content-Type-Options": "nosniff",
        },
    )
