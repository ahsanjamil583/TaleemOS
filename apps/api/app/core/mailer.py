"""Outgoing email over SMTP with STARTTLS (Gmail by default)."""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import Settings

logger = logging.getLogger(__name__)


def smtp_configured(settings: Settings) -> bool:
    return bool(settings.smtp_username and settings.smtp_app_password and settings.smtp_from)


def _send(settings: Settings, to: str, message: EmailMessage) -> None:
    assert settings.smtp_username and settings.smtp_app_password
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as client:
        # Verifies the server certificate; raises rather than sending in the clear.
        client.starttls(context=ssl.create_default_context())
        # Google shows app passwords in groups of four; the spaces are not part of it.
        password = settings.smtp_app_password.get_secret_value().replace(" ", "")
        client.login(settings.smtp_username, password)
        # Named explicitly, so nothing in the header can add a recipient.
        client.send_message(message, to_addrs=[to])


async def send_email(
    settings: Settings,
    *,
    to: str,
    subject: str,
    body: str,
    html_body: str | None = None,
) -> bool:
    """Send one plain-text (and optional HTML) email. Returns False on failure instead of raising."""
    try:
        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        if html_body:
            message.add_alternative(html_body, subtype="html")
        # smtplib blocks, so keep it off the event loop.
        await asyncio.to_thread(_send, settings, to, message)
    except (smtplib.SMTPException, OSError, ValueError) as exc:
        # The type and numeric code only: the message holds a live code or link,
        # and server replies can quote the address or username.
        logger.warning(
            "Email delivery failed: %s (smtp code %s)",
            type(exc).__name__,
            getattr(exc, "smtp_code", None),
        )
        return False
    return True
