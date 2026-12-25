import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.files.models import AuditEvent

REDACTED_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "token",
        "token_hash",
        "secret",
        "csrf_token",
        "mfa_secret",
        "mfa_code",
        "authorization",
        "cookie",
        "content_base64",
        "private_payload",
    }
)


def sanitize_audit_metadata(data: dict[str, Any] | None) -> dict[str, Any]:
    """Recursively redact sensitive keys so credentials and private payloads never enter audit logs."""
    if not data:
        return {}
    cleaned: dict[str, Any] = {}
    for key, val in data.items():
        if key.strip().lower() in REDACTED_KEYS:
            cleaned[key] = "[REDACTED]"
        elif isinstance(val, dict):
            cleaned[key] = sanitize_audit_metadata(val)
        elif isinstance(val, list):
            cleaned[key] = [
                sanitize_audit_metadata(item) if isinstance(item, dict) else item
                for item in val
            ]
        else:
            cleaned[key] = val
    return cleaned


async def record_audit_event(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    actor_user_id: uuid.UUID | None,
    actor_context: str,
    action: str,
    target_type: str,
    target_id: str,
    scope_campus_id: uuid.UUID | None = None,
    revision: int | None = None,
    reason: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditEvent:
    """Append an immutable audit event in the active database transaction."""
    event = AuditEvent(
        school_id=school_id,
        actor_user_id=actor_user_id,
        actor_context=actor_context,
        action=action,
        target_type=target_type,
        target_id=target_id,
        scope_campus_id=scope_campus_id,
        revision=revision,
        reason=reason,
        metadata_json=sanitize_audit_metadata(metadata),
    )
    session.add(event)
    await session.flush()
    return event
