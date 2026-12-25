import uuid
from unittest.mock import MagicMock

import httpx
import pytest

from app.core.config import Settings
from app.modules.finance.service import _build_simple_pdf
from app.workers.delivery import (
    FakeDeliveryAdapter,
    HttpWebhookDeliveryAdapter,
    build_delivery_adapter,
)


def _make_event(channel: str = "sms") -> MagicMock:
    ev = MagicMock()
    ev.id = uuid.uuid4()
    ev.school_id = uuid.uuid4()
    ev.event_type = "notification.dispatch"
    ev.payload = {"channel": channel, "to": "+923001234567", "body": "Attendance alert"}
    return ev


@pytest.mark.anyio
async def test_http_webhook_delivery_adapter_routes_channels_and_handles_retries() -> None:
    """HttpWebhookDeliveryAdapter routes whatsapp/sms, sends bearer+idempotency, and classifies errors."""
    seen_urls: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        assert request.headers["Authorization"] == "Bearer secret-tok"
        assert "Idempotency-Key" in request.headers
        if "whatsapp" in str(request.url):
            return httpx.Response(202, json={"message_id": "wa-msg-99"})
        if "fail-400" in str(request.url):
            return httpx.Response(400, json={"error": "bad number"})
        if "fail-429" in str(request.url):
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(200, json={"provider_ref": "sms-ref-1"})

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        adapter = HttpWebhookDeliveryAdapter(
            sms_webhook_url="https://provider.test/sms",
            whatsapp_webhook_url="https://provider.test/whatsapp",
            provider_token="secret-tok",
            client=client,
        )
        res_wa = await adapter.deliver(_make_event("whatsapp"))
        assert res_wa.status == "accepted"
        assert res_wa.provider_ref == "wa-msg-99"

        res_sms = await adapter.deliver(_make_event("sms"))
        assert res_sms.status == "accepted"
        assert res_sms.provider_ref == "sms-ref-1"
        assert seen_urls == ["https://provider.test/whatsapp", "https://provider.test/sms"]

        bad_adapter = HttpWebhookDeliveryAdapter(
            sms_webhook_url="https://provider.test/fail-400",
            provider_token="secret-tok",
            client=client,
        )
        res_perm = await bad_adapter.deliver(_make_event("sms"))
        assert res_perm.status == "failed" and res_perm.permanent is True

        rate_adapter = HttpWebhookDeliveryAdapter(
            sms_webhook_url="https://provider.test/fail-429",
            provider_token="secret-tok",
            client=client,
        )
        res_retry = await rate_adapter.deliver(_make_event("sms"))
        assert res_retry.status == "failed" and res_retry.permanent is False


def test_build_delivery_adapter_respects_feature_flag() -> None:
    """build_delivery_adapter returns FakeDeliveryAdapter unless external delivery + URL are set."""
    s_off = Settings(
        app_secret_key="test-secret-key-at-least-16-chars",
        database_url="postgresql+psycopg://u:p@localhost:5432/taleemos",
        external_delivery_enabled=False,
        sms_webhook_url="https://provider.test/sms",
    )
    assert isinstance(build_delivery_adapter(s_off), FakeDeliveryAdapter)

    s_on = Settings(
        app_secret_key="test-secret-key-at-least-16-chars",
        database_url="postgresql+psycopg://u:p@localhost:5432/taleemos",
        external_delivery_enabled=True,
        sms_webhook_url="https://provider.test/sms",
    )
    assert isinstance(build_delivery_adapter(s_on), HttpWebhookDeliveryAdapter)


def test_bug06_simple_pdf_paginates_beyond_40_lines() -> None:
    """BUG-06: _build_simple_pdf must paginate instead of truncating at 40 lines."""
    lines = [f"Invoice line item #{i}" for i in range(1, 91)]
    pdf_bytes = _build_simple_pdf("Fee Statement", lines)
    text = pdf_bytes.decode("latin-1")

    assert b"/Count 3" in pdf_bytes
    assert "Invoice line item #1" in text
    assert "Invoice line item #45" in text
    assert "Invoice line item #90" in text
