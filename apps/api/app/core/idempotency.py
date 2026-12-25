import hashlib
import json
import uuid
from typing import Any

from fastapi import HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.workers.models import CommandReceipt


def compute_request_hash(payload: BaseModel | dict[str, Any] | None) -> str:
    """Compute a deterministic SHA-256 digest for idempotency payload comparison."""
    if payload is None:
        normalized: Any = {}
    elif isinstance(payload, BaseModel):
        normalized = payload.model_dump(mode="json")
    else:
        normalized = payload
    encoded = json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


async def check_idempotency_receipt(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    operation: str,
    idempotency_key: str,
    request_hash: str,
) -> CommandReceipt | None:
    """Serialize concurrent requests by (school, actor, operation, key) and return prior receipt.

    Raises 409 Conflict if the same key is reused with an altered request body.
    """
    lock_key = f"{school_id}:{actor_user_id}:{operation}:{idempotency_key}"
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": lock_key},
    )

    existing = await session.scalar(
        select(CommandReceipt).where(
            CommandReceipt.school_id == school_id,
            CommandReceipt.actor_user_id == actor_user_id,
            CommandReceipt.operation == operation,
            CommandReceipt.idempotency_key == idempotency_key,
        )
    )
    if existing is None:
        return None
    if existing.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key reused with altered request payload",
        )
    return existing


async def store_idempotency_receipt(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    operation: str,
    idempotency_key: str,
    request_hash: str,
    response_status: int,
    response_body: dict[str, Any],
) -> CommandReceipt:
    """Persist the command receipt atomically inside the active transaction."""
    receipt = CommandReceipt(
        school_id=school_id,
        actor_user_id=actor_user_id,
        operation=operation,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        response_status=response_status,
        response_body=response_body,
    )
    session.add(receipt)
    await session.flush()
    return receipt
