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


def _guardian_invitation_html(data: dict[str, Any], expires: str) -> str:
    import html

    school_name = html.escape(str(data["school_name"]))
    full_name = html.escape(str(data["full_name"]))
    invite_url = html.escape(str(data["invite_url"]), quote=True)
    return (
        "<!DOCTYPE html>"
        '<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        "</head><body style=\"margin:0;padding:24px;background:#EAECE7;font-family:Inter,'Segoe UI',Arial,sans-serif;color:#27332B;\">"
        '<div style="max-width:560px;margin:0 auto;background:#FFFFFF;border-radius:16px;border:1px solid #E0E4DD;overflow:hidden;">'
        '<div style="background:#294438;padding:24px 28px;color:#FFFFFF;">'
        f'<div style="font-size:18px;font-weight:700;">{school_name}</div>'
        '<div style="font-size:13px;color:#D2DED5;margin-top:4px;">Welcome to the Parent Portal</div>'
        "</div>"
        '<div style="padding:28px;font-size:15px;line-height:1.6;">'
        f"<p style=\"margin:0 0 16px;\">Dear {full_name},</p>"
        f"<p style=\"margin:0 0 16px;\">You have been invited to activate your guardian account at <strong>{school_name}</strong>.</p>"
        "<p style=\"margin:0 0 24px;\">Through your parent portal, you can access information about your authorized children, subject to the permissions granted by your school.</p>"
        '<p style="margin:0 0 24px;text-align:center;">'
        f'<a href="{invite_url}" style="display:inline-block;background:#294438;color:#FFFFFF;text-decoration:none;font-weight:600;padding:12px 24px;border-radius:12px;">Activate My Account</a>'
        "</p>"
        f'<p style="margin:0 0 12px;font-size:13px;color:#536257;">This invitation is valid until <strong>{html.escape(expires)}</strong> and can only be used once.</p>'
        '<p style="margin:0 0 20px;font-size:13px;color:#536257;">If you did not expect this invitation, please contact the school administration.</p>'
        f'<p style="margin:0;font-size:14px;">Regards,<br>{school_name} Administration</p>'
        "</div>"
        '<div style="padding:14px 28px;background:#F0F1ED;font-size:12px;color:#636C65;text-align:center;">Powered by TaleemOS</div>'
        "</div></body></html>"
    )


def _email_content(event_type: str, data: dict[str, Any]) -> tuple[str, str]:
    if event_type == "guardian.invitation":
        expires = datetime.fromisoformat(data["expires_at"]).strftime("%d %B %Y at %H:%M UTC")
        return (
            f"You are invited to join {data['school_name']}'s Parent Portal",
            f"Dear {data['full_name']},\n\n"
            f"You have been invited to activate your guardian account at {data['school_name']}.\n\n"
            "Through your parent portal, you can access information about your authorized children, "
            "subject to the permissions granted by your school.\n\n"
            f"Activate your account here:\n{data['invite_url']}\n\n"
            f"This invitation is valid until {expires} and can only be used once.\n\n"
            "If you did not expect this invitation, please contact the school administration.\n\n"
            f"Regards,\n{data['school_name']} Administration\nPowered by TaleemOS\n",
        )
    if event_type == "registration.verification_code":
        return (
            "Your TaleemOS verification code",
            f"Your verification code is {data['code']}\n\n"
            f"It works once and expires in {data['expires_in_minutes']} minutes.\n\n"
            "If you did not apply to register a school with TaleemOS, ignore this email. "
            "Never share this code with anyone.\n",
        )
    if event_type == "auth.password_reset_code":
        return (
            "Your TaleemOS password reset code",
            f"Your password reset code is {data['code']}\n\n"
            f"It works once and expires in {data['expires_in_minutes']} minutes.\n\n"
            "If you did not ask to reset your password, ignore this email. Your password "
            "has not changed. Never share this code with anyone.\n",
        )
    if event_type == "auth.password_changed":
        return (
            "Your TaleemOS password was changed",
            "The password of your TaleemOS account was just changed with a code sent to "
            "this email. You have been signed out on every device.\n\n"
            "If this was not you, reset your password again now and tell your school office.\n",
        )
    if event_type == "staff.invitation":
        expires = datetime.fromisoformat(data["expires_at"]).strftime("%d %B %Y at %H:%M UTC")
        return (
            f"You are invited to join {data['school_name']} on TaleemOS",
            f"Hello {data['full_name']},\n\n"
            f"{data['school_name']} invited you to join TaleemOS as {data['role_name']}.\n\n"
            f"Accept the invitation and choose your password here:\n{data['invite_url']}\n\n"
            f"This link works once and expires on {expires}. Do not share it with anyone.\n\n"
            "If you do not know this school, ignore this email.\n",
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
        html_body = None
        if event_type == "guardian.invitation":
            expires = datetime.fromisoformat(data["expires_at"]).strftime("%d %B %Y at %H:%M UTC")
            html_body = _guardian_invitation_html(data, expires)
        sent = await send_email(settings, to=destination, subject=subject, body=body, html_body=html_body)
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
