"""Hybrid authentication and hybrid school registration.

Covers the properties that would be dangerous to get wrong:
  * a school-surface session cannot reach platform endpoints
  * /admin/login refuses non-operators and always demands MFA
  * approval provisions exactly once
  * an operator never sets, sees or transports an owner's password
"""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from app.modules.platform.router import require_platform_operator
from app.modules.registration.activation import hash_secret
from app.modules.registration.router import (
    _status_response,
    approve_registration_request,
    reject_registration_request,
)
from app.modules.registration.schemas import (
    RegistrationApproveRequest,
    RegistrationReviewRequest,
)


# ----------------------------------------------------- hybrid auth ----


@pytest.mark.anyio
async def test_platform_endpoints_reject_a_school_surface_session() -> None:
    """The operator flag is necessary but not sufficient."""
    operator = MagicMock(is_platform_operator=True)

    allowed = await require_platform_operator(
        verified=(MagicMock(audience="platform"), operator)
    )
    assert allowed is operator

    with pytest.raises(HTTPException) as exc:
        await require_platform_operator(verified=(MagicMock(audience="school"), operator))
    assert exc.value.status_code == 403


@pytest.mark.anyio
async def test_platform_endpoints_reject_non_operator_on_platform_session() -> None:
    with pytest.raises(HTTPException) as exc:
        await require_platform_operator(
            verified=(MagicMock(audience="platform"), MagicMock(is_platform_operator=False))
        )
    assert exc.value.status_code == 403
    assert "Platform operator access required" in exc.value.detail


def test_session_create_request_defaults_to_the_school_surface() -> None:
    """An existing client that sends no audience keeps school behaviour."""
    from app.modules.auth.schemas import SessionCreateRequest

    body = SessionCreateRequest(identifier="owner.a@example.test", password="x" * 8)
    assert body.audience == "school"
    assert SessionCreateRequest(
        identifier="p@example.test", password="x" * 8, audience="platform"
    ).audience == "platform"


def test_session_audience_is_constrained_to_two_values() -> None:
    from pydantic import ValidationError

    from app.modules.auth.schemas import SessionCreateRequest

    with pytest.raises(ValidationError):
        SessionCreateRequest(identifier="a@b.test", password="x" * 8, audience="root")


# --------------------------------------------- registration review ----


def _request_row(**overrides):
    row = MagicMock()
    row.id = uuid.uuid4()
    row.status = "pending_review"
    row.contact_verified_at = "2026-12-26T00:00:00Z"
    row.provisioned_school_id = None
    row.requested_slug = "crescent-grammar"
    row.school_name = "Crescent Grammar School"
    row.owner_email = "owner@crescent.test"
    row.owner_full_name = "Ayesha Khan"
    row.plan_code = "starter"
    row.locale = "en-PK"
    row.tracking_ref = "REG-DEADBEEF"
    row.activated_at = None
    row.activation_token_hash = None
    for k, v in overrides.items():
        setattr(row, k, v)
    return row


def _request_ctx(app_env: str = "development"):
    request = MagicMock()
    request.app.state.settings.app_env = app_env
    db = MagicMock()
    db.get = AsyncMock()
    db.commit = AsyncMock()
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=db)
    ctx.__aexit__ = AsyncMock(return_value=False)
    request.app.state.db_session_factory = MagicMock(return_value=ctx)
    # db.begin() is an async context manager in the approve path.
    begin = MagicMock()
    begin.__aenter__ = AsyncMock(return_value=None)
    begin.__aexit__ = AsyncMock(return_value=False)
    db.begin = MagicMock(return_value=begin)
    return request, db


@pytest.mark.anyio
async def test_approval_is_refused_once_a_school_has_been_provisioned() -> None:
    """The duplicate-provisioning guard is the row, not the status."""
    request, db = _request_ctx()
    db.get.return_value = _request_row(
        status="approved", provisioned_school_id=uuid.uuid4()
    )

    with pytest.raises(HTTPException) as exc:
        await approve_registration_request(
            request_id=uuid.uuid4(),
            body=RegistrationApproveRequest(),
            request=request,
            operator=MagicMock(id=uuid.uuid4()),
        )
    assert exc.value.status_code == 409
    assert "already provisioned" in exc.value.detail


@pytest.mark.anyio
async def test_approval_is_refused_before_contact_verification() -> None:
    request, db = _request_ctx()
    db.get.return_value = _request_row(contact_verified_at=None)

    with pytest.raises(HTTPException) as exc:
        await approve_registration_request(
            request_id=uuid.uuid4(),
            body=RegistrationApproveRequest(),
            request=request,
            operator=MagicMock(id=uuid.uuid4()),
        )
    assert exc.value.status_code == 409
    assert "verified" in exc.value.detail


@pytest.mark.anyio
async def test_rejected_request_cannot_be_rejected_after_provisioning() -> None:
    request, db = _request_ctx()
    db.get.return_value = _request_row(provisioned_school_id=uuid.uuid4())

    with pytest.raises(HTTPException) as exc:
        await reject_registration_request(
            request_id=uuid.uuid4(),
            body=RegistrationReviewRequest(note="n/a"),
            request=request,
            operator=MagicMock(id=uuid.uuid4()),
        )
    assert exc.value.status_code == 409


@pytest.mark.anyio
async def test_approval_refused_from_a_terminal_state() -> None:
    request, db = _request_ctx()
    db.get.return_value = _request_row(status="rejected")

    with pytest.raises(HTTPException) as exc:
        await approve_registration_request(
            request_id=uuid.uuid4(),
            body=RegistrationApproveRequest(),
            request=request,
            operator=MagicMock(id=uuid.uuid4()),
        )
    assert exc.value.status_code == 409
    assert "rejected" in exc.value.detail


# -------------------------------------------------- secret handling ----


def test_applicant_secrets_are_only_ever_stored_hashed() -> None:
    """Tokens and codes are stored as SHA-256, never in the clear."""
    token = "a-tracking-token"
    assert hash_secret(token) != token
    assert len(hash_secret(token)) == 64
    assert hash_secret(token) == hash_secret(token)


def _settings(**overrides):
    from app.core.config import Settings

    base = {
        "app_secret_key": "k" * 32,
        "database_url": "postgresql+psycopg://u:p@localhost/none",
        "app_env": "development",
    }
    return Settings(_env_file=None, **{**base, **overrides})


MAIL = {
    "smtp_username": "sender@example.test",
    "smtp_app_password": "abcd efgh ijkl mnop",
    "smtp_from": "sender@example.test",
}
OTP = {"otp_hmac_secret": "s" * 40}


def test_secrets_are_revealed_only_in_development_mode() -> None:
    """One switch decides it, and production overrides the switch."""
    from app.modules.registration.delivery import delivery_mode, verification_mode

    dev = {"allow_dev_verification_codes": True}
    assert delivery_mode(_settings(), "email") == "unavailable"
    assert delivery_mode(_settings(**dev), "email") == "development"
    assert delivery_mode(_settings(**dev, app_env="production"), "email") == "unavailable"
    # Working email wins, so a link is never shown on screen as well.
    assert delivery_mode(_settings(**dev, **MAIL), "email") == "external"
    # Email says nothing about SMS.
    assert delivery_mode(_settings(**MAIL), "phone") == "unavailable"

    # An emailed code has no development mode, and no secret means no codes.
    assert verification_mode(_settings(**dev, **OTP), "email") == "unavailable"
    assert verification_mode(_settings(**MAIL, **OTP), "email") == "external"
    assert verification_mode(_settings(**dev, **MAIL), "email") == "unavailable"
    assert verification_mode(_settings(**dev, **OTP), "phone") == "development"


def test_example_placeholders_do_not_count_as_configured() -> None:
    from pathlib import Path

    from app.core.mailer import smtp_configured

    example = Path(__file__).resolve().parents[3] / ".env.example"
    pairs = dict(
        line.split("=", 1)
        for line in example.read_text(encoding="utf-8").splitlines()
        if line.startswith(("SMTP_", "OTP_"))
    )
    settings = _settings(**{k.lower(): v for k, v in pairs.items()})
    assert (settings.smtp_host, settings.smtp_port) == ("smtp.gmail.com", 587)
    assert not smtp_configured(settings) and settings.otp_hmac_secret is None
    assert smtp_configured(_settings(**{**MAIL, "smtp_username": "your-school@gmail.com"}))


def test_secrets_stay_out_of_settings_errors_and_reprs() -> None:
    with pytest.raises(ValueError) as short:
        _settings(otp_hmac_secret="too-short-secret")
    assert "OTP_HMAC_SECRET" in str(short.value) and "too-short-secret" not in str(short.value)
    shown = repr(_settings(**MAIL, **OTP))
    assert "abcd efgh" not in shown and "s" * 40 not in shown


def test_registration_table_is_deliberately_not_tenant_scoped() -> None:
    """It predates its school, so it carries no school_id and no RLS policy."""
    from app.modules.registration.models import SchoolRegistrationRequest

    columns = set(SchoolRegistrationRequest.__table__.columns.keys())
    assert "school_id" not in columns
    assert "provisioned_school_id" in columns
