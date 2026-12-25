from dataclasses import dataclass
from typing import Literal, Protocol

from app.workers.models import OutboxEvent


@dataclass(frozen=True)
class DeliveryResult:
    status: Literal["accepted", "failed"]
    provider_ref: str | None = None
    error: str | None = None
    permanent: bool = False


class DeliveryAdapter(Protocol):
    async def deliver(self, event: OutboxEvent) -> DeliveryResult: ...


class FakeDeliveryAdapter:
    """In-process sandbox delivery adapter with deterministic idempotent references."""

    def __init__(self, *, external_delivery_enabled: bool = False) -> None:
        self.external_delivery_enabled = external_delivery_enabled
        self.accepted_refs: dict[str, str] = {}

    async def deliver(self, event: OutboxEvent) -> DeliveryResult:
        event_key = str(event.id)
        if event_key in self.accepted_refs:
            return DeliveryResult(status="accepted", provider_ref=self.accepted_refs[event_key])

        payload = event.payload or {}
        if payload.get("simulate_permanent_error"):
            return DeliveryResult(
                status="failed",
                error="Simulated permanent delivery rejection",
                permanent=True,
            )
        if payload.get("simulate_transient_error"):
            return DeliveryResult(
                status="failed",
                error="Simulated transient provider error",
                permanent=False,
            )

        provider_ref = f"fake-{event_key}"
        self.accepted_refs[event_key] = provider_ref
        return DeliveryResult(status="accepted", provider_ref=provider_ref)
