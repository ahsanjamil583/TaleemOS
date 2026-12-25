import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.correlation import get_current_request_id
from app.workers.models import OutboxEvent


async def enqueue_outbox_event(
    session: AsyncSession,
    *,
    school_id: uuid.UUID,
    event_type: str,
    aggregate_type: str,
    aggregate_id: str,
    payload: dict[str, Any],
    correlation_id: str | None = None,
) -> OutboxEvent:
    """Insert a durable outbox event in the same transaction as the domain write."""
    resolved_correlation = correlation_id or get_current_request_id()
    event = OutboxEvent(
        school_id=school_id,
        event_type=event_type,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        payload=payload,
        status="pending",
        attempts=0,
        next_attempt_at=datetime.now(timezone.utc),
        correlation_id=resolved_correlation,
    )
    session.add(event)
    await session.flush()
    return event


async def claim_due_outbox_events(
    session: AsyncSession,
    *,
    worker_id: str,
    batch_size: int = 10,
) -> list[OutboxEvent]:
    """Atomically claim due outbox rows using FOR UPDATE SKIP LOCKED."""
    now = datetime.now(timezone.utc)
    rows = (
        await session.scalars(
            select(OutboxEvent)
            .where(
                OutboxEvent.status == "pending",
                OutboxEvent.next_attempt_at <= now,
            )
            .order_by(OutboxEvent.next_attempt_at.asc(), OutboxEvent.created_at.asc())
            .with_for_update(skip_locked=True)
            .limit(batch_size)
        )
    ).all()

    for row in rows:
        row.status = "processing"
        row.claimed_by = worker_id
        row.claimed_at = now
        row.attempts += 1

    await session.flush()
    return list(rows)
