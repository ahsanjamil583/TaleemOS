from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from app.core.config import Settings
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


class HttpWebhookDeliveryAdapter:
    """Real HTTP webhook adapter for SMS and WhatsApp notification channels."""

    def __init__(
        self,
        *,
        sms_webhook_url: str | None = None,
        whatsapp_webhook_url: str | None = None,
        provider_token: str | None = None,
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.sms_webhook_url = sms_webhook_url
        self.whatsapp_webhook_url = whatsapp_webhook_url
        self.provider_token = provider_token
        self.timeout_seconds = timeout_seconds
        self._client = client

    def _resolve_target_url(self, event: OutboxEvent) -> str | None:
        payload = event.payload or {}
        channel = str(payload.get("channel") or "sms").lower()
        if channel == "whatsapp":
            return self.whatsapp_webhook_url or self.sms_webhook_url
        return self.sms_webhook_url or self.whatsapp_webhook_url

    async def deliver(self, event: OutboxEvent) -> DeliveryResult:
        url = self._resolve_target_url(event)
        if not url:
            return DeliveryResult(
                status="failed",
                error="No webhook URL configured for delivery channel",
                permanent=True,
            )

        headers = {
            "Content-Type": "application/json",
            "Idempotency-Key": str(event.id),
        }
        if self.provider_token:
            headers["Authorization"] = f"Bearer {self.provider_token}"

        body = {
            "event_id": str(event.id),
            "school_id": str(event.school_id) if event.school_id else None,
            "event_type": event.event_type,
            "payload": event.payload or {},
        }

        try:
            if self._client is not None:
                resp = await self._client.post(url, json=body, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            return DeliveryResult(
                status="failed",
                error=f"HTTP delivery error: {type(exc).__name__}",
                permanent=False,
            )

        if 200 <= resp.status_code < 300:
            data = {}
            try:
                data = resp.json()
            except Exception:
                data = {}
            provider_ref = str(
                data.get("provider_ref") or data.get("message_id") or f"http-{event.id}"
            )
            return DeliveryResult(status="accepted", provider_ref=provider_ref)

        is_permanent = 400 <= resp.status_code < 500 and resp.status_code != 429
        return DeliveryResult(
            status="failed",
            error=f"Provider returned HTTP {resp.status_code}",
            permanent=is_permanent,
        )


def build_delivery_adapter(settings: Settings) -> DeliveryAdapter:
    """Return the HTTP webhook adapter when external delivery is enabled and configured."""
    if settings.external_delivery_enabled and (
        settings.sms_webhook_url or settings.whatsapp_webhook_url
    ):
        return HttpWebhookDeliveryAdapter(
            sms_webhook_url=settings.sms_webhook_url,
            whatsapp_webhook_url=settings.whatsapp_webhook_url,
            provider_token=settings.delivery_provider_token,
            timeout_seconds=settings.delivery_timeout_seconds,
        )
    return FakeDeliveryAdapter(external_delivery_enabled=settings.external_delivery_enabled)
