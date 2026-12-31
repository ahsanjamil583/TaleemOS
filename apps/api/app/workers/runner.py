"""Durable outbox worker, scheduler loop, and stale-claim crash recovery."""

import argparse
import asyncio
import logging
import socket
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.outbox import claim_due_outbox_events
from app.core.tenancy import set_transaction_school_context
from app.workers.delivery import DeliveryAdapter, FakeDeliveryAdapter, build_delivery_adapter
from app.workers.models import OutboxEvent

logger = logging.getLogger("taleemos.worker")


def compute_backoff_seconds(attempts: int) -> int:
    return min(300, 5 * (2 ** max(0, attempts - 1)))


async def reconcile_stale_claims(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    stale_after_seconds: int,
) -> int:
    """Reclaim outbox jobs left in 'processing' after a worker crash."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)
    reclaimed = 0
    async with session_factory() as session:
        async with session.begin():
            stale_rows = (
                await session.scalars(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.status == "processing",
                        OutboxEvent.claimed_at < cutoff,
                    )
                    .with_for_update(skip_locked=True)
                )
            ).all()
            now = datetime.now(timezone.utc)
            for row in stale_rows:
                if row.attempts >= row.max_attempts:
                    row.status = "dead_letter"
                    row.last_error = "Worker claim expired after max attempts"
                else:
                    row.status = "pending"
                    row.next_attempt_at = now + timedelta(
                        seconds=compute_backoff_seconds(row.attempts)
                    )
                    row.last_error = "Recovered from stale worker claim"
                row.claimed_by = None
                row.claimed_at = None
                reclaimed += 1
    return reclaimed


async def process_single_event(
    session_factory: async_sessionmaker[AsyncSession],
    event_id: uuid.UUID,
    school_id: uuid.UUID,
    adapter: DeliveryAdapter,
    *,
    enforce_runtime_role: bool,
    settings: Settings | None = None,
) -> str:
    """Deliver one claimed event inside its own school-scoped RLS transaction."""
    async with session_factory() as session:
        async with session.begin():
            await set_transaction_school_context(
                session, school_id, use_runtime_role=enforce_runtime_role
            )
            event = await session.scalar(
                select(OutboxEvent).where(
                    OutboxEvent.school_id == school_id,
                    OutboxEvent.id == event_id,
                )
            )
            if event is None or event.status != "processing":
                return "skipped"

            # Attendance notices stay in the portal. Legacy events and internal correction
            # records must never fall through to the generic SMS/WhatsApp webhook.
            if event.event_type in {
                "attendance.absence_detected", "attendance.absence_cancelled", "attendance.register_corrected",
            }:
                event.status = "skipped"
                return "skipped"

            if event.event_type == "application.reminder":
                from app.modules.admissions.applications import prepare_reminder
                if not await prepare_reminder(session, event):
                    event.status = "skipped"
                    return "skipped"
            if event.event_type == "finance.fee_reminder":
                from app.modules.finance.notices import remind
                from app.workers.delivery import DeliveryResult

                if settings is None:
                    raise RuntimeError("Fee reminders require worker settings")
                await remind(session, event, settings)
                result = DeliveryResult(status="accepted")
            elif event.event_type == "finance.receipt_email":
                from app.modules.finance.notices import deliver
                from app.workers.delivery import DeliveryResult

                try:
                    delivered = settings is not None and await deliver(session, event, settings)
                except Exception:
                    delivered = False
                result = DeliveryResult(status="accepted" if delivered else "failed")
            else:
                result = await adapter.deliver(event)
            now = datetime.now(timezone.utc)
            if result.status == "accepted":
                event.status = "delivered"
                event.delivered_at = now
                event.last_error = None
                return "delivered"

            if result.permanent or event.attempts >= event.max_attempts:
                event.status = "dead_letter"
                event.last_error = (result.error or "Delivery failed permanently")[:500]
                return "dead_letter"

            event.status = "pending"
            event.next_attempt_at = now + timedelta(
                seconds=compute_backoff_seconds(event.attempts)
            )
            event.last_error = (result.error or "Transient delivery error")[:500]
            return "retried"


async def run_worker_once(
    settings: Settings,
    *,
    worker_id: str | None = None,
    adapter: DeliveryAdapter | None = None,
    batch_size: int = 10,
) -> dict[str, int]:
    resolved_worker_id = worker_id or f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    resolved_adapter = adapter or build_delivery_adapter(settings)
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    stats = {"reclaimed": 0, "claimed": 0, "delivered": 0, "retried": 0, "dead_letter": 0}

    try:
        stats["reclaimed"] = await reconcile_stale_claims(
            session_factory, stale_after_seconds=settings.worker_stale_claim_seconds
        )
        claimed_refs: list[tuple[uuid.UUID, uuid.UUID]] = []
        async with session_factory() as session:
            async with session.begin():
                events = await claim_due_outbox_events(
                    session, worker_id=resolved_worker_id, batch_size=batch_size
                )
                claimed_refs = [(e.id, e.school_id) for e in events]

        stats["claimed"] = len(claimed_refs)
        for event_id, school_id in claimed_refs:
            outcome = await process_single_event(
                session_factory,
                event_id,
                school_id,
                resolved_adapter,
                enforce_runtime_role=settings.enforce_runtime_role,
                settings=settings,
            )
            if outcome in stats:
                stats[outcome] += 1
        return stats
    finally:
        await engine.dispose()


async def run_support_flag_scan_job(settings: Settings) -> dict[str, int]:
    from app.modules.planning.support_flags import scan_all_schools_support_flags

    engine = create_db_engine(settings)
    try:
        return await scan_all_schools_support_flags(
            create_session_factory(engine),
            enforce_runtime_role=settings.enforce_runtime_role,
        )
    finally:
        await engine.dispose()


async def run_subscription_maintenance_job(settings: Settings) -> dict[str, dict[str, int]]:
    from app.modules.platform.subscription_service import (
        process_scheduled_changes,
        process_trial_reminders,
    )

    engine = create_db_engine(settings)
    try:
        session_factory = create_session_factory(engine)
        async with session_factory() as db:
            async with db.begin():
                sched_stats = await process_scheduled_changes(db)
                rem_stats = await process_trial_reminders(db)
        return {"scheduled_changes": sched_stats, "trial_reminders": rem_stats}
    finally:
        await engine.dispose()


async def run_storage_cleanup_job(settings: Settings) -> dict[str, int]:
    from pathlib import Path
    from app.modules.files.retention import retry_pending_cleanup_jobs

    engine = create_db_engine(settings)
    try:
        return await retry_pending_cleanup_jobs(
            create_session_factory(engine),
            storage_root=Path(settings.local_storage_root),
            enforce_runtime_role=settings.enforce_runtime_role,
        )
    finally:
        await engine.dispose()


async def run_worker_loop(
    settings: Settings,
    *,
    poll_interval_seconds: float = 5.0,
    support_scan_interval_seconds: float = 3600.0,
    subscription_maintenance_interval_seconds: float = 3600.0,
    storage_cleanup_interval_seconds: float = 60.0,
) -> None:
    worker_id = f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    adapter = build_delivery_adapter(settings)
    logger.info("Starting TaleemOS worker %s (external_delivery=%s)", worker_id, settings.external_delivery_enabled)
    last_support_scan: float | None = None
    last_sub_maintenance: float | None = None
    last_storage_cleanup: float | None = None
    while True:
        stats = await run_worker_once(settings, worker_id=worker_id, adapter=adapter)
        if stats["claimed"] > 0 or stats["reclaimed"] > 0:
            logger.info("Worker cycle: %s", stats)
        now_mono = time.monotonic()
        if (
            last_storage_cleanup is None
            or (now_mono - last_storage_cleanup) >= storage_cleanup_interval_seconds
        ):
            try:
                cleanup_stats = await run_storage_cleanup_job(settings)
                if cleanup_stats["cleaned"] > 0 or cleanup_stats["failed"] > 0:
                    logger.info("Storage cleanup cycle: %s", cleanup_stats)
            except Exception:
                logger.exception("Storage cleanup background job failed")
            last_storage_cleanup = now_mono
        if last_support_scan is None or (now_mono - last_support_scan) >= support_scan_interval_seconds:
            try:
                scan_stats = await run_support_flag_scan_job(settings)
                if scan_stats["created_count"] > 0:
                    logger.info("Early support flag scan: %s", scan_stats)
            except Exception:
                logger.exception("Early support flag background scan failed")
            last_support_scan = now_mono
        if (
            last_sub_maintenance is None
            or (now_mono - last_sub_maintenance) >= subscription_maintenance_interval_seconds
        ):
            try:
                sub_stats = await run_subscription_maintenance_job(settings)
                if (
                    sub_stats["scheduled_changes"]["processed"] > 0
                    or sub_stats["trial_reminders"]["sent"] > 0
                ):
                    logger.info("Subscription maintenance: %s", sub_stats)
            except Exception:
                logger.exception("Subscription maintenance background job failed")
            last_sub_maintenance = now_mono
        await asyncio.sleep(poll_interval_seconds)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run TaleemOS outbox worker.")
    parser.add_argument("--once", action="store_true", help="Process one batch and exit.")
    parser.add_argument(
        "--enforce-retention",
        action="store_true",
        help="Run retention policy enforcement once and exit.",
    )
    parser.add_argument(
        "--scan-support-flags",
        action="store_true",
        help="Run Early Support Flag automatic detection across active schools and exit.",
    )
    parser.add_argument(
        "--process-subscriptions",
        action="store_true",
        help="Apply due scheduled subscription changes and send trial expiry reminders.",
    )
    parser.add_argument("--interval", type=float, default=5.0, help="Poll interval in seconds.")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = get_settings()
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    if args.enforce_retention:
        from pathlib import Path
        from app.modules.files.retention import enforce_retention_policies

        async def _run_retention() -> dict[str, int]:
            engine = create_db_engine(settings)
            try:
                return await enforce_retention_policies(
                    create_session_factory(engine),
                    storage_root=Path(settings.local_storage_root),
                    enforce_runtime_role=settings.enforce_runtime_role,
                )
            finally:
                await engine.dispose()

        print(asyncio.run(_run_retention(), loop_factory=loop_factory))
        return 0
    if args.scan_support_flags:
        print(asyncio.run(run_support_flag_scan_job(settings), loop_factory=loop_factory))
        return 0
    if args.process_subscriptions:
        print(asyncio.run(run_subscription_maintenance_job(settings), loop_factory=loop_factory))
        return 0
    if args.once:
        stats = asyncio.run(run_worker_once(settings), loop_factory=loop_factory)
        print(stats)
        return 0

    try:
        asyncio.run(
            run_worker_loop(settings, poll_interval_seconds=args.interval),
            loop_factory=loop_factory,
        )
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
