import hashlib
import hmac
import time
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.modules.auth.models import UserSession
from app.modules.auth.service import get_identity_adapter
from app.modules.finance.schemas import ProviderBindingOut
from app.modules.finance.service import verify_webhook_signature
from app.modules.tenancy.models import User


def _settings(**overrides) -> Settings:
    defaults = {
        "app_name": "TaleemOS",
        "app_env": "test",
        "app_secret_key": "test-secret-key-at-least-16-chars",
        "database_url": "postgresql+psycopg://taleemos:pw@localhost:5432/taleemos",
        "cors_origins": "http://localhost:5173",
    }
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


def test_high02_mfa_fallback_disabled_by_default() -> None:
    """HIGH-02: 123456 fallback must fail in development unless explicitly opted in."""
    adapter = get_identity_adapter(_settings(app_env="development"))
    assert adapter.verify_mfa_code(None, "123456") is False

    opted_in = get_identity_adapter(_settings(app_env="development", allow_test_mfa_fallback=True))
    assert opted_in.verify_mfa_code(None, "123456") is True


def test_med02_security_headers_present() -> None:
    """MED-02: all six security response headers are attached to responses."""
    app = create_app(_settings())
    with TestClient(app) as client:
        res = client.get("/api/v1/health/live")
    assert res.status_code == 200
    for header in (
        "strict-transport-security",
        "content-security-policy",
        "x-frame-options",
        "x-content-type-options",
        "referrer-policy",
        "permissions-policy",
    ):
        assert header in res.headers, f"Missing security header: {header}"


def test_crit01_webhook_signature_uses_server_secret_and_timestamp() -> None:
    """CRIT-01: webhook verification requires server secret, raw body, and fresh timestamp."""
    secret = "server-side-secret-xyz"
    raw_body = b'{"account_ref":"ACC-1","provider_event_id":"ev1","intent_ref":"INT-1","event_type":"payment.succeeded","amount_paisa":1000,"signature_hex":"x"}'
    now_ts = str(int(time.time()))
    valid_sig = hmac.new(
        secret.encode("utf-8"), f"{now_ts}.".encode("utf-8") + raw_body, hashlib.sha256
    ).hexdigest()

    assert verify_webhook_signature(secret, now_ts, raw_body, valid_sig) is True
    # Forged signature signed with account_ref instead of server secret must fail
    forged_sig = hmac.new(b"ACC-1", f"{now_ts}.".encode("utf-8") + raw_body, hashlib.sha256).hexdigest()
    assert verify_webhook_signature(secret, now_ts, raw_body, forged_sig) is False
    # Stale timestamp (> 5 minutes) must fail
    stale_ts = str(int(time.time()) - 600)
    stale_sig = hmac.new(
        secret.encode("utf-8"), f"{stale_ts}.".encode("utf-8") + raw_body, hashlib.sha256
    ).hexdigest()
    assert verify_webhook_signature(secret, stale_ts, raw_body, stale_sig) is False
    # account_ref masking
    assert ProviderBindingOut.mask_ref("JAZZCASH-998811") == "***********8811"


def test_crit01_forged_webhook_returns_same_403_as_control() -> None:
    """CRIT-01: forged webhook with unknown account_ref returns same 403 as deadbeef control."""
    app = create_app(_settings())
    mock_session = AsyncMock()
    mock_session.scalar = AsyncMock(return_value=None)
    mock_session.add = MagicMock()
    mock_session.flush = AsyncMock()
    mock_session.commit = AsyncMock()

    async def _fake_db():
        yield mock_session

    from app.modules.finance.router import _get_webhook_db

    app.dependency_overrides[_get_webhook_db] = _fake_db
    payload_forged = {
        "account_ref": "ATTACKER-ACC",
        "provider_event_id": "ev-forge",
        "intent_ref": "INT-1",
        "event_type": "payment.succeeded",
        "amount_paisa": 50000,
        "signature_hex": hmac.new(b"ATTACKER-ACC", b"ATTACKER-ACC:ev-forge:INT-1:50000", hashlib.sha256).hexdigest(),
    }
    payload_control = {**payload_forged, "signature_hex": "deadbeef"}

    with (
        patch("app.modules.auth.service.check_db_throttle", new=AsyncMock()),
        patch("app.modules.auth.service.record_db_attempt", new=AsyncMock()),
        TestClient(app) as client,
    ):
        r_forged = client.post("/api/v1/hooks/payments/jazzcash", json=payload_forged)
        r_ctrl = client.post("/api/v1/hooks/payments/jazzcash", json=payload_control)

    assert r_forged.status_code == 403
    assert r_ctrl.status_code == 403
    assert r_forged.json()["detail"] == r_ctrl.json()["detail"] == "Invalid provider webhook signature"


def test_high01_mfa_throttled_after_3_failures() -> None:
    """HIGH-01: verify_session_mfa returns 429 and revokes session after 3 wrong attempts."""
    app = create_app(_settings())
    now = datetime.now(timezone.utc)
    sess = UserSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        token_hash="h",
        csrf_token="csrf123",
        expires_at=now + timedelta(hours=1),
        mfa_verified_at=None,
    )
    usr = User(id=sess.user_id, email="t@example.test", full_name="T", mfa_enabled=True, mfa_secret="JBSWY3DPEHPK3PXP")

    # Counted per bucket, as the real throttle does.
    attempts: dict[str, int] = {}

    async def _fake_check(db, bucket, max_attempts=5, **kwargs):
        if attempts.get(bucket, 0) >= max_attempts:
            from fastapi import HTTPException

            raise HTTPException(status_code=429, detail="Too many failed MFA attempts; session invalidated.")

    async def _fake_record(db, bucket):
        attempts[bucket] = attempts.get(bucket, 0) + 1

    async def _fake_count(db, bucket):
        return attempts.get(bucket, 0)

    mock_db = AsyncMock()
    mock_db.scalar = AsyncMock(return_value=None)
    mock_db.__aenter__ = AsyncMock(return_value=mock_db)
    mock_db.__aexit__ = AsyncMock(return_value=False)
    app.state.db_session_factory = MagicMock(return_value=mock_db)

    with (
        patch("app.modules.auth.router.load_valid_session", new=AsyncMock(return_value=(sess, usr))),
        patch("app.modules.auth.router.verify_csrf_token"),
        patch("app.modules.auth.router.check_db_throttle", side_effect=_fake_check),
        patch("app.modules.auth.router.record_db_attempt", side_effect=_fake_record),
        patch("app.modules.auth.service.count_recent_attempts", side_effect=_fake_count),
        TestClient(app) as client,
    ):
        for _ in range(3):
            r = client.post(
                "/api/v1/sessions/mfa",
                json={"code": "000000"},
                cookies={"taleemos_session": "tok", "taleemos_csrf": "csrf123"},
                headers={"X-CSRF-Token": "csrf123"},
            )
            assert r.status_code == 401
        r4 = client.post(
            "/api/v1/sessions/mfa",
            json={"code": "000000"},
            cookies={"taleemos_session": "tok", "taleemos_csrf": "csrf123"},
            headers={"X-CSRF-Token": "csrf123"},
        )
        assert r4.status_code == 429
        assert sess.revoked_at is not None


def test_high04_mfa_enabled_user_blocked_until_mfa_verified() -> None:
    """HIGH-04: user.mfa_enabled=True requires MFA even if user is non-privileged."""
    app = create_app(_settings())
    now = datetime.now(timezone.utc)
    sess = UserSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        token_hash="h",
        csrf_token="csrf123",
        expires_at=now + timedelta(hours=1),
        mfa_verified_at=None,
    )
    usr = User(id=sess.user_id, email="t@example.test", full_name="T", mfa_enabled=True)
    mock_db = AsyncMock()
    mock_db.scalar = AsyncMock(return_value=None)
    mock_db.__aenter__ = AsyncMock(return_value=mock_db)
    mock_db.__aexit__ = AsyncMock(return_value=False)
    app.state.db_session_factory = MagicMock(return_value=mock_db)

    with (
        patch("app.modules.auth.router.load_valid_session", new=AsyncMock(return_value=(sess, usr))),
        patch("app.modules.auth.router.verify_csrf_token"),
        patch("app.modules.auth.router.is_user_privileged", new=AsyncMock(return_value=False)),
        TestClient(app) as client,
    ):
        r = client.get("/api/v1/me", cookies={"taleemos_session": "tok"})
        assert r.status_code == 403
        assert "MFA" in r.json()["detail"]
