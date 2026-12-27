"""Delivery of one-time codes and links to people who have no school yet.

The transactional outbox needs a school_id, which does not exist while an
application is pending, so these messages are sent directly: email over SMTP,
phone through the same webhook adapter the outbox worker uses.

* ``external``     SMTP (email) or an SMS webhook (phone) is configured; secrets
                   are never returned by the API
* ``development``  ALLOW_DEV_VERIFICATION_CODES is on outside production;
                   nothing is sent and the secret is returned to the caller
* ``unavailable``  neither; nothing is sent and nothing is revealed

Emailed verification codes have no development mode: see `verification_mode`.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any, Literal

from app.core.config import Settings
from app.core.mailer import send_email, smtp_configured
from app.workers.delivery import build_delivery_adapter
from app.workers.models import OutboxEvent

logger = logging.getLogger(__name__)

Channel = Literal["email", "phone"]
DeliveryMode = Literal["external", "development", "unavailable"]
DeliveryOutcome = Literal["sent", "development", "failed", "unavailable"]


def delivery_mode(settings: Settings, channel: str) -> DeliveryMode:
    if channel == "email":
        if smtp_configured(settings):
            return "external"
    elif settings.external_delivery_enabled and settings.sms_webhook_url:
        return "external"
    if (
        settings.allow_dev_verification_codes
        and settings.app_env.strip().lower() != "production"
    ):
        return "development"
    return "unavailable"


def verification_mode(settings: Settings, channel: str) -> DeliveryMode:
    """How a verification code can reach someone on this channel.

    An emailed code never appears in an API response, in any environment, so
    email needs working SMTP. Phone keeps its development mode until there is
    an SMS provider.
    """
    if settings.otp_hmac_secret is None:
        return "unavailable"
    mode = delivery_mode(settings, channel)
    return "unavailable" if channel == "email" and mode == "development" else mode


def _email_content(event_type: str, data: dict[str, Any]) -> tuple[str, str]:
    if event_type == "registration.verification_code":
        return (
            "Your TaleemOS verification code",
            f"Your verification code is {data['code']}\n\n"
            f"It works once and expires in {data['expires_in_minutes']} minutes.\n\n"
            "If you did not apply to register a school with TaleemOS, ignore this email. "
            "Never share this code with anyone.\n",
        )
    if event_type == "registration.owner_activation":
        expires = datetime.fromisoformat(data["expires_at"]).strftime("%d %B %Y at %H:%M UTC")
        return (
            "Activate your TaleemOS account",
            f"Your school, {data['school_name']}, has been created on TaleemOS.\n\n"
            f"Choose your password here:\n{data['activation_url']}\n\n"
            f"This link works once and expires on {expires}. "
            "Our team never sees your password.\n",
        )
    lines = {
        "info_requested": "We need more information about your application. "
        "Reply on the application tracking page.",
        "rejected": "Your application was not approved.",
        "approved": "Your application was approved. Sign in with your existing TaleemOS account.",
    }
    note = f"\n\nNote from our team:\n{data['note']}" if data.get("note") else ""
    return (
        "Update on your TaleemOS application",
        f"School: {data['school_name']}\nReference: {data['tracking_ref']}\n\n"
        f"{lines.get(data['status'], 'Your application status has changed.')}{note}\n",
    )


async def send_message(
    settings: Settings,
    *,
    channel: str,
    destination: str,
    event_type: str,
    data: dict[str, Any],
) -> DeliveryOutcome:
    """Send one message. Call only after the transaction has committed."""
    mode = delivery_mode(settings, channel)
    if mode != "external":
        return mode

    if channel == "email":
        subject, body = _email_content(event_type, data)
        sent = await send_email(settings, to=destination, subject=subject, body=body)
        return "sent" if sent else "failed"

    event = OutboxEvent(
        id=uuid.uuid4(),
        event_type=event_type,
        aggregate_type="registration",
        aggregate_id=destination,
        payload={
            "channel": "sms",
            "recipient": destination,
            **data,
        },
    )
    result = await build_delivery_adapter(settings).deliver(event)
    if result.status == "accepted":
        return "sent"
    # Log the reason only: the payload holds a live code or link.
    logger.warning("Delivery of %s failed: %s", event_type, result.error)
    return "failed"
