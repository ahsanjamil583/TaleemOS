"""Send a stored file as a download. The caller has already checked who may open it."""

from pathlib import Path
from urllib.parse import quote

from fastapi import HTTPException, Response

from app.core.config import Settings
from app.modules.files.models import StoredFile
from app.modules.files.storage import safe_resolve


def file_response(record: StoredFile, settings: Settings, *, inline: bool = False) -> Response:
    root = Path(settings.local_storage_root)
    path = safe_resolve(root, "approved", record.storage_key)
    if path is None or not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="The file could not be found in storage. Please contact your administrator.",
        )
    filename = record.display_name or record.original_filename
    ascii_name = (
        filename.encode("ascii", errors="ignore").decode("ascii").replace('"', "_") or "download"
    )
    utf8_name = quote(filename, safe="")
    disposition = "inline" if inline and record.detected_content_type in {
        "application/pdf",
        "image/png",
        "image/jpeg",
    } else "attachment"
    return Response(
        content=path.read_bytes(),
        media_type=record.detected_content_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
            "X-Content-Type-Options": "nosniff",
        },
    )
